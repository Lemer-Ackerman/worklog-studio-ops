"""Shared helpers for Worklog Studio collector parsers."""

from __future__ import annotations

import hashlib
import html
import re
import sqlite3
from datetime import datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import unquote

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]

from collector.sanitizer import sanitize_and_clean, sanitize_text

DEFAULT_TZ_NAME = "Asia/Shanghai"
DEFAULT_ALLOWED_REPORT_ROOTS = (
    Path.home() / "Documents" / "Project",
    Path.home() / ".gemini" / "antigravity" / "brain",
)
SKIP_REPORT_FILENAMES = {
    "readme.md",
    "spec.md",
    "agents.md",
    "skill.md",
    "skill-catalog.md",
    "install.md",
    "start_here.md",
    "learning_proposal.md",
    "evidence-gate.md",
    "claude.md",
    "changelog.md",
    "license.md",
    "task.md",
    "index.html",
    "tasks.html",
    "reports.html",
    "report-view.html",
    "files.html",
}
SKIP_REPORT_DIRS = {
    "node_modules",
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    "frontend",
    "prompts",
    "templates",
    "static",
    "public",
    "src",
    "tests",
}
MAX_REPORT_BYTES = int(1.5 * 1024 * 1024)
MIN_REPORT_BYTES = 200

_PATH_CANDIDATE_RE = re.compile(
    r"(?:file://)?(/(?:[^\s<>'\"`()\[\]]+?\.(?:md|html)))",
    re.IGNORECASE,
)
_DONE_STRONG_MARKERS = (
    "已修复",
    "已上线",
    "已完成",
    "验证通过",
    "测试通过",
    "实测通过",
    "全部通过",
    "已交付",
    "已解决",
    "已新增",
    "已推送",
    "已恢复",
    "部署上线",
)
_UNRESOLVED_BLOCKED_MARKERS = (
    "待确认",
    "卡住无法继续",
)
_UNRESOLVED_WIP_MARKERS = (
    "尚未提交",
    "尚未部署",
    "待复测",
    "待汇总",
    "未完成",
)
_UNRESOLVED_TAIL_MARKERS = _UNRESOLVED_BLOCKED_MARKERS + _UNRESOLVED_WIP_MARKERS
_BLOCKED_MARKERS = (
    "blocked",
    "阻塞",
    "卡住",
    "无法继续",
    "需要您",
    "需要用户",
    "待确认",
    "等待确认",
    "waiting for user",
    "cannot proceed",
)
_IN_PROGRESS_MARKERS = (
    "下一步",
    "待完成",
    "尚未完成",
    "未完成",
    "进行中",
    "remaining",
    "todo",
    "next step",
    "partially",
)


def get_tz(tz_name: str = DEFAULT_TZ_NAME) -> tzinfo:
    """Return a ZoneInfo object for tz_name, falling back to UTC+8."""
    if ZoneInfo is not None:
        try:
            return ZoneInfo(tz_name)
        except Exception:
            pass
    return timezone(timedelta(hours=8))


def connect_sqlite_ro(db_path: Path) -> Optional[sqlite3.Connection]:
    """Open a SQLite database strictly read-only, with immutable fallback."""
    if not db_path.exists():
        return None
    resolved = str(db_path.resolve())
    try:
        conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
        conn.execute("SELECT 1").fetchone()
        return conn
    except sqlite3.OperationalError:
        try:
            conn = sqlite3.connect(f"file:{resolved}?mode=ro&immutable=1", uri=True)
            conn.execute("SELECT 1").fetchone()
            return conn
        except sqlite3.OperationalError:
            return None


def epoch_to_local(ts: Optional[float], tz: tzinfo) -> Optional[datetime]:
    """Convert Unix epoch seconds or milliseconds to a timezone-aware local datetime."""
    if ts is None:
        return None
    try:
        val = float(ts)
    except (TypeError, ValueError):
        return None
    if val <= 0:
        return None
    if val > 1e12:
        val = val / 1000.0
    return datetime.fromtimestamp(val, tz=timezone.utc).astimezone(tz)


def iso_to_local(raw: Optional[str], tz: tzinfo) -> Optional[datetime]:
    """Parse an ISO-8601 / SQLite UTC timestamp string into local timezone."""
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    # Handle space separator like "2026-12-14 09:54:02.342989+00:00"
    if " " in text and "T" not in text:
        text = text.replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz)


def cluster_events(
    events: Sequence[Dict[str, Any]],
    gap_minutes: int = 45,
) -> List[List[Dict[str, Any]]]:
    """Group chronologically ordered events into blocks split by > gap_minutes idle time."""
    if not events:
        return []
    ordered = sorted(events, key=lambda e: e["start_dt"])
    blocks: List[List[Dict[str, Any]]] = [[ordered[0]]]
    max_gap = timedelta(minutes=gap_minutes)

    for ev in ordered[1:]:
        prev_block = blocks[-1]
        prev_end = max(item["end_dt"] for item in prev_block)
        if ev["start_dt"] - prev_end <= max_gap:
            prev_block.append(ev)
        else:
            blocks.append([ev])
    return blocks


def format_time_range(start_dt: datetime, end_dt: datetime) -> Tuple[str, str]:
    """Format start/end datetimes as HH:MM, ensuring end > start by >= 5 min when equal."""
    if end_dt < start_dt:
        end_dt = start_dt
    start_str = start_dt.strftime("%H:%M")
    end_str = end_dt.strftime("%H:%M")
    if start_str == end_str:
        # Pad by 5 minutes without crossing midnight
        day_end = start_dt.replace(hour=23, minute=59, second=0, microsecond=0)
        padded = min(start_dt + timedelta(minutes=5), day_end)
        end_str = padded.strftime("%H:%M")
    return start_str, end_str


def make_concise_title(
    raw_title: str,
    user_texts: Sequence[str],
    fallback: str = "会话任务",
    max_len: int = 72,
) -> str:
    """Build a clean single-line task title from raw thread title or first user request."""
    _NOISE_PREFIXES = (
        "comments on artifact uri:",
        "response annotations:",
        "file://",
        "http://",
        "https://",
    )
    candidates = [raw_title] + list(user_texts)
    for cand in candidates:
        cleaned = sanitize_and_clean(cand or "")
        if not cleaned:
            continue
        for line in cleaned.splitlines():
            line = line.strip(" \t#*->`")
            line = re.sub(r"\s+", " ", line).strip()
            if not line or len(line) < 4:
                continue
            low = line.lower()
            if any(low.startswith(p) for p in _NOISE_PREFIXES):
                continue
            if re.fullmatch(r"[\d.\-、:：\[\]REDACTED_PROXY\s]+", line):
                continue
            if len(line) > max_len:
                return line[: max_len - 1].rstrip() + "…"
            return line
    return fallback


def summarize_block_texts(
    user_texts: Sequence[str],
    agent_texts: Sequence[str],
    max_summary_chars: int = 500,
    max_outcome_chars: int = 400,
) -> Tuple[str, str]:
    """Create concise sanitized summary (from user inputs) and outcome (from agent replies)."""
    clean_users = [sanitize_and_clean(t) for t in user_texts if t and sanitize_and_clean(t)]
    clean_agents = [sanitize_and_clean(t) for t in agent_texts if t and sanitize_and_clean(t)]

    summary = ""
    if clean_users:
        joined = "\n".join(dict.fromkeys(clean_users))
        summary = joined[:max_summary_chars].rstrip()
        if len(joined) > max_summary_chars:
            summary += "…"

    outcome = ""
    if clean_agents:
        last_reply = clean_agents[-1]
        outcome = last_reply[:max_outcome_chars].rstrip()
        if len(last_reply) > max_outcome_chars:
            outcome += "…"

    return summary, outcome


def detect_task_status(
    turn_statuses: Sequence[str],
    agent_texts: Sequence[str],
) -> str:
    """Infer task status (done | in_progress | blocked) from turn status and final reply."""
    statuses_l = [str(s or "").lower() for s in turn_statuses]
    if any(s in {"failed", "error", "errored"} for s in statuses_l):
        return "blocked"
    if statuses_l and statuses_l[-1] in {"interrupted", "cancelled", "canceled", "running", "pending"}:
        return "in_progress"

    last_reply = ""
    for txt in reversed(agent_texts or []):
        if txt and txt.strip():
            last_reply = txt.strip()
            break
    tail = last_reply[-300:].lower()

    has_strong_done = any(marker in tail for marker in _DONE_STRONG_MARKERS)
    has_unresolved_tail = any(marker in tail for marker in _UNRESOLVED_TAIL_MARKERS)
    if has_strong_done and not has_unresolved_tail:
        return "done"
    if has_unresolved_tail:
        if any(marker in tail for marker in _UNRESOLVED_BLOCKED_MARKERS):
            return "blocked"
        return "in_progress"

    if any(marker in tail for marker in _BLOCKED_MARKERS):
        return "blocked"
    if any(marker in tail for marker in _IN_PROGRESS_MARKERS):
        return "in_progress"
    return "done"


def extract_report_title(content: str, fallback_filename: str) -> str:
    """Extract first Markdown H1 heading or HTML <title>, else cleaned filename."""
    for line in content.splitlines()[:25]:
        stripped = line.strip()
        if stripped.startswith("# "):
            heading = stripped[2:].strip()
            if heading:
                return heading[:100]
    title_match = re.search(r"<title>(.*?)</title>", content, re.IGNORECASE | re.DOTALL)
    if title_match:
        title_txt = html.unescape(re.sub(r"\s+", " ", title_match.group(1)).strip())
        if title_txt:
            return title_txt[:100]
    stem = Path(fallback_filename).stem.replace("_", " ").replace("-", " ").strip()
    return stem or fallback_filename


def _is_under_allowed_roots(path: Path, allowed_roots: Sequence[Path]) -> bool:
    try:
        resolved = path.resolve()
    except OSError:
        return False
    for root in allowed_roots:
        try:
            root_resolved = root.resolve()
        except OSError:
            continue
        if resolved == root_resolved or root_resolved in resolved.parents:
            return True
    return False


def build_report_record(
    file_path: Path,
    date_str: str,
    project_id: str,
    external_key: str,
    task_external_key: Optional[str] = None,
    min_bytes: int = MIN_REPORT_BYTES,
    max_bytes: int = MAX_REPORT_BYTES,
) -> Optional[Dict[str, Any]]:
    """Read and sanitize a .md or .html report file into a Worklog ingest report dict."""
    if not file_path.is_file():
        return None
    name_l = file_path.name.lower()
    if name_l in SKIP_REPORT_FILENAMES or name_l.endswith(".metadata.json"):
        return None
    if any(part in SKIP_REPORT_DIRS for part in file_path.parts):
        return None

    try:
        size = file_path.stat().st_size
    except OSError:
        return None
    if size < min_bytes or size > max_bytes:
        return None

    try:
        raw = file_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None

    sanitized = sanitize_text(raw).strip()
    if len(sanitized.encode("utf-8")) < min_bytes:
        return None

    fmt = "html" if file_path.suffix.lower() in {".html", ".htm"} else "markdown"
    title = sanitize_text(extract_report_title(sanitized, file_path.name))
    record: Dict[str, Any] = {
        "date": date_str,
        "project_id": project_id,
        "title": title,
        "format": fmt,
        "content": sanitized,
        "source_path": file_path.name,
        "external_key": external_key,
    }
    if task_external_key:
        record["task_external_key"] = task_external_key
    return record


def extract_mentioned_reports(
    texts: Sequence[str],
    date_str: str,
    project_id: str,
    task_external_key: str,
    allowed_roots: Optional[Sequence[Path]] = None,
    seen_paths: Optional[set] = None,
) -> List[Dict[str, Any]]:
    """Find .md / .html report paths referenced in agent messages under allowed roots."""
    roots = list(allowed_roots) if allowed_roots is not None else list(DEFAULT_ALLOWED_REPORT_ROOTS)
    seen = seen_paths if seen_paths is not None else set()
    reports: List[Dict[str, Any]] = []

    for text in texts:
        if not text:
            continue
        for match in _PATH_CANDIDATE_RE.finditer(text):
            raw_path = unquote(match.group(1)).rstrip(".,:;)")
            p = Path(raw_path)
            if p.name.lower() in SKIP_REPORT_FILENAMES:
                continue
            if not _is_under_allowed_roots(p, roots):
                continue
            key_path = str(p.resolve())
            if key_path in seen:
                continue
            seen.add(key_path)

            digest = hashlib.sha1(key_path.encode("utf-8")).hexdigest()[:12]
            ext_key = f"mentioned-report:{digest}:{p.name}"
            rec = build_report_record(
                file_path=p,
                date_str=date_str,
                project_id=project_id,
                external_key=ext_key,
                task_external_key=task_external_key,
            )
            if rec is not None:
                reports.append(rec)

    return reports

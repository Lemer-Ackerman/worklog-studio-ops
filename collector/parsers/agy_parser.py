"""Antigravity SQLite, transcript.jsonl, and brain/*.md artifact parser."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import unquote

from collector.classifier import classify_category, classify_project
from collector.parsers import (
    DEFAULT_TZ_NAME,
    build_report_record,
    cluster_events,
    connect_sqlite_ro,
    detect_task_status,
    epoch_to_local,
    extract_mentioned_reports,
    format_time_range,
    get_tz,
    iso_to_local,
    make_concise_title,
    summarize_block_texts,
)
from collector.sanitizer import sanitize_and_clean


def _extract_agy_content(raw_content: Any) -> str:
    """Normalize string or structured dict/JSON content from Antigravity transcript."""
    if raw_content is None:
        return ""
    if isinstance(raw_content, str):
        stripped = raw_content.strip()
        if not stripped:
            return ""
        if stripped.startswith("{") and stripped.endswith("}"):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, dict):
                    return _extract_agy_content(parsed)
            except ValueError:
                pass
        return stripped
    if isinstance(raw_content, dict):
        for key in ("response", "text", "message", "content", "summary", "output"):
            val = raw_content.get(key)
            extracted = _extract_agy_content(val)
            if extracted:
                return extracted
        return ""
    if isinstance(raw_content, list):
        parts = [_extract_agy_content(item) for item in raw_content]
        return "\n".join(p for p in parts if p).strip()
    return str(raw_content).strip()


def _parse_workspace_uris(raw_uris: Any) -> List[str]:
    if not raw_uris:
        return []
    if isinstance(raw_uris, list):
        return [str(u) for u in raw_uris if u]
    if isinstance(raw_uris, str):
        text = raw_uris.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(u) for u in parsed if u]
        except ValueError:
            pass
        return [text]
    return []


def _parse_transcript_events(
    transcript_path: Path,
    target_date: str,
    tz,
) -> List[Dict[str, Any]]:
    """Read transcript.jsonl and group turns (USER_INPUT -> assistant reply) on target_date."""
    if not transcript_path.is_file():
        return []

    raw_steps: List[Dict[str, Any]] = []
    try:
        with transcript_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if isinstance(entry, dict):
                    raw_steps.append(entry)
    except OSError:
        return []

    if not raw_steps:
        return []

    # Pair each USER_INPUT with subsequent MODEL responses until the next USER_INPUT
    turns: List[Dict[str, Any]] = []
    current_turn: Optional[Dict[str, Any]] = None

    for step in raw_steps:
        step_dt = iso_to_local(step.get("created_at"), tz)
        step_type = str(step.get("type") or "").upper()
        source = str(step.get("source") or "").upper()
        status = str(step.get("status") or "")
        content_txt = _extract_agy_content(step.get("content"))

        if step_type == "USER_INPUT" or source == "USER_EXPLICIT":
            if current_turn is not None:
                turns.append(current_turn)
            current_turn = {
                "start_dt": step_dt,
                "end_dt": step_dt,
                "user_texts": [content_txt] if content_txt else [],
                "agent_texts": [],
                "statuses": [status] if status else [],
            }
        else:
            if current_turn is None:
                continue
            if step_dt is not None:
                if current_turn["start_dt"] is None:
                    current_turn["start_dt"] = step_dt
                if current_turn["end_dt"] is None or step_dt > current_turn["end_dt"]:
                    current_turn["end_dt"] = step_dt
            if status:
                current_turn["statuses"].append(status)
            if step_type == "PLANNER_RESPONSE" and content_txt:
                current_turn["agent_texts"].append(content_txt)

    if current_turn is not None:
        turns.append(current_turn)

    day_events: List[Dict[str, Any]] = []
    for turn in turns:
        start_dt = turn["start_dt"]
        if start_dt is None:
            continue
        if start_dt.strftime("%Y-%m-%d") != target_date:
            continue
        if not turn["user_texts"] and not turn["agent_texts"]:
            continue
        end_dt = turn["end_dt"] or start_dt
        if end_dt < start_dt:
            end_dt = start_dt
        day_events.append(
            {
                "start_dt": start_dt,
                "end_dt": end_dt,
                "user_texts": turn["user_texts"],
                "agent_texts": turn["agent_texts"],
                "status": turn["statuses"][-1] if turn["statuses"] else "DONE",
            }
        )
    return day_events


def _collect_brain_artifacts(
    conv_dir: Path,
    conv_id: str,
    target_date: str,
    project_id: str,
    task_external_key: str,
    tz,
    seen_paths: set,
) -> List[Dict[str, Any]]:
    """Collect .md artifacts in brain/<conv_id>/ created/modified on target_date."""
    if not conv_dir.is_dir():
        return []
    artifacts: List[Dict[str, Any]] = []
    for md_path in sorted(conv_dir.glob("*.md")):
        if not md_path.is_file():
            continue
        name_l = md_path.name.lower()
        # Skip task.md scratch checklists unless substantial report
        min_bytes = 800 if name_l == "task.md" else 300
        try:
            stat = md_path.stat()
        except OSError:
            continue
        mtime_dt = epoch_to_local(stat.st_mtime, tz)
        if mtime_dt is None or mtime_dt.strftime("%Y-%m-%d") != target_date:
            continue

        resolved_key = str(md_path.resolve())
        if resolved_key in seen_paths:
            continue

        rec = build_report_record(
            file_path=md_path,
            date_str=target_date,
            project_id=project_id,
            external_key=f"agy-report:{conv_id}:{md_path.name}",
            task_external_key=task_external_key,
            min_bytes=min_bytes,
        )
        if rec is not None:
            seen_paths.add(resolved_key)
            artifacts.append(rec)
    return artifacts


def parse_agy_date(
    target_date: str,
    agy_dir: Path = Path.home() / ".gemini" / "antigravity",
    tz_name: str = DEFAULT_TZ_NAME,
    project_keywords: Optional[Dict[str, List[str]]] = None,
    allowed_report_roots: Optional[Sequence[Path]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Parse Antigravity conversations and artifacts for target_date (YYYY-MM-DD)."""
    tz = get_tz(tz_name)
    day_start = datetime.strptime(target_date, "%Y-%m-%d").replace(tzinfo=tz)
    cutoff_dt = day_start - timedelta(days=1)

    db_path = agy_dir / "conversation_summaries.db"
    conn = connect_sqlite_ro(db_path)
    if conn is None:
        return [], []

    tasks: List[Dict[str, Any]] = []
    reports: List[Dict[str, Any]] = []
    seen_report_paths: set = set()

    try:
        subagent_ids = set()
        try:
            for (cid,) in conn.execute("SELECT conversation_id FROM conversation_parents"):
                if cid:
                    subagent_ids.add(cid)
        except Exception:
            pass

        cols_info = [r[1] for r in conn.execute("PRAGMA table_info(conversation_summaries)")]
        has_parent_col = "parent_conversation_id" in cols_info
        select_cols = [
            "conversation_id",
            "title",
            "preview",
            "step_count",
            "last_modified_time",
            "workspace_uris",
            "status",
        ]
        if has_parent_col:
            select_cols.append("parent_conversation_id")

        rows = conn.execute(
            f"SELECT {', '.join(select_cols)} FROM conversation_summaries"
        ).fetchall()

        brain_root = agy_dir / "brain"

        for row in rows:
            rec = dict(zip(select_cols, row))
            conv_id = rec.get("conversation_id")
            if not conv_id or conv_id in subagent_ids:
                continue
            if has_parent_col and rec.get("parent_conversation_id"):
                continue

            last_mod_dt = iso_to_local(rec.get("last_modified_time"), tz)
            if last_mod_dt is not None and last_mod_dt < cutoff_dt:
                continue

            conv_dir = brain_root / conv_id
            transcript_path = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
            day_events = _parse_transcript_events(transcript_path, target_date, tz)
            if not day_events:
                continue

            # Skip pure empty conversations with zero user input
            if not any(ev["user_texts"] for ev in day_events):
                continue

            blocks = cluster_events(day_events, gap_minutes=45)
            ws_uris = _parse_workspace_uris(rec.get("workspace_uris"))
            raw_title = rec.get("title") or ""
            conv_status = str(rec.get("status") or "").upper()

            last_task_key: Optional[str] = None
            last_project_id = "misc"

            for block_idx, block in enumerate(blocks):
                block_start = min(ev["start_dt"] for ev in block)
                block_end = max(ev["end_dt"] for ev in block)
                start_str, end_str = format_time_range(block_start, block_end)

                block_users: List[str] = []
                block_agents: List[str] = []
                block_statuses: List[str] = []
                for ev in block:
                    block_users.extend(ev["user_texts"])
                    block_agents.extend(ev["agent_texts"])
                    block_statuses.append(ev["status"])

                if not block_users and not block_agents:
                    continue

                title = make_concise_title(
                    raw_title if block_idx == 0 else "",
                    block_users if block_users else block_agents,
                    fallback=make_concise_title(raw_title, block_agents, fallback="Antigravity 任务"),
                )
                summary, outcome = summarize_block_texts(block_users, block_agents)
                combined_text = f"{raw_title}\n{title}\n{summary}\n{outcome}"

                project_id = classify_project(
                    cwd_or_workspace=ws_uris,
                    title=f"{raw_title} {title}".strip(),
                    text=combined_text,
                    custom_keywords=project_keywords,
                )
                category = classify_category(title=title, text=combined_text)

                cleaned_agents = [sanitize_and_clean(a) for a in block_agents]
                status = detect_task_status(block_statuses, cleaned_agents)
                if status == "done" and conv_status == "CASCADE_RUN_STATUS_RUNNING" and block_idx == len(blocks) - 1:
                    # Only treat running status as in_progress if no agent reply finished
                    if not cleaned_agents:
                        status = "in_progress"

                tags = ["antigravity"]
                if ws_uris:
                    ws_name = Path(unquote(ws_uris[0]).replace("file://", "")).name
                    if ws_name and ws_name not in tags:
                        tags.append(ws_name[:32])

                ext_key = f"agy:{conv_id}:{target_date}:{block_idx}"
                last_task_key = ext_key
                last_project_id = project_id

                tasks.append(
                    {
                        "date": target_date,
                        "start_time": start_str,
                        "end_time": end_str,
                        "project_id": project_id,
                        "source": "antigravity",
                        "category": category,
                        "status": status,
                        "title": title,
                        "summary": summary,
                        "outcome": outcome,
                        "tags": tags,
                        "external_key": ext_key,
                        "needs_refine": True,
                    }
                )

                mentioned = extract_mentioned_reports(
                    texts=block_agents,
                    date_str=target_date,
                    project_id=project_id,
                    task_external_key=ext_key,
                    allowed_roots=allowed_report_roots,
                    seen_paths=seen_report_paths,
                )
                reports.extend(mentioned)

            if last_task_key is not None:
                brain_reports = _collect_brain_artifacts(
                    conv_dir=conv_dir,
                    conv_id=conv_id,
                    target_date=target_date,
                    project_id=last_project_id,
                    task_external_key=last_task_key,
                    tz=tz,
                    seen_paths=seen_report_paths,
                )
                reports.extend(brain_reports)
    finally:
        conn.close()

    # Deduplicate forked/identical conversation blocks on the same day
    dedup_tasks: List[Dict[str, Any]] = []
    seen_sigs: Dict[Tuple[str, str, str], int] = {}
    for t in sorted(tasks, key=lambda x: (x["start_time"], -(len(x["summary"]) + len(x["outcome"])), x["external_key"])):
        sig = (t["start_time"], t["project_id"], (t["summary"] or t["title"])[:60])
        if sig in seen_sigs:
            continue
        seen_sigs[sig] = len(dedup_tasks)
        dedup_tasks.append(t)

    # Deduplicate reports with identical content on the same date
    dedup_reports: List[Dict[str, Any]] = []
    seen_hashes: set = set()
    for r in reports:
        h = hashlib.sha256((r.get("content") or "").encode("utf-8")).hexdigest()
        if h in seen_hashes:
            continue
        seen_hashes.add(h)
        dedup_reports.append(r)

    dedup_tasks.sort(key=lambda t: (t["start_time"], t["end_time"], t["external_key"]))
    return dedup_tasks, dedup_reports

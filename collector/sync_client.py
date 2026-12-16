"""Dual-track merge, HTTP sync client, offline pending queue, and cache cleanup."""

from __future__ import annotations

import ipaddress
import json
import os
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from collector.parsers import DEFAULT_TZ_NAME, get_tz
from collector.parsers.agy_parser import parse_agy_date
from collector.parsers.codex_parser import parse_codex_date
from collector.parsers.microlog_parser import DEFAULT_LOCAL_DATA_DIR, parse_microlog_date

DEFAULT_CONFIG_PATH = DEFAULT_LOCAL_DATA_DIR / "config.json"


def default_config() -> Dict[str, Any]:
    return {
        "server_url": "",
        "api_token": "",
        "timezone": DEFAULT_TZ_NAME,
        "local_data_dir": str(DEFAULT_LOCAL_DATA_DIR),
        "retention_days": 14,
    }


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> Dict[str, Any]:
    cfg = default_config()
    if config_path.is_file():
        try:
            loaded = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except (OSError, ValueError):
            pass
    return cfg


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp_name, str(path))
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def save_config(cfg: Dict[str, Any], config_path: Path = DEFAULT_CONFIG_PATH) -> Path:
    merged = default_config()
    merged.update(cfg)
    _atomic_write_json(config_path, merged)
    try:
        os.chmod(config_path, 0o600)
    except OSError:
        pass
    return config_path


def get_local_data_dir(cfg: Dict[str, Any]) -> Path:
    raw = str(cfg.get("local_data_dir") or DEFAULT_LOCAL_DATA_DIR)
    return Path(os.path.expanduser(raw))


def _hm_to_minutes(hhmm: str) -> int:
    try:
        parts = hhmm.strip().split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except (ValueError, IndexError):
        return 0


def _ranges_overlap(
    start_a: str,
    end_a: str,
    start_b: str,
    end_b: str,
    tolerance_minutes: int = 20,
) -> bool:
    a0 = _hm_to_minutes(start_a) - tolerance_minutes
    a1 = _hm_to_minutes(end_a) + tolerance_minutes
    b0 = _hm_to_minutes(start_b)
    b1 = _hm_to_minutes(end_b)
    return a0 <= b1 and b0 <= a1


def merge_tracks(
    track_a_tasks: Sequence[Dict[str, Any]],
    track_a_reports: Sequence[Dict[str, Any]],
    track_b_tasks: Sequence[Dict[str, Any]],
    track_b_reports: Sequence[Dict[str, Any]],
    overlap_tolerance_minutes: int = 20,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Merge Track A (micrologs) and Track B (auto-scanned) without duplicating tasks.

    If a Track A task matches a Track B task by (date, project_id, source) and overlapping
    time window (+/-20 min), Track A wins and any Track B reports linked to the suppressed
    Track B task are re-attached to the Track A task's external_key.
    """
    suppressed_to_winner: Dict[str, str] = {}
    kept_b_tasks: List[Dict[str, Any]] = []

    for b_task in track_b_tasks:
        b_key = str(b_task.get("external_key") or "")
        matched_a_key: Optional[str] = None
        for a_task in track_a_tasks:
            a_start = str(a_task.get("start_time") or "")
            a_end = str(a_task.get("end_time") or "")
            b_start = str(b_task.get("start_time") or "")
            b_end = str(b_task.get("end_time") or "")
            if not a_start or not a_end or not b_start or not b_end:
                continue
            if (
                a_task.get("date") == b_task.get("date")
                and a_task.get("project_id") == b_task.get("project_id")
                and a_task.get("source") == b_task.get("source")
                and _ranges_overlap(
                    a_start,
                    a_end,
                    b_start,
                    b_end,
                    tolerance_minutes=overlap_tolerance_minutes,
                )
            ):
                matched_a_key = str(a_task.get("external_key") or "")
                break

        if matched_a_key:
            if b_key:
                suppressed_to_winner[b_key] = matched_a_key
        else:
            kept_b_tasks.append(dict(b_task))

    merged_tasks: List[Dict[str, Any]] = [dict(t) for t in track_a_tasks] + kept_b_tasks
    merged_tasks.sort(
        key=lambda t: (
            str(t.get("date") or ""),
            str(t.get("start_time") or ""),
            str(t.get("end_time") or ""),
            str(t.get("external_key") or ""),
        )
    )

    track_a_report_sigs = set()
    for rep in track_a_reports:
        r_date = str(rep.get("date") or "")
        r_src = str(rep.get("source_path") or "").strip().lower()
        r_title = str(rep.get("title") or "").strip().lower()
        if r_src:
            track_a_report_sigs.add((r_date, "src", r_src))
        if r_title:
            track_a_report_sigs.add((r_date, "title", r_title))

    reports_by_key: Dict[str, Dict[str, Any]] = {}
    for rep in track_b_reports:
        rep_copy = dict(rep)
        r_date = str(rep_copy.get("date") or "")
        r_src = str(rep_copy.get("source_path") or "").strip().lower()
        r_title = str(rep_copy.get("title") or "").strip().lower()
        if (r_src and (r_date, "src", r_src) in track_a_report_sigs) or (
            r_title and (r_date, "title", r_title) in track_a_report_sigs
        ):
            continue
        target_task_key = str(rep_copy.get("task_external_key") or "")
        if target_task_key in suppressed_to_winner:
            rep_copy["task_external_key"] = suppressed_to_winner[target_task_key]
        ext_key = str(rep_copy.get("external_key") or f"rep:{len(reports_by_key)}")
        reports_by_key[ext_key] = rep_copy

    for rep in track_a_reports:
        rep_copy = dict(rep)
        ext_key = str(rep_copy.get("external_key") or f"rep-a:{len(reports_by_key)}")
        reports_by_key[ext_key] = rep_copy

    return merged_tasks, list(reports_by_key.values())


def _should_bypass_proxy(url: str) -> bool:
    """Bypass macOS/system HTTP proxies for Tailscale CGNAT, loopback, and private LAN targets."""
    host = (urllib.parse.urlsplit(url).hostname or "").strip().lower()
    if not host:
        return False
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".ts.net") or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback or ip.is_private or ip.is_link_local:
            return True
        # Tailscale CGNAT 100.64.0.0/10
        if ip.version == 4 and ip in ipaddress.ip_network("100.64.0.0/10"):
            return True
    except ValueError:
        pass
    return False


def _api_request(
    server_url: str,
    api_token: str,
    method: str,
    path: str,
    payload: Optional[Dict[str, Any]] = None,
    timeout: int = 30,
) -> Dict[str, Any]:
    base = (server_url or "").strip().rstrip("/")
    if not base:
        raise RuntimeError("server_url is not configured")
    url = f"{base}{path}"
    headers = {"Accept": "application/json"}
    if api_token:
        headers["Authorization"] = f"Bearer {api_token}"

    data_bytes: Optional[bytes] = None
    if payload is not None:
        data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"

    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
    if _should_bypass_proxy(url):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        ctx = opener.open(req, timeout=timeout)
    else:
        ctx = urllib.request.urlopen(req, timeout=timeout)
    with ctx as resp:
        raw = resp.read().decode("utf-8")
        if not raw.strip():
            return {"ok": True}
        return json.loads(raw)


def fetch_server_projects(cfg: Dict[str, Any], timeout: int = 10) -> List[Dict[str, Any]]:
    """Fetch project list & custom match_keywords from server; returns [] if offline."""
    server_url = str(cfg.get("server_url") or "").strip()
    if not server_url:
        return []
    try:
        res = _api_request(
            server_url=server_url,
            api_token=str(cfg.get("api_token") or ""),
            method="GET",
            path="/api/projects",
            timeout=timeout,
        )
        projs = res.get("projects")
        return projs if isinstance(projs, list) else []
    except Exception:
        return []


def build_keyword_overrides(projects: Sequence[Dict[str, Any]]) -> Dict[str, List[str]]:
    overrides: Dict[str, List[str]] = {}
    for proj in projects:
        pid = str(proj.get("id") or "").strip()
        kws = proj.get("match_keywords")
        if pid and isinstance(kws, list):
            overrides[pid] = [str(k) for k in kws if str(k).strip()]
    return overrides


def _pending_queue_path(local_data_dir: Path) -> Path:
    return local_data_dir / "pending_queue.json"


def load_pending_queue(local_data_dir: Path = DEFAULT_LOCAL_DATA_DIR) -> List[Dict[str, Any]]:
    q_path = _pending_queue_path(local_data_dir)
    if not q_path.is_file():
        return []
    try:
        data = json.loads(q_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def enqueue_pending(
    endpoint: str,
    payload: Dict[str, Any],
    local_data_dir: Path = DEFAULT_LOCAL_DATA_DIR,
) -> Path:
    q_path = _pending_queue_path(local_data_dir)
    items = load_pending_queue(local_data_dir)
    items.append(
        {
            "endpoint": endpoint,
            "payload": payload,
            "queued_at": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    )
    _atomic_write_json(q_path, items)
    return q_path


def flush_pending_queue(
    cfg: Dict[str, Any],
    local_data_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Replay queued offline payloads against the server."""
    data_dir = local_data_dir or get_local_data_dir(cfg)
    items = load_pending_queue(data_dir)
    if not items:
        return {"flushed": 0, "remaining": 0, "error": None}

    server_url = str(cfg.get("server_url") or "").strip()
    api_token = str(cfg.get("api_token") or "")
    if not server_url:
        return {"flushed": 0, "remaining": len(items), "error": "server_url is not configured"}

    flushed = 0
    remaining: List[Dict[str, Any]] = []
    last_error: Optional[str] = None

    for idx, item in enumerate(items):
        endpoint = str(item.get("endpoint") or "/api/ingest")
        payload = item.get("payload")
        if not isinstance(payload, dict):
            continue
        try:
            _api_request(server_url, api_token, "POST", endpoint, payload=payload)
            flushed += 1
        except Exception as exc:
            last_error = str(exc)
            remaining = items[idx:]
            break

    _atomic_write_json(_pending_queue_path(data_dir), remaining)
    return {"flushed": flushed, "remaining": len(remaining), "error": last_error}


def push_or_queue(
    endpoint: str,
    payload: Dict[str, Any],
    cfg: Dict[str, Any],
    local_data_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Flush pending queue then push payload; queue locally if server is unreachable."""
    data_dir = local_data_dir or get_local_data_dir(cfg)
    flush_res = flush_pending_queue(cfg, local_data_dir=data_dir)

    server_url = str(cfg.get("server_url") or "").strip()
    api_token = str(cfg.get("api_token") or "")
    if not server_url or flush_res.get("remaining", 0) > 0:
        enqueue_pending(endpoint, payload, local_data_dir=data_dir)
        return {
            "pushed": False,
            "queued": True,
            "flushed": flush_res.get("flushed", 0),
            "pending_count": len(load_pending_queue(data_dir)),
            "error": flush_res.get("error") or "server_url is not configured",
        }

    try:
        req_timeout = 180 if endpoint == "/api/ingest" else 30
        response = _api_request(server_url, api_token, "POST", endpoint, payload=payload, timeout=req_timeout)
        return {
            "pushed": True,
            "queued": False,
            "flushed": flush_res.get("flushed", 0),
            "pending_count": len(load_pending_queue(data_dir)),
            "response": response,
        }
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, RuntimeError, ValueError) as exc:
        enqueue_pending(endpoint, payload, local_data_dir=data_dir)
        return {
            "pushed": False,
            "queued": True,
            "flushed": flush_res.get("flushed", 0),
            "pending_count": len(load_pending_queue(data_dir)),
            "error": str(exc),
        }


def collect_for_dates(
    target_dates: Sequence[str],
    cfg: Dict[str, Any],
    codex_dir: Optional[Path] = None,
    agy_dir: Optional[Path] = None,
    local_data_dir: Optional[Path] = None,
    project_keywords: Optional[Dict[str, List[str]]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Collect and merge Track A + Track B tasks and reports across target_dates."""
    tz_name = str(cfg.get("timezone") or DEFAULT_TZ_NAME)
    data_dir = local_data_dir or get_local_data_dir(cfg)
    c_dir = codex_dir or (Path.home() / ".codex")
    a_dir = agy_dir or (Path.home() / ".gemini" / "antigravity")

    all_tasks: List[Dict[str, Any]] = []
    all_reports: List[Dict[str, Any]] = []

    for d_str in target_dates:
        a_tasks, a_reports = parse_microlog_date(d_str, local_data_dir=data_dir)
        c_tasks, c_reports = parse_codex_date(
            d_str,
            codex_dir=c_dir,
            tz_name=tz_name,
            project_keywords=project_keywords,
        )
        g_tasks, g_reports = parse_agy_date(
            d_str,
            agy_dir=a_dir,
            tz_name=tz_name,
            project_keywords=project_keywords,
        )
        merged_tasks, merged_reports = merge_tracks(
            track_a_tasks=a_tasks,
            track_a_reports=a_reports,
            track_b_tasks=c_tasks + g_tasks,
            track_b_reports=c_reports + g_reports,
        )
        all_tasks.extend(merged_tasks)
        all_reports.extend(merged_reports)

    return all_tasks, all_reports


def sync_dates(
    target_dates: Sequence[str],
    cfg: Dict[str, Any],
    mode: str = "manual",
    run_ai_refine: bool = True,
    codex_dir: Optional[Path] = None,
    agy_dir: Optional[Path] = None,
    local_data_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run full dual-track collection for target_dates and push/queue to server."""
    server_projects = fetch_server_projects(cfg)
    keywords = build_keyword_overrides(server_projects) if server_projects else None

    tasks, reports = collect_for_dates(
        target_dates=target_dates,
        cfg=cfg,
        codex_dir=codex_dir,
        agy_dir=agy_dir,
        local_data_dir=local_data_dir,
        project_keywords=keywords,
    )

    payload = {
        "mode": mode,
        "target_dates": list(target_dates),
        "tasks": tasks,
        "reports": reports,
        "run_ai_refine": bool(run_ai_refine),
    }
    push_res = push_or_queue("/api/ingest", payload, cfg, local_data_dir=local_data_dir)
    push_res["tasks_collected"] = len(tasks)
    push_res["reports_collected"] = len(reports)
    push_res["target_dates"] = list(target_dates)
    return push_res


def cleanup_local_cache(
    local_data_dir: Path = DEFAULT_LOCAL_DATA_DIR,
    retention_days: int = 14,
    now_dt: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Remove expired logs, temp files, and microlog archives while preserving pending_queue."""
    ref_now = now_dt or datetime.now()
    cutoff_ts = (ref_now - timedelta(days=retention_days)).timestamp()
    cutoff_date_str = (ref_now - timedelta(days=retention_days)).strftime("%Y-%m-%d")

    removed_files = 0
    freed_bytes = 0

    for sub in ("logs", "tmp"):
        target_dir = local_data_dir / sub
        if not target_dir.is_dir():
            continue
        for item in target_dir.iterdir():
            if not item.is_file():
                continue
            try:
                st = item.stat()
            except OSError:
                continue
            if st.st_mtime < cutoff_ts:
                try:
                    item.unlink()
                    removed_files += 1
                    freed_bytes += st.st_size
                except OSError:
                    pass

    micrologs_dir = local_data_dir / "micrologs"
    if micrologs_dir.is_dir():
        for item in micrologs_dir.glob("*.jsonl"):
            if not item.is_file():
                continue
            stem = item.stem
            # Compare YYYY-MM-DD filename directly when formatted as date, else mtime
            is_expired = False
            if len(stem) == 10 and stem[4] == "-" and stem[7] == "-":
                is_expired = stem < cutoff_date_str
            else:
                try:
                    is_expired = item.stat().st_mtime < cutoff_ts
                except OSError:
                    is_expired = False
            if is_expired:
                try:
                    size = item.stat().st_size
                    item.unlink()
                    removed_files += 1
                    freed_bytes += size
                except OSError:
                    pass

    return {
        "removed_files": removed_files,
        "freed_bytes": freed_bytes,
        "retention_days": retention_days,
    }

"""Track A Microlog JSONL reader & writer."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from collector.sanitizer import sanitize_text

DEFAULT_LOCAL_DATA_DIR = Path.home() / ".worklog-studio"


def get_micrologs_dir(local_data_dir: Path = DEFAULT_LOCAL_DATA_DIR) -> Path:
    return local_data_dir / "micrologs"


def append_microlog(
    entry: Dict[str, Any],
    local_data_dir: Path = DEFAULT_LOCAL_DATA_DIR,
) -> Path:
    """Sanitize and append a Track A microlog JSON line to micrologs/YYYY-MM-DD.jsonl."""
    date_str = str(entry.get("date") or "")
    if not date_str:
        raise ValueError("microlog entry must include 'date' (YYYY-MM-DD)")

    sanitized = dict(entry)
    for field in ("title", "summary", "outcome"):
        if isinstance(sanitized.get(field), str):
            sanitized[field] = sanitize_text(sanitized[field])
    if isinstance(sanitized.get("report"), dict):
        rep = dict(sanitized["report"])
        for rfield in ("title", "content"):
            if isinstance(rep.get(rfield), str):
                rep[rfield] = sanitize_text(rep[rfield])
        sanitized["report"] = rep

    micrologs_dir = get_micrologs_dir(local_data_dir)
    micrologs_dir.mkdir(parents=True, exist_ok=True)
    target_file = micrologs_dir / f"{date_str}.jsonl"
    with target_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(sanitized, ensure_ascii=False) + "\n")
    return target_file


def parse_microlog_date(
    target_date: str,
    local_data_dir: Path = DEFAULT_LOCAL_DATA_DIR,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Read Track A micrologs for target_date into (tasks, reports)."""
    path = get_micrologs_dir(local_data_dir) / f"{target_date}.jsonl"
    if not path.is_file():
        return [], []

    tasks_by_key: Dict[str, Dict[str, Any]] = {}
    reports_by_key: Dict[str, Dict[str, Any]] = {}

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return [], []

    for idx, line in enumerate(lines):
        raw = line.strip()
        if not raw:
            continue
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(item, dict):
            continue

        ext_key = str(
            item.get("external_key")
            or f"microlog:{target_date}:{item.get('project_id', 'misc')}:{idx}"
        )
        status_val = str(item.get("status") or "done")
        if status_val == "todo":
            start_time = str(item.get("start_time") or "")
            end_time = str(item.get("end_time") or "")
        else:
            start_time = str(item.get("start_time") or "09:00")
            end_time = str(item.get("end_time") or "09:15")

        task = {
            "date": str(item.get("date") or target_date),
            "start_time": start_time,
            "end_time": end_time,
            "project_id": str(item.get("project_id") or "misc"),
            "source": str(item.get("source") or "manual"),
            "category": str(item.get("category") or "feature"),
            "status": status_val,
            "title": sanitize_text(str(item.get("title") or "")),
            "summary": sanitize_text(str(item.get("summary") or "")),
            "outcome": sanitize_text(str(item.get("outcome") or "")),
            "tags": list(item.get("tags") or []),
            "external_key": ext_key,
        }
        tasks_by_key[ext_key] = task

        rep = item.get("report")
        if isinstance(rep, dict) and rep.get("content"):
            rep_key = str(rep.get("external_key") or f"microlog-report:{ext_key}")
            reports_by_key[rep_key] = {
                "date": task["date"],
                "project_id": task["project_id"],
                "task_external_key": ext_key,
                "title": sanitize_text(str(rep.get("title") or task["title"] or "工作报告")),
                "format": str(rep.get("format") or "markdown"),
                "content": sanitize_text(str(rep.get("content") or "")),
                "source_path": str(rep.get("source_path") or ""),
                "external_key": rep_key,
            }

    tasks = sorted(tasks_by_key.values(), key=lambda t: (t["start_time"], t["end_time"], t["external_key"]))
    reports = list(reports_by_key.values())
    return tasks, reports

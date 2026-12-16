#!/usr/bin/env python3
"""Command-line interface (`worklog`) for Worklog Studio collector."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

# Allow running directly as a script (e.g. via ~/.local/bin/worklog symlink/wrapper)
_PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(_PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_ROOT))

from collector.classifier import classify_category, resolve_project_id
from collector.parsers import DEFAULT_TZ_NAME, extract_report_title, get_tz
from collector.parsers.microlog_parser import append_microlog
from collector.sanitizer import sanitize_text
from collector.sync_client import (
    DEFAULT_CONFIG_PATH,
    _api_request,
    cleanup_local_cache,
    fetch_server_projects,
    get_local_data_dir,
    load_config,
    load_pending_queue,
    push_or_queue,
    save_config,
    sync_dates,
)


def _now_local(cfg: Dict[str, Any]) -> datetime:
    tz = get_tz(str(cfg.get("timezone") or DEFAULT_TZ_NAME))
    return datetime.now(tz)


def _date_range(start_date: str, end_date: str) -> List[str]:
    d0 = datetime.strptime(start_date, "%Y-%m-%d").date()
    d1 = datetime.strptime(end_date, "%Y-%m-%d").date()
    if d1 < d0:
        raise ValueError("--to must be >= --from")
    out: List[str] = []
    cur = d0
    while cur <= d1:
        out.append(cur.strftime("%Y-%m-%d"))
        cur += timedelta(days=1)
    return out


def _cmd_init_config(args: argparse.Namespace) -> int:
    cfg = load_config(Path(args.config))
    if args.server_url is not None:
        cfg["server_url"] = args.server_url.strip().rstrip("/")
    if args.token is not None:
        cfg["api_token"] = args.token.strip()
    if args.timezone:
        cfg["timezone"] = args.timezone.strip()
    if args.retention_days is not None:
        cfg["retention_days"] = int(args.retention_days)
    if args.local_data_dir:
        cfg["local_data_dir"] = args.local_data_dir.strip()

    saved_path = save_config(cfg, Path(args.config))
    print(json.dumps({"ok": True, "config_path": str(saved_path), "server_url": cfg["server_url"]}, ensure_ascii=False))
    return 0


def _cmd_log(args: argparse.Namespace) -> int:
    cfg = load_config(Path(args.config))
    now_dt = _now_local(cfg)
    date_str = args.date or now_dt.strftime("%Y-%m-%d")

    if args.start and args.end:
        start_time, end_time = args.start, args.end
    elif args.status == "todo":
        start_time = args.start or ""
        end_time = args.end or ""
    elif args.start:
        start_dt = datetime.strptime(args.start, "%H:%M")
        end_dt = min(start_dt + timedelta(minutes=15), start_dt.replace(hour=23, minute=59))
        start_time, end_time = args.start, end_dt.strftime("%H:%M")
    elif args.end:
        end_dt = datetime.strptime(args.end, "%H:%M")
        start_dt = max(end_dt - timedelta(minutes=15), end_dt.replace(hour=0, minute=0))
        start_time, end_time = start_dt.strftime("%H:%M"), args.end
    else:
        end_time = now_dt.strftime("%H:%M")
        start_dt = max(now_dt - timedelta(minutes=15), now_dt.replace(hour=0, minute=0, second=0, microsecond=0))
        start_time = start_dt.strftime("%H:%M")

    server_projects = [] if args.no_push else fetch_server_projects(cfg, timeout=5)
    project_id = resolve_project_id(args.project, projects=server_projects)

    title = sanitize_text(args.title.strip())
    summary = sanitize_text((args.summary or "").strip())
    outcome = sanitize_text((args.outcome or "").strip())
    category = args.category or classify_category(title=title, text=f"{summary}\n{outcome}")
    tags = [t.strip() for t in (args.tags or "").split(",") if t.strip()]

    digest = hashlib.sha1(
        f"{date_str}|{start_time}|{end_time}|{project_id}|{args.source}|{title}".encode("utf-8")
    ).hexdigest()[:12]
    ext_key = f"microlog:{date_str}:{project_id}:{digest}"

    entry: Dict[str, Any] = {
        "date": date_str,
        "start_time": start_time,
        "end_time": end_time,
        "project_id": project_id,
        "source": args.source,
        "category": category,
        "status": args.status,
        "title": title,
        "summary": summary,
        "outcome": outcome,
        "tags": tags,
        "external_key": ext_key,
    }

    report_paths = args.report or []
    extra_reports: List[Dict[str, Any]] = []
    for raw_rep in report_paths:
        rep_path = Path(raw_rep).expanduser().resolve()
        if not rep_path.is_file():
            print(f"Error: report file not found: {rep_path}", file=sys.stderr)
            return 1
        raw_content = rep_path.read_text(encoding="utf-8")
        clean_content = sanitize_text(raw_content)
        fmt = "html" if rep_path.suffix.lower() in {".html", ".htm"} else "markdown"
        rep_title = sanitize_text(extract_report_title(clean_content, rep_path.name))
        extra_reports.append(
            {
                "date": date_str,
                "project_id": project_id,
                "task_external_key": ext_key,
                "title": rep_title,
                "format": fmt,
                "content": clean_content,
                "source_path": rep_path.name,
                "external_key": f"microlog-report:{digest}:{rep_path.name}",
            }
        )
    if extra_reports:
        entry["report"] = extra_reports[0]
        if len(extra_reports) > 1:
            entry["reports"] = extra_reports

    data_dir = get_local_data_dir(cfg)
    jsonl_path = append_microlog(entry, local_data_dir=data_dir)

    result: Dict[str, Any] = {
        "ok": True,
        "saved_microlog": str(jsonl_path),
        "external_key": ext_key,
        "project_id": project_id,
    }
    if args.no_push:
        result["pushed"] = False
        result["skipped_push"] = True
    else:
        push_res = push_or_queue("/api/microlog", entry, cfg, local_data_dir=data_dir)
        result.update(push_res)

    print(json.dumps(result, ensure_ascii=False))
    return 0


def _cmd_sync(args: argparse.Namespace) -> int:
    cfg = load_config(Path(args.config))
    now_dt = _now_local(cfg)
    anchor_date = datetime.strptime(args.date, "%Y-%m-%d").date() if args.date else now_dt.date()
    days = max(1, int(args.days))
    target_dates = [
        (anchor_date - timedelta(days=offset)).strftime("%Y-%m-%d")
        for offset in range(days - 1, -1, -1)
    ]

    res = sync_dates(
        target_dates=target_dates,
        cfg=cfg,
        mode=args.mode,
        run_ai_refine=not args.no_ai,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


def _cmd_backfill(args: argparse.Namespace) -> int:
    cfg = load_config(Path(args.config))
    target_dates = _date_range(args.from_date, args.to_date)
    per_day: List[Dict[str, Any]] = []
    tot_tasks = 0
    tot_reports = 0
    for d_str in target_dates:
        res = sync_dates(
            target_dates=[d_str],
            cfg=cfg,
            mode="backfill",
            run_ai_refine=not args.no_ai,
        )
        tot_tasks += int(res.get("tasks_collected", 0))
        tot_reports += int(res.get("reports_collected", 0))
        per_day.append(
            {
                "date": d_str,
                "tasks": res.get("tasks_collected", 0),
                "reports": res.get("reports_collected", 0),
                "pushed": res.get("pushed", False),
                "ai_refined_days": (res.get("response") or {}).get("ai_refined_days", []),
                "error": res.get("error"),
            }
        )
    print(
        json.dumps(
            {
                "ok": all(item["pushed"] for item in per_day),
                "days_processed": len(per_day),
                "total_tasks_collected": tot_tasks,
                "total_reports_collected": tot_reports,
                "days": per_day,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    cfg = load_config(Path(args.config))
    data_dir = get_local_data_dir(cfg)
    pending = load_pending_queue(data_dir)
    microlog_files = sorted((data_dir / "micrologs").glob("*.jsonl")) if (data_dir / "micrologs").is_dir() else []

    token = str(cfg.get("api_token") or "")
    token_preview = f"***{token[-4:]}" if len(token) >= 4 else ("(set)" if token else "(unset)")

    codex_state = Path.home() / ".codex" / "state_5.sqlite"
    codex_hist = Path.home() / ".codex" / "thread_history_1.sqlite"
    agy_db = Path.home() / ".gemini" / "antigravity" / "conversation_summaries.db"

    status: Dict[str, Any] = {
        "config_path": str(args.config),
        "server_url": cfg.get("server_url") or "(unset)",
        "api_token": token_preview,
        "timezone": cfg.get("timezone"),
        "local_data_dir": str(data_dir),
        "pending_queue_count": len(pending),
        "microlog_days_cached": len(microlog_files),
        "sources": {
            "codex_state_db": codex_state.is_file(),
            "codex_history_db": codex_hist.is_file(),
            "antigravity_db": agy_db.is_file(),
        },
        "server_reachable": False,
    }

    if cfg.get("server_url"):
        try:
            health = _api_request(str(cfg["server_url"]), token, "GET", "/health", timeout=5)
            status["server_reachable"] = bool(health.get("ok", True))
            status["server_health"] = health
        except Exception as exc:
            status["server_error"] = str(exc)

    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0


def _cmd_cleanup(args: argparse.Namespace) -> int:
    cfg = load_config(Path(args.config))
    data_dir = get_local_data_dir(cfg)
    days = int(args.days if args.days is not None else cfg.get("retention_days", 14))
    local_res = cleanup_local_cache(local_data_dir=data_dir, retention_days=days)

    out: Dict[str, Any] = {"ok": True, "local": local_res}
    if cfg.get("server_url"):
        try:
            srv_res = _api_request(
                str(cfg["server_url"]),
                str(cfg.get("api_token") or ""),
                "POST",
                "/api/maintenance/cleanup",
                payload={},
                timeout=15,
            )
            out["server"] = srv_res
        except Exception as exc:
            out["server_error"] = str(exc)

    print(json.dumps(out, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="worklog", description="Worklog Studio Mac Collector CLI")
    parser.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG_PATH),
        help="Path to worklog config.json (default: ~/.worklog-studio/config.json)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-config", help="Initialize or update local collector config")
    p_init.add_argument("--server-url", default=None, help="Worklog Studio server base URL")
    p_init.add_argument("--token", default=None, help="Bearer API token")
    p_init.add_argument("--timezone", default=None, help="IANA timezone (default: Asia/Shanghai)")
    p_init.add_argument("--retention-days", type=int, default=None, help="Local cache retention days")
    p_init.add_argument("--local-data-dir", default=None, help="Local data directory")
    p_init.set_defaults(func=_cmd_init_config)

    p_log = sub.add_parser("log", help="Record a Track A microlog task")
    p_log.add_argument("--project", required=True, help="Project ID or name")
    p_log.add_argument("--title", required=True, help="Task title")
    p_log.add_argument("--source", default="manual", choices=["codex", "antigravity", "manual"])
    p_log.add_argument("--date", default=None, help="Date YYYY-MM-DD (default: today)")
    p_log.add_argument("--start", default=None, help="Start time HH:MM")
    p_log.add_argument("--end", default=None, help="End time HH:MM")
    p_log.add_argument("--status", default="done", choices=["done", "in_progress", "blocked", "todo"])
    p_log.add_argument(
        "--category",
        default=None,
        choices=["feature", "bugfix", "optimize", "ops", "research", "report", "misc"],
    )
    p_log.add_argument("--summary", default="", help="Task summary")
    p_log.add_argument("--outcome", default="", help="Task outcome")
    p_log.add_argument("--tags", default="", help="Comma-separated tags")
    p_log.add_argument(
        "--report",
        action="append",
        default=None,
        help="Path to local .md or .html report file (may be repeated)",
    )
    p_log.add_argument("--no-push", action="store_true", help="Write local microlog only without pushing")
    p_log.set_defaults(func=_cmd_log)

    p_sync = sub.add_parser("sync", help="Run dual-track merge and sync to server")
    p_sync.add_argument("--date", default=None, help="Anchor date YYYY-MM-DD (default: today)")
    p_sync.add_argument("--days", type=int, default=1, help="Number of days ending on anchor date")
    p_sync.add_argument("--mode", default="manual", choices=["pre_sync", "daily_final", "manual"])
    p_sync.add_argument("--no-ai", action="store_true", help="Disable server-side AI refinement")
    p_sync.set_defaults(func=_cmd_sync)

    p_backfill = sub.add_parser("backfill", help="Backfill a date range")
    p_backfill.add_argument("--from", dest="from_date", required=True, help="Start date YYYY-MM-DD")
    p_backfill.add_argument("--to", dest="to_date", required=True, help="End date YYYY-MM-DD")
    p_backfill.add_argument("--no-ai", action="store_true", help="Disable server-side AI refinement")
    p_backfill.set_defaults(func=_cmd_backfill)

    p_status = sub.add_parser("status", help="Show collector configuration and sync status")
    p_status.set_defaults(func=_cmd_status)

    p_clean = sub.add_parser("cleanup", help="Prune local caches older than retention days")
    p_clean.add_argument("--days", type=int, default=None, help="Retention days (default: 14)")
    p_clean.set_defaults(func=_cmd_cleanup)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())

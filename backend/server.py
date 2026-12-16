"""Zero-dependency HTTP server for Worklog Studio."""

from __future__ import annotations

import hmac
import ipaddress
import json
import logging
import mimetypes
import signal
import threading
import urllib.parse
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .cleanup import disk_free_mb, get_storage_stats, read_last_cleanup, run_cleanup
from .config import Config
from .db import (
    ConflictError,
    NotFoundError,
    ValidationError,
    WorklogDB,
    _shanghai_today_str,
    utc_now_iso,
    validate_date,
)
from .exporter import export_worklog
from .summarizer import (
    generate_monthly_summary,
    reconcile_open_tasks_with_ai,
    refine_daily_report,
    refine_raw_tasks,
)

LOGGER = logging.getLogger("worklog.server")

_STATIC_MIME_OVERRIDES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}

_HTML_SANDBOX_CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'self'"
)


class PayloadTooLargeError(ValueError):
    """Raised when HTTP request body exceeds configured limit."""


def is_loopback_address(ip_str: str) -> bool:
    """Return True if IP address is a true loopback interface address."""
    if not ip_str:
        return False
    cleaned = ip_str.split("%", 1)[0].strip()
    try:
        addr = ipaddress.ip_address(cleaned)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        return addr.ipv4_mapped.is_loopback
    return addr.is_loopback


def strip_worklog_prefix(raw_path: str) -> str:
    """Strip optional leading /worklog mount prefix transparently."""
    if raw_path == "/worklog" or raw_path == "/worklog/":
        return "/"
    if raw_path.startswith("/worklog/"):
        stripped = raw_path[len("/worklog") :]
        return stripped or "/"
    return raw_path or "/"


def _parse_bool_flag(val: str, default: bool = False) -> bool:
    if val == "":
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


class WorklogHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP server carrying shared Config and WorklogDB instances."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: Tuple[str, int], config: Config, db: WorklogDB):
        self.config = config
        self.db = db
        super().__init__(server_address, WorklogRequestHandler)


class WorklogRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler implementing Worklog Studio REST API & static UI."""

    protocol_version = "HTTP/1.1"
    server: WorklogHTTPServer

    def log_message(self, format: str, *args: Any) -> None:
        LOGGER.info("%s - %s", self.address_string(), format % args)

    # ------------------------------------------------------------------
    # Response helpers
    # ------------------------------------------------------------------

    def _send_common_security_headers(self, *, skip_cache_control: bool = False) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if not skip_cache_control:
            self.send_header("Cache-Control", "no-store")

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        extra_headers: Optional[Dict[str, str]] = None,
        head_only: bool = False,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        has_cc = bool(extra_headers and any(k.lower() == "cache-control" for k in extra_headers))
        self._send_common_security_headers(skip_cache_control=has_cc)
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        if not head_only and body:
            self.wfile.write(body)

    def _send_json(self, status: int, data: Any, *, head_only: bool = False) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, raw, "application/json; charset=utf-8", head_only=head_only)

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"ok": False, "error": message})

    # ------------------------------------------------------------------
    # Auth & request parsing
    # ------------------------------------------------------------------

    def _auth_context(self) -> Tuple[bool, bool]:
        client_ip = self.client_address[0] if self.client_address else ""
        loopback = is_loopback_address(client_ip)
        if loopback:
            return True, True

        expected = self.server.config.get_api_token()
        if not expected:
            return False, False

        auth_header = self.headers.get("Authorization", "")
        if len(auth_header) > 7 and auth_header[:7].lower() == "bearer ":
            provided = auth_header[7:].strip()
            if provided and hmac.compare_digest(provided, expected):
                return True, False
        return False, False

    def _read_chunked_body(self, max_bytes: int) -> bytes:
        chunks: List[bytes] = []
        total = 0
        while True:
            size_line = self.rfile.readline(64)
            if not size_line:
                raise ValidationError("Incomplete chunked request body")
            size_str = size_line.split(b";", 1)[0].strip()
            try:
                chunk_size = int(size_str, 16)
            except ValueError as exc:
                raise ValidationError("Invalid chunk size") from exc
            if chunk_size < 0:
                raise ValidationError("Invalid negative chunk size")
            if chunk_size == 0:
                while True:
                    trailer = self.rfile.readline(1024)
                    if not trailer or trailer in (b"\r\n", b"\n"):
                        break
                break
            total += chunk_size
            if total > max_bytes:
                raise PayloadTooLargeError("Request body exceeds 16MB limit")
            data = self.rfile.read(chunk_size)
            if len(data) != chunk_size:
                raise ValidationError("Truncated chunked body")
            chunks.append(data)
            crlf = self.rfile.read(2)
            if crlf not in (b"\r\n", b"\n"):
                raise ValidationError("Malformed chunk terminator")
        return b"".join(chunks)

    def _read_json_body(self, *, allow_empty: bool = False) -> Dict[str, Any]:
        max_bytes = self.server.config.max_body_bytes
        transfer_encoding = self.headers.get("Transfer-Encoding", "").lower()
        raw_len = self.headers.get("Content-Length")

        if "chunked" in transfer_encoding:
            raw = self._read_chunked_body(max_bytes)
        elif raw_len is not None:
            try:
                content_len = int(raw_len)
            except ValueError as exc:
                raise ValidationError("Invalid Content-Length header") from exc
            if content_len < 0:
                raise ValidationError("Negative Content-Length header")
            if content_len > max_bytes:
                raise PayloadTooLargeError("Request body exceeds 16MB limit")
            raw = self.rfile.read(content_len) if content_len > 0 else b""
        else:
            raw = b""

        if not raw:
            if allow_empty:
                return {}
            raise ValidationError("Empty request body")

        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("Invalid JSON body") from exc
        if not isinstance(parsed, dict):
            raise ValidationError("JSON body must be an object")
        return parsed

    # ------------------------------------------------------------------
    # HTTP method dispatchers
    # ------------------------------------------------------------------

    def do_HEAD(self) -> None:
        self._dispatch("HEAD")

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def _dispatch(self, method: str) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = strip_worklog_prefix(parsed.path)
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)

        def q_str(key: str, default: str = "") -> str:
            vals = query.get(key)
            if not vals:
                return default
            return vals[0]

        is_authed, _ = self._auth_context()
        head_only = method == "HEAD"

        # Health endpoint has dual behavior for unauthenticated non-loopback probes
        if path == "/health" and method in ("GET", "HEAD"):
            if not is_authed:
                self._send_json(200, {"ok": True}, head_only=head_only)
                return
            self._send_json(
                200,
                {
                    "ok": True,
                    "service": "worklog-studio",
                    "db_ok": self.server.db.check_health(),
                    "disk_free_mb": disk_free_mb(self.server.config.data_dir),
                    "now": utc_now_iso(),
                },
                head_only=head_only,
            )
            return

        if not is_authed:
            self._send_error_json(401, "Unauthorized")
            return

        try:
            self._route_authenticated(method, path, q_str, head_only=head_only)
        except PayloadTooLargeError as exc:
            self._send_error_json(413, str(exc))
        except ValidationError as exc:
            self._send_error_json(400, str(exc))
        except NotFoundError as exc:
            self._send_error_json(404, str(exc))
        except ConflictError as exc:
            self._send_error_json(409, str(exc))
        except Exception as exc:  # noqa: BLE001
            LOGGER.exception("Unhandled error for %s %s", method, path)
            self._send_error_json(500, f"Internal server error: {type(exc).__name__}")

    def _route_authenticated(
        self,
        method: str,
        path: str,
        q_str,
        *,
        head_only: bool,
    ) -> None:
        db = self.server.db
        cfg = self.server.config
        segments = [urllib.parse.unquote(seg) for seg in path.strip("/").split("/") if seg]

        # ---------------- API routes ----------------
        if segments and segments[0] == "api":
            # /api/projects
            if segments == ["api", "projects"]:
                if method in ("GET", "HEAD"):
                    self._send_json(200, {"projects": db.list_projects(include_stats=True)}, head_only=head_only)
                    return
                if method == "POST":
                    proj = db.create_project(self._read_json_body())
                    self._send_json(201, {"project": proj})
                    return

            if len(segments) == 3 and segments[:2] == ["api", "projects"]:
                pid = segments[2]
                if method == "PATCH":
                    proj = db.update_project(pid, self._read_json_body())
                    self._send_json(200, {"project": proj})
                    return
                if method == "DELETE":
                    self._send_json(200, db.delete_project(pid))
                    return

            # /api/calendar
            if segments == ["api", "calendar"] and method in ("GET", "HEAD"):
                month = q_str("month", datetime.now().strftime("%Y-%m"))
                self._send_json(200, db.get_calendar(month), head_only=head_only)
                return

            # /api/days
            if segments == ["api", "days"] and method in ("GET", "HEAD"):
                days = db.list_days(
                    date_from=q_str("from"),
                    date_to=q_str("to"),
                    project_id=q_str("project_id"),
                    source=q_str("source"),
                    status=q_str("status"),
                    q=q_str("q"),
                )
                self._send_json(200, {"days": days}, head_only=head_only)
                return

            # /api/days/<date>
            if len(segments) == 3 and segments[:2] == ["api", "days"]:
                day_date = segments[2]
                if method in ("GET", "HEAD"):
                    self._send_json(200, db.get_day_detail(day_date), head_only=head_only)
                    return
                if method == "PUT":
                    day = db.upsert_daily_report(day_date, self._read_json_body(), mark_edited=True)
                    self._send_json(200, {"day": day})
                    return
                if method == "DELETE":
                    with_tasks = _parse_bool_flag(q_str("with_tasks", "1"), default=True)
                    self._send_json(200, db.delete_day(day_date, with_tasks=with_tasks))
                    return

            # /api/days/<date>/regenerate
            if len(segments) == 4 and segments[:2] == ["api", "days"] and segments[3] == "regenerate":
                if method == "POST":
                    day_date = validate_date(segments[2], "date")
                    detail = db.get_day_detail(day_date)
                    projects = db.list_projects(include_stats=False)
                    generated, ai_refined = refine_daily_report(
                        cfg,
                        day_date,
                        detail["tasks"],
                        detail["reports"],
                        projects,
                        allow_llm=True,
                    )
                    day = db.upsert_daily_report(
                        day_date,
                        generated,
                        mark_edited=False,
                        sync_meta={"mode": "regenerate", "ai_refined": ai_refined},
                    )
                    self._send_json(200, {"day": day, "ai_refined": ai_refined})
                    return

            # /api/tasks
            if segments == ["api", "tasks"]:
                if method in ("GET", "HEAD"):
                    raw_limit = q_str("limit", "200")
                    try:
                        limit = int(raw_limit)
                    except ValueError as exc:
                        raise ValidationError("Invalid limit parameter") from exc
                    tasks = db.list_tasks(
                        date=q_str("date"),
                        date_from=q_str("from"),
                        date_to=q_str("to"),
                        project_id=q_str("project_id"),
                        source=q_str("source"),
                        status=q_str("status"),
                        q=q_str("q"),
                        limit=limit,
                    )
                    self._send_json(200, {"tasks": tasks}, head_only=head_only)
                    return
                if method == "POST":
                    task = db.create_task(self._read_json_body())
                    self._send_json(201, {"task": task})
                    return

            # /api/open-tasks
            if segments == ["api", "open-tasks"] and method in ("GET", "HEAD"):
                result = db.list_open_tasks(
                    project_id=q_str("project_id"),
                    status=q_str("status"),
                    source=q_str("source"),
                    q=q_str("q"),
                    today_str=q_str("today"),
                )
                self._send_json(200, result, head_only=head_only)
                return

            # /api/open-tasks/reconcile
            if segments == ["api", "open-tasks", "reconcile"] and method == "POST":
                body = self._read_json_body(allow_empty=True)
                raw_target = body.get("target_date")
                target_date = (
                    validate_date(raw_target, "target_date")
                    if raw_target
                    else _shanghai_today_str()
                )
                raw_lookback = body.get("lookback_days", 14)
                try:
                    lookback_days = int(raw_lookback)
                except (TypeError, ValueError) as exc:
                    raise ValidationError("Invalid lookback_days") from exc
                if lookback_days < 1 or lookback_days > 90:
                    raise ValidationError("lookback_days must be between 1 and 90")

                start_date = (
                    datetime.strptime(target_date, "%Y-%m-%d").date()
                    - timedelta(days=lookback_days)
                ).strftime("%Y-%m-%d")

                projects = db.list_projects(include_stats=False)
                recent_done = db.list_tasks(
                    date_from=start_date,
                    date_to=target_date,
                    status="done",
                    limit=500,
                )
                project_ids = sorted({t["project_id"] for t in recent_done})
                open_tasks = db.find_open_tasks_before(target_date, project_ids)

                closed: List[Dict[str, Any]] = []
                closed_dates = set()
                if open_tasks and recent_done and cfg.is_llm_configured():
                    open_map = {t["id"]: t for t in open_tasks}
                    matches = reconcile_open_tasks_with_ai(cfg, open_tasks, recent_done, projects)
                    for m in matches:
                        oid = m["open_task_id"]
                        orig = open_map.get(oid)
                        if not orig:
                            continue
                        db.auto_close_task(oid, target_date, m["reason"])
                        closed_dates.add(orig["date"])
                        closed.append(
                            {
                                "id": oid,
                                "date": orig["date"],
                                "title": orig["title"],
                                "reason": m["reason"],
                                "closed_date": target_date,
                            }
                        )

                for d in sorted(closed_dates):
                    existing_dr = db.get_daily_report_raw(d)
                    if existing_dr and existing_dr["is_edited"]:
                        continue
                    detail = db.get_day_detail(d)
                    generated, _ = refine_daily_report(
                        cfg,
                        d,
                        detail["tasks"],
                        detail["reports"],
                        projects,
                        allow_llm=False,
                    )
                    db.upsert_daily_report(
                        d,
                        generated,
                        mark_edited=False,
                        sync_meta={"mode": "reconcile", "ai_refined": False},
                    )

                self._send_json(
                    200,
                    {"ok": True, "closed_count": len(closed), "closed": closed},
                )
                return

            # /api/tasks/<id>
            if len(segments) == 3 and segments[:2] == ["api", "tasks"]:
                tid = segments[2]
                if method == "PATCH":
                    task = db.update_task(tid, self._read_json_body())
                    self._send_json(200, {"task": task})
                    return
                if method == "DELETE":
                    delete_reports = _parse_bool_flag(q_str("delete_reports", "0"), default=False)
                    self._send_json(200, db.delete_task(tid, delete_reports=delete_reports))
                    return

            # /api/reports
            if segments == ["api", "reports"]:
                if method in ("GET", "HEAD"):
                    reports = db.list_reports(
                        project_id=q_str("project_id"),
                        date=q_str("date"),
                        date_from=q_str("from"),
                        date_to=q_str("to"),
                        task_id=q_str("task_id"),
                        q=q_str("q"),
                    )
                    self._send_json(200, {"reports": reports}, head_only=head_only)
                    return
                if method == "POST":
                    report = db.create_report(self._read_json_body())
                    self._send_json(201, {"report": report})
                    return

            # /api/reports/<id>
            if len(segments) == 3 and segments[:2] == ["api", "reports"]:
                rid = segments[2]
                if method in ("GET", "HEAD"):
                    self._send_json(200, {"report": db.get_report(rid)}, head_only=head_only)
                    return
                if method == "PATCH":
                    report = db.update_report(rid, self._read_json_body())
                    self._send_json(200, {"report": report})
                    return
                if method == "DELETE":
                    self._send_json(200, db.delete_report(rid))
                    return

            # /api/reports/<id>/raw
            if len(segments) == 4 and segments[:2] == ["api", "reports"] and segments[3] == "raw":
                if method in ("GET", "HEAD"):
                    rep = db.get_report(segments[2])
                    fmt = rep["format"]
                    body = rep["content"].encode("utf-8")
                    extra_headers: Dict[str, str] = {}
                    if fmt == "html":
                        ctype = "text/html; charset=utf-8"
                        extra_headers["Content-Security-Policy"] = _HTML_SANDBOX_CSP
                    elif fmt == "markdown":
                        ctype = "text/markdown; charset=utf-8"
                    else:
                        ctype = "text/plain; charset=utf-8"
                    self._send_bytes(
                        200,
                        body,
                        ctype,
                        extra_headers=extra_headers,
                        head_only=head_only,
                    )
                    return

            # /api/export
            if segments == ["api", "export"] and method in ("GET", "HEAD"):
                now_dt = datetime.now()
                default_from = now_dt.strftime("%Y-%m-01")
                default_to = now_dt.strftime("%Y-%m-%d")
                date_from = q_str("from", default_from) or default_from
                date_to = q_str("to", default_to) or default_to
                fmt = q_str("format", "ai_md") or "ai_md"
                include_reports = _parse_bool_flag(q_str("include_reports", "1"), default=True)
                envelope = _parse_bool_flag(q_str("envelope", "0"), default=False)

                content, ctype, filename, stats = export_worklog(
                    db,
                    date_from=date_from,
                    date_to=date_to,
                    project_id=q_str("project_id"),
                    fmt=fmt,
                    include_reports=include_reports,
                )
                if envelope:
                    self._send_json(
                        200,
                        {
                            "filename": filename,
                            "format": fmt,
                            "content": content,
                            "stats": stats,
                        },
                        head_only=head_only,
                    )
                    return

                self._send_bytes(
                    200,
                    content.encode("utf-8"),
                    ctype,
                    extra_headers={
                        "Content-Disposition": f'attachment; filename="{filename}"'
                    },
                    head_only=head_only,
                )
                return

            # /api/ai/monthly-summary
            if segments == ["api", "ai", "monthly-summary"] and method == "POST":
                body = self._read_json_body()
                date_from = validate_date(body.get("from"), "from")
                date_to = validate_date(body.get("to"), "to")
                if date_from > date_to:
                    raise ValidationError("'from' date must not be after 'to' date")
                project_id = str(body.get("project_id") or "").strip()
                style = str(body.get("style") or "executive").strip()
                if style not in ("executive", "detailed", "okr"):
                    raise ValidationError(f"Invalid summary style: {style}")

                projects = db.list_projects(include_stats=False)
                tasks = db.list_tasks(
                    date_from=date_from, date_to=date_to, project_id=project_id, limit=1000
                )
                reports = db.list_reports(
                    date_from=date_from, date_to=date_to, project_id=project_id
                )
                markdown, ai_refined, stats = generate_monthly_summary(
                    cfg, date_from, date_to, tasks, reports, projects, style=style
                )
                self._send_json(
                    200,
                    {"markdown": markdown, "ai_refined": ai_refined, "stats": stats},
                )
                return

            # /api/ingest
            if segments == ["api", "ingest"] and method == "POST":
                body = self._read_json_body()
                self._handle_ingest(body)
                return

            # /api/microlog
            if segments == ["api", "microlog"] and method == "POST":
                body = self._read_json_body()
                res = db.microlog(body)
                task_date = res["task"]["date"]
                existing_dr = db.get_daily_report_raw(task_date)
                if not existing_dr or not existing_dr["is_edited"]:
                    detail = db.get_day_detail(task_date)
                    projects = db.list_projects(include_stats=False)
                    generated, _ = refine_daily_report(
                        cfg,
                        task_date,
                        detail["tasks"],
                        detail["reports"],
                        projects,
                        allow_llm=False,
                    )
                    db.upsert_daily_report(
                        task_date,
                        generated,
                        mark_edited=False,
                        sync_meta={"mode": "microlog", "ai_refined": False},
                    )
                db.record_sync_run(
                    mode="microlog",
                    target_dates=[task_date],
                    tasks_upserted=1,
                    reports_upserted=1 if res["report"] else 0,
                    ai_refined=0,
                    status="ok",
                )
                self._send_json(200, res)
                return

            # /api/sync-status
            if segments == ["api", "sync-status"] and method in ("GET", "HEAD"):
                self._send_json(
                    200,
                    {
                        "runs": db.list_sync_runs(limit=20),
                        "storage": get_storage_stats(cfg),
                        "llm_configured": cfg.is_llm_configured(),
                        "last_cleanup": read_last_cleanup(cfg),
                    },
                    head_only=head_only,
                )
                return

            # /api/maintenance/cleanup
            if segments == ["api", "maintenance", "cleanup"] and method == "POST":
                _ = self._read_json_body(allow_empty=True)
                result = run_cleanup(cfg, db=db)
                self._send_json(200, result)
                return

            self._send_error_json(404, f"API endpoint not found: {path}")
            return

        # ---------------- Static frontend serving ----------------
        if method in ("GET", "HEAD"):
            self._serve_static(path, head_only=head_only)
            return

        self._send_error_json(404, f"Endpoint not found: {path}")

    def _handle_ingest(self, body: Dict[str, Any]) -> None:
        db = self.server.db
        cfg = self.server.config

        mode = str(body.get("mode") or "manual").strip()
        raw_tasks = body.get("tasks", [])
        raw_reports = body.get("reports", [])
        if not isinstance(raw_tasks, list) or not isinstance(raw_reports, list):
            raise ValidationError("'tasks' and 'reports' must be arrays")

        has_explicit_dates = "target_dates" in body and body["target_dates"] is not None
        if has_explicit_dates:
            if not isinstance(body["target_dates"], list):
                raise ValidationError("'target_dates' must be an array of YYYY-MM-DD strings")
            target_dates = [validate_date(d, "target_dates[]") for d in body["target_dates"]]
        else:
            target_dates = []

        run_ai_refine = bool(body.get("run_ai_refine", True))
        projects = db.list_projects(include_stats=False)

        tasks_to_ingest = [dict(t) if isinstance(t, dict) else t for t in raw_tasks]
        if run_ai_refine and cfg.is_llm_configured():
            eligible = db.find_tasks_for_ingest_refine(tasks_to_ingest)
            if eligible:
                refined_eligible, _ = refine_raw_tasks(cfg, eligible, projects)
                for item in refined_eligible:
                    idx = item.get("_ingest_index")
                    if isinstance(idx, int) and 0 <= idx < len(tasks_to_ingest):
                        cleaned = dict(item)
                        cleaned.pop("_ingest_index", None)
                        tasks_to_ingest[idx] = cleaned

        ingest_stats = db.ingest_items(tasks_to_ingest, raw_reports)

        refresh_dates = target_dates if has_explicit_dates else ingest_stats["touched_dates"]
        auto_closed_items: List[Dict[str, Any]] = []
        reconciled_closed_dates = set()

        if run_ai_refine and cfg.is_llm_configured():
            for d in sorted(refresh_dates):
                done_on_d = db.list_tasks(date=d, status="done", limit=500)
                if not done_on_d:
                    continue
                pids = sorted({t["project_id"] for t in done_on_d})
                earlier_open = db.find_open_tasks_before(d, pids)
                if not earlier_open:
                    continue
                open_map = {t["id"]: t for t in earlier_open}
                matches = reconcile_open_tasks_with_ai(cfg, earlier_open, done_on_d, projects)
                for m in matches:
                    oid = m["open_task_id"]
                    orig = open_map.get(oid)
                    if not orig:
                        continue
                    db.auto_close_task(oid, d, m["reason"])
                    reconciled_closed_dates.add(orig["date"])
                    auto_closed_items.append(
                        {
                            "id": oid,
                            "date": orig["date"],
                            "title": orig["title"],
                            "reason": m["reason"],
                            "closed_date": d,
                        }
                    )

        ai_refined_days: List[str] = []

        for d in refresh_dates:
            existing_dr = db.get_daily_report_raw(d)
            if existing_dr and existing_dr["is_edited"]:
                continue
            detail = db.get_day_detail(d)
            if not detail["tasks"] and not detail["reports"] and not existing_dr:
                continue
            generated, used_llm = refine_daily_report(
                cfg,
                d,
                detail["tasks"],
                detail["reports"],
                projects,
                allow_llm=run_ai_refine,
            )
            db.upsert_daily_report(
                d,
                generated,
                mark_edited=False,
                sync_meta={"mode": mode, "ai_refined": used_llm},
            )
            if used_llm:
                ai_refined_days.append(d)

        for d in sorted(reconciled_closed_dates - set(refresh_dates)):
            existing_dr = db.get_daily_report_raw(d)
            if existing_dr and existing_dr["is_edited"]:
                continue
            detail = db.get_day_detail(d)
            if not detail["tasks"] and not detail["reports"] and not existing_dr:
                continue
            generated, _ = refine_daily_report(
                cfg,
                d,
                detail["tasks"],
                detail["reports"],
                projects,
                allow_llm=False,
            )
            db.upsert_daily_report(
                d,
                generated,
                mark_edited=False,
                sync_meta={"mode": "reconcile", "ai_refined": False},
            )

        run_id = db.record_sync_run(
            mode=mode,
            target_dates=refresh_dates,
            tasks_upserted=ingest_stats["tasks_upserted"],
            reports_upserted=ingest_stats["reports_upserted"],
            ai_refined=len(ai_refined_days),
            status="ok",
            message=(
                f"tasks_skipped={ingest_stats['tasks_skipped']}, "
                f"reports_skipped={ingest_stats['reports_skipped']}, "
                f"auto_closed_count={len(auto_closed_items)}"
            ),
        )

        self._send_json(
            200,
            {
                "ok": True,
                "tasks_upserted": ingest_stats["tasks_upserted"],
                "tasks_skipped": ingest_stats["tasks_skipped"],
                "reports_upserted": ingest_stats["reports_upserted"],
                "reports_skipped": ingest_stats["reports_skipped"],
                "ai_refined_days": ai_refined_days,
                "auto_closed_count": len(auto_closed_items),
                "auto_closed": auto_closed_items,
                "run_id": run_id,
            },
        )

    def _serve_static(self, path: str, *, head_only: bool) -> None:
        fe_root = self.server.config.frontend_dir.resolve()
        rel_path = "index.html" if path == "/" else path.lstrip("/")
        if not rel_path:
            rel_path = "index.html"

        candidates = [rel_path]
        if rel_path.startswith("assets/"):
            stripped = rel_path[len("assets/"):]
            if stripped:
                candidates.append(stripped)

        target: Optional[Path] = None
        for cand in candidates:
            try:
                resolved = (fe_root / cand).resolve()
                resolved.relative_to(fe_root)
            except ValueError:
                self._send_error_json(404, "Not found")
                return
            if resolved.is_file():
                target = resolved
                break

        if target is None:
            self._send_error_json(404, f"Static file not found: {path}")
            return

        ext = target.suffix.lower()
        ctype = _STATIC_MIME_OVERRIDES.get(ext)
        if not ctype:
            guessed, _ = mimetypes.guess_type(str(target))
            ctype = guessed or "application/octet-stream"

        extra_headers: Optional[Dict[str, str]] = None
        if ext in (".css", ".js", ".svg", ".png", ".ico", ".woff2"):
            st = target.stat()
            etag = f'W/"{st.st_mtime_ns:x}-{st.st_size:x}"'
            extra_headers = {
                "Cache-Control": "private, max-age=3600",
                "ETag": etag,
            }
            if self.headers.get("If-None-Match", "").strip() == etag:
                self.send_response(304)
                self._send_common_security_headers(skip_cache_control=True)
                for k, v in extra_headers.items():
                    self.send_header(k, v)
                self.end_headers()
                return

        data = target.read_bytes()
        self._send_bytes(200, data, ctype, extra_headers=extra_headers, head_only=head_only)


def serve(config: Optional[Config] = None) -> None:
    """Start Worklog Studio HTTP servers for all configured bind hosts."""
    cfg = config or Config.from_env()
    cfg.ensure_dirs()
    db = WorklogDB(cfg.db_path)

    servers: List[WorklogHTTPServer] = []
    threads: List[threading.Thread] = []
    stop_event = threading.Event()

    for host in cfg.bind_hosts:
        srv = WorklogHTTPServer((host, cfg.port), cfg, db)
        servers.append(srv)
        t = threading.Thread(target=srv.serve_forever, name=f"http-{host}", daemon=True)
        t.start()
        threads.append(t)
        LOGGER.info("Worklog Studio listening on http://%s:%d", host, cfg.port)

    def _handle_signal(signum: int, _frame: Any) -> None:
        LOGGER.info("Received signal %d, shutting down...", signum)
        stop_event.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    try:
        while not stop_event.is_set():
            stop_event.wait(0.5)
    finally:
        for srv in servers:
            try:
                srv.shutdown()
                srv.server_close()
            except OSError:
                pass
        for t in threads:
            t.join(timeout=2.0)
        db.close()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    serve()


if __name__ == "__main__":
    main()

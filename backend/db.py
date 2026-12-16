"""SQLite persistence layer for Worklog Studio (stdlib only, thread-safe WAL)."""

from __future__ import annotations

import html
import json
import os
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore[assignment]

VALID_SOURCES = ("codex", "antigravity", "manual", "merged")
VALID_CATEGORIES = ("feature", "bugfix", "optimize", "ops", "research", "report", "misc")
VALID_STATUSES = ("done", "in_progress", "blocked", "todo")
VALID_REPORT_FORMATS = ("markdown", "html", "text")
VALID_SYNC_MODES = ("microlog", "pre_sync", "daily_final", "manual", "backfill")

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")
_SLUG_RE = re.compile(r"[^a-z0-9]+")
_HTML_BLOCK_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_HTML_TAG_RE = re.compile(r"<[^>]+>")


class ValidationError(ValueError):
    """Raised when request input fails schema or business validation."""


class NotFoundError(LookupError):
    """Raised when a requested resource does not exist."""


class ConflictError(RuntimeError):
    """Raised on uniqueness or state conflicts."""


DEFAULT_PROJECTS: List[Dict[str, Any]] = [
    {
        "id": "tk-schedule",
        "name": "TK发布排班台",
        "description": "TikTok 发布排班台、发布器、账号排期与创意工具",
        "color": "#3b82f6",
        "icon": "📅",
        "match_keywords": [
            "tk发布排班台",
            "tk发布排版台",
            "排班台",
            "排版台",
            "publisher",
            "tiktok",
            "短视频发布",
            "tk原链接",
            "对标视频",
            "博主",
        ],
        "sort_order": 10,
    },
    {
        "id": "andsee",
        "name": "andsee",
        "description": "andsee 产品研发、前端交互与业务功能",
        "color": "#10b981",
        "icon": "👁️",
        "match_keywords": ["andsee"],
        "sort_order": 20,
    },
    {
        "id": "ngs-proxy",
        "name": "NGSProxy",
        "description": "NGS Proxy / Office Proxy 代理网关、客户端与节点管理",
        "color": "#8b5cf6",
        "icon": "🛡️",
        "match_keywords": [
            "ngsproxy",
            "ngs proxy",
            "office-proxy",
            "office proxy",
            "ngs2",
            "sing-box",
            "代理",
            "vpn",
            "节点",
            "mihomo",
        ],
        "sort_order": 30,
    },
    {
        "id": "case",
        "name": "case",
        "description": "案例拆解、专项 Case 分析与复刻实验",
        "color": "#f59e0b",
        "icon": "🧪",
        "match_keywords": [
            "case",
            "案例",
            "复刻",
            "拆解",
            "测号",
            "实验",
            "retakes",
            "shortdrama",
            "jimeng",
        ],
        "sort_order": 40,
    },
    {
        "id": "misc",
        "name": "杂项",
        "description": "处理账号、二维码、环境排障、临时事务与工具维护",
        "color": "#64748b",
        "icon": "🧩",
        "match_keywords": [
            "账号",
            "二维码",
            "qrcode",
            "linktree",
            "鼠标",
            "portal",
            "门户",
            "bot",
            "worklog",
            "日报",
            "飞书",
            "考勤",
            "打卡",
        ],
        "sort_order": 99,
    },
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def validate_date(value: Any, field_name: str = "date") -> str:
    if not isinstance(value, str) or not _DATE_RE.match(value.strip()):
        raise ValidationError(f"Invalid {field_name}: expected YYYY-MM-DD")
    cleaned = value.strip()
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError as exc:
        raise ValidationError(f"Invalid {field_name}: {cleaned}") from exc
    return cleaned


def validate_month(value: Any) -> str:
    if not isinstance(value, str) or not _MONTH_RE.match(value.strip()):
        raise ValidationError("Invalid month: expected YYYY-MM")
    cleaned = value.strip()
    try:
        datetime.strptime(cleaned, "%Y-%m")
    except ValueError as exc:
        raise ValidationError(f"Invalid month: {cleaned}") from exc
    return cleaned


def normalize_time(value: Any, field_name: str = "time") -> str:
    if not isinstance(value, str):
        raise ValidationError(f"Invalid {field_name}: expected HH:MM")
    match = _TIME_RE.match(value.strip())
    if not match:
        raise ValidationError(f"Invalid {field_name}: expected HH:MM")
    hour = int(match.group(1))
    minute = int(match.group(2))
    if hour == 24 and minute == 0:
        return "24:00"
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValidationError(f"Invalid {field_name}: out of range")
    return f"{hour:02d}:{minute:02d}"


def _parse_time_minutes(value: Any) -> Optional[int]:
    if not isinstance(value, str):
        return None
    match = _TIME_RE.match(value.strip())
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2))
    if hour == 24 and minute == 0:
        return 24 * 60
    if 0 <= hour <= 23 and 0 <= minute <= 59:
        return hour * 60 + minute
    return None


def _shanghai_today_str() -> str:
    if ZoneInfo is not None:
        try:
            return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d")
        except Exception:
            pass
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")


def compute_duration_minutes(start_time: str, end_time: str, status: str = "done") -> int:
    """Compute elapsed minutes between two HH:MM timestamps safely."""
    if status == "todo" or not start_time or not end_time:
        return 0
    start_min = _parse_time_minutes(start_time)
    end_min = _parse_time_minutes(end_time)
    if start_min is None or end_min is None:
        return 0
    if end_min >= start_min:
        return end_min - start_min
    # Support late-night spans crossing midnight (e.g., 23:30 -> 00:30)
    if start_min >= 18 * 60 and end_min <= 6 * 60:
        return (24 * 60 - start_min) + end_min
    return 0


def make_snippet(content: str, fmt: str = "markdown", max_len: int = 220) -> str:
    """Create a plain-text preview snippet from report content."""
    text = content or ""
    if fmt == "html":
        text = _HTML_BLOCK_RE.sub(" ", text)
        text = _HTML_TAG_RE.sub(" ", text)
        text = html.unescape(text)
    else:
        text = re.sub(r"```[\s\S]*?```", " ", text)
        text = re.sub(r"[#>*`~_\[\]]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def _json_loads_list(raw: Any) -> List[str]:
    if isinstance(raw, list):
        return [str(x) for x in raw]
    if not isinstance(raw, str) or not raw.strip():
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except json.JSONDecodeError:
        pass
    return []


def _json_loads_dict(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    return {}


def _ensure_string_list(value: Any, field_name: str) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValidationError(f"{field_name} must be an array of strings")
    result: List[str] = []
    for item in value:
        s = str(item).strip()
        if s:
            result.append(s)
    return result


def _slugify_project_id(name: str) -> str:
    ascii_part = _SLUG_RE.sub("-", name.lower()).strip("-")
    if ascii_part:
        return ascii_part[:48]
    return f"proj-{uuid.uuid4().hex[:8]}"


class WorklogDB:
    """Thread-safe SQLite database manager for Worklog Studio."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._connections: List[sqlite3.Connection] = []
        self._conn_lock = threading.Lock()
        self._write_lock = threading.RLock()
        self.init_schema()

    def _get_conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            return conn
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=10.0,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA synchronous=NORMAL")
        self._local.conn = conn
        with self._conn_lock:
            self._connections.append(conn)
        return conn

    def close(self) -> None:
        with self._conn_lock:
            for conn in self._connections:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            self._connections.clear()
        if hasattr(self._local, "conn"):
            delattr(self._local, "conn")

    def _run_write(self, fn):
        with self._write_lock:
            conn = self._get_conn()
            conn.execute("BEGIN IMMEDIATE")
            try:
                result = fn(conn)
                if conn.in_transaction:
                    conn.execute("COMMIT")
                return result
            except Exception:
                if conn.in_transaction:
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                raise

    def init_schema(self) -> None:
        ddl_statements = [
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                description TEXT NOT NULL DEFAULT '',
                color TEXT NOT NULL DEFAULT '#3b82f6',
                icon TEXT NOT NULL DEFAULT '📁',
                match_keywords TEXT NOT NULL DEFAULT '[]',
                sort_order INTEGER NOT NULL DEFAULT 50,
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS daily_reports (
                date TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT '',
                overview TEXT NOT NULL DEFAULT '',
                highlights TEXT NOT NULL DEFAULT '[]',
                blockers TEXT NOT NULL DEFAULT '[]',
                ai_summary_md TEXT NOT NULL DEFAULT '',
                is_edited INTEGER NOT NULL DEFAULT 0,
                sync_meta TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                date TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                project_id TEXT NOT NULL REFERENCES projects(id),
                source TEXT NOT NULL DEFAULT 'manual',
                category TEXT NOT NULL DEFAULT 'feature',
                status TEXT NOT NULL DEFAULT 'done',
                title TEXT NOT NULL,
                summary TEXT NOT NULL DEFAULT '',
                outcome TEXT NOT NULL DEFAULT '',
                tags TEXT NOT NULL DEFAULT '[]',
                external_key TEXT UNIQUE,
                auto_closed_date TEXT NOT NULL DEFAULT '',
                auto_closed_reason TEXT NOT NULL DEFAULT '',
                is_user_edited INTEGER NOT NULL DEFAULT 0,
                is_deleted INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                task_id TEXT REFERENCES tasks(id) ON DELETE SET NULL,
                date TEXT NOT NULL,
                project_id TEXT NOT NULL REFERENCES projects(id),
                title TEXT NOT NULL,
                format TEXT NOT NULL DEFAULT 'markdown',
                content TEXT NOT NULL,
                source_path TEXT NOT NULL DEFAULT '',
                external_key TEXT UNIQUE,
                is_user_edited INTEGER NOT NULL DEFAULT 0,
                is_deleted INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS sync_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_at TEXT NOT NULL,
                mode TEXT NOT NULL,
                target_dates TEXT NOT NULL DEFAULT '[]',
                tasks_upserted INTEGER NOT NULL DEFAULT 0,
                reports_upserted INTEGER NOT NULL DEFAULT 0,
                ai_refined INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'ok',
                message TEXT NOT NULL DEFAULT ''
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_tasks_date_active ON tasks(date, is_deleted)",
            "CREATE INDEX IF NOT EXISTS idx_tasks_project_active ON tasks(project_id, is_deleted)",
            "CREATE INDEX IF NOT EXISTS idx_tasks_status_active ON tasks(status, is_deleted)",
            "CREATE INDEX IF NOT EXISTS idx_reports_date_active ON reports(date, is_deleted)",
            "CREATE INDEX IF NOT EXISTS idx_reports_project_active ON reports(project_id, is_deleted)",
            "CREATE INDEX IF NOT EXISTS idx_reports_task_active ON reports(task_id, is_deleted)",
        ]

        def _init(conn: sqlite3.Connection) -> None:
            for stmt in ddl_statements:
                conn.execute(stmt)
            task_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()
            }
            if "auto_closed_date" not in task_cols:
                conn.execute(
                    "ALTER TABLE tasks ADD COLUMN auto_closed_date TEXT NOT NULL DEFAULT ''"
                )
            if "auto_closed_reason" not in task_cols:
                conn.execute(
                    "ALTER TABLE tasks ADD COLUMN auto_closed_reason TEXT NOT NULL DEFAULT ''"
                )
            count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
            if count == 0:
                now = utc_now_iso()
                for proj in DEFAULT_PROJECTS:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO projects
                        (id, name, description, color, icon, match_keywords, sort_order, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            proj["id"],
                            proj["name"],
                            proj["description"],
                            proj["color"],
                            proj["icon"],
                            json.dumps(proj["match_keywords"], ensure_ascii=False),
                            proj["sort_order"],
                            now,
                        ),
                    )
            else:
                # Guarantee fallback 'misc' exists for foreign-key safety.
                misc = next(p for p in DEFAULT_PROJECTS if p["id"] == "misc")
                conn.execute(
                    """
                    INSERT OR IGNORE INTO projects
                    (id, name, description, color, icon, match_keywords, sort_order, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        misc["id"],
                        misc["name"],
                        misc["description"],
                        misc["color"],
                        misc["icon"],
                        json.dumps(misc["match_keywords"], ensure_ascii=False),
                        misc["sort_order"],
                        utc_now_iso(),
                    ),
                )

        self._run_write(_init)

    def check_health(self) -> bool:
        try:
            conn = self._get_conn()
            row = conn.execute("SELECT 1").fetchone()
            return bool(row and row[0] == 1)
        except sqlite3.Error:
            return False

    # ------------------------------------------------------------------
    # Row serializers
    # ------------------------------------------------------------------

    @staticmethod
    def _serialize_project(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"],
            "color": row["color"],
            "icon": row["icon"],
            "match_keywords": _json_loads_list(row["match_keywords"]),
            "sort_order": row["sort_order"],
            "created_at": row["created_at"],
        }

    @staticmethod
    def _serialize_daily_report(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "date": row["date"],
            "title": row["title"],
            "overview": row["overview"],
            "highlights": _json_loads_list(row["highlights"]),
            "blockers": _json_loads_list(row["blockers"]),
            "ai_summary_md": row["ai_summary_md"],
            "is_edited": bool(row["is_edited"]),
            "sync_meta": _json_loads_dict(row["sync_meta"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _default_day_shell(date: str) -> Dict[str, Any]:
        return {
            "date": date,
            "title": f"{date} 工作日志",
            "overview": "",
            "highlights": [],
            "blockers": [],
            "ai_summary_md": "",
            "is_edited": False,
            "sync_meta": {},
            "created_at": None,
            "updated_at": None,
        }

    @staticmethod
    def _serialize_task(row: sqlite3.Row, linked_reports: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        keys = row.keys()
        return {
            "id": row["id"],
            "date": row["date"],
            "start_time": row["start_time"],
            "end_time": row["end_time"],
            "duration_minutes": compute_duration_minutes(
                row["start_time"], row["end_time"], row["status"]
            ),
            "project_id": row["project_id"],
            "source": row["source"],
            "category": row["category"],
            "status": row["status"],
            "title": row["title"],
            "summary": row["summary"],
            "outcome": row["outcome"],
            "tags": _json_loads_list(row["tags"]),
            "external_key": row["external_key"],
            "auto_closed_date": row["auto_closed_date"] if "auto_closed_date" in keys else "",
            "auto_closed_reason": row["auto_closed_reason"] if "auto_closed_reason" in keys else "",
            "is_user_edited": bool(row["is_user_edited"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "reports": linked_reports if linked_reports is not None else [],
        }

    @staticmethod
    def _serialize_report_summary(row: sqlite3.Row, task_title: Optional[str] = None) -> Dict[str, Any]:
        content = row["content"] or ""
        fmt = row["format"] or "markdown"
        data: Dict[str, Any] = {
            "id": row["id"],
            "task_id": row["task_id"],
            "date": row["date"],
            "project_id": row["project_id"],
            "title": row["title"],
            "format": fmt,
            "source_path": row["source_path"],
            "snippet": make_snippet(content, fmt),
            "char_count": len(content),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        if task_title is not None or "task_title" in row.keys():
            data["task_title"] = task_title if task_title is not None else row["task_title"]
        return data

    @staticmethod
    def _serialize_report_full(row: sqlite3.Row, task_title: Optional[str] = None) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "task_id": row["task_id"],
            "task_title": task_title,
            "date": row["date"],
            "project_id": row["project_id"],
            "title": row["title"],
            "format": row["format"],
            "content": row["content"],
            "source_path": row["source_path"],
            "external_key": row["external_key"],
            "is_user_edited": bool(row["is_user_edited"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    # ------------------------------------------------------------------
    # Projects CRUD
    # ------------------------------------------------------------------

    def list_projects(self, include_stats: bool = True) -> List[Dict[str, Any]]:
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT * FROM projects ORDER BY sort_order ASC, created_at ASC"
        ).fetchall()
        projects = [self._serialize_project(r) for r in rows]
        if not include_stats:
            return projects

        stats_map: Dict[str, Dict[str, int]] = {
            p["id"]: {
                "total_tasks": 0,
                "done_tasks": 0,
                "in_progress_tasks": 0,
                "blocked_tasks": 0,
                "todo_tasks": 0,
                "total_reports": 0,
                "total_minutes": 0,
            }
            for p in projects
        }
        task_rows = conn.execute(
            "SELECT project_id, status, start_time, end_time FROM tasks WHERE is_deleted = 0"
        ).fetchall()
        for t in task_rows:
            st = stats_map.get(t["project_id"])
            if not st:
                continue
            st["total_tasks"] += 1
            if t["status"] == "done":
                st["done_tasks"] += 1
            elif t["status"] == "in_progress":
                st["in_progress_tasks"] += 1
            elif t["status"] == "blocked":
                st["blocked_tasks"] += 1
            elif t["status"] == "todo":
                st["todo_tasks"] += 1
            st["total_minutes"] += compute_duration_minutes(
                t["start_time"], t["end_time"], t["status"]
            )

        rep_rows = conn.execute(
            "SELECT project_id, COUNT(*) AS cnt FROM reports WHERE is_deleted = 0 GROUP BY project_id"
        ).fetchall()
        for r in rep_rows:
            if r["project_id"] in stats_map:
                stats_map[r["project_id"]]["total_reports"] = int(r["cnt"])

        for p in projects:
            p["stats"] = stats_map[p["id"]]
        return projects

    def get_project(self, project_id: str) -> Dict[str, Any]:
        conn = self._get_conn()
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            raise NotFoundError(f"Project not found: {project_id}")
        return self._serialize_project(row)

    def create_project(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        name = str(payload.get("name", "")).strip()
        if not name:
            raise ValidationError("Project name is required")
        description = str(payload.get("description", "")).strip()
        color = str(payload.get("color", "#3b82f6")).strip() or "#3b82f6"
        icon = str(payload.get("icon", "📁")).strip() or "📁"
        match_keywords = _ensure_string_list(payload.get("match_keywords", []), "match_keywords")
        try:
            sort_order = int(payload.get("sort_order", 50))
        except (TypeError, ValueError) as exc:
            raise ValidationError("sort_order must be an integer") from exc

        raw_id = str(payload.get("id", "")).strip()
        if raw_id:
            if not re.match(r"^[a-z0-9][a-z0-9_-]{0,63}$", raw_id):
                raise ValidationError("Invalid project id format")
            project_id = raw_id
        else:
            project_id = _slugify_project_id(name)

        def _create(conn: sqlite3.Connection) -> Dict[str, Any]:
            if conn.execute("SELECT 1 FROM projects WHERE name = ?", (name,)).fetchone():
                raise ConflictError(f"Project name already exists: {name}")
            candidate_id = project_id
            if not raw_id:
                suffix = 2
                while conn.execute("SELECT 1 FROM projects WHERE id = ?", (candidate_id,)).fetchone():
                    candidate_id = f"{project_id[:40]}-{suffix}"
                    suffix += 1
            elif conn.execute("SELECT 1 FROM projects WHERE id = ?", (candidate_id,)).fetchone():
                raise ConflictError(f"Project id already exists: {candidate_id}")

            now = utc_now_iso()
            conn.execute(
                """
                INSERT INTO projects
                (id, name, description, color, icon, match_keywords, sort_order, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    candidate_id,
                    name,
                    description,
                    color,
                    icon,
                    json.dumps(match_keywords, ensure_ascii=False),
                    sort_order,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (candidate_id,)).fetchone()
            return self._serialize_project(row)

        return self._run_write(_create)

    def update_project(self, project_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        def _update(conn: sqlite3.Connection) -> Dict[str, Any]:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if not row:
                raise NotFoundError(f"Project not found: {project_id}")

            name = row["name"]
            if "name" in payload:
                name = str(payload["name"]).strip()
                if not name:
                    raise ValidationError("Project name cannot be empty")
                dup = conn.execute(
                    "SELECT id FROM projects WHERE name = ? AND id != ?", (name, project_id)
                ).fetchone()
                if dup:
                    raise ConflictError(f"Project name already exists: {name}")

            description = str(payload.get("description", row["description"])).strip()
            color = str(payload.get("color", row["color"])).strip() or row["color"]
            icon = str(payload.get("icon", row["icon"])).strip() or row["icon"]
            if "match_keywords" in payload:
                keywords = _ensure_string_list(payload["match_keywords"], "match_keywords")
            else:
                keywords = _json_loads_list(row["match_keywords"])
            if "sort_order" in payload:
                try:
                    sort_order = int(payload["sort_order"])
                except (TypeError, ValueError) as exc:
                    raise ValidationError("sort_order must be an integer") from exc
            else:
                sort_order = row["sort_order"]

            conn.execute(
                """
                UPDATE projects
                SET name = ?, description = ?, color = ?, icon = ?, match_keywords = ?, sort_order = ?
                WHERE id = ?
                """,
                (
                    name,
                    description,
                    color,
                    icon,
                    json.dumps(keywords, ensure_ascii=False),
                    sort_order,
                    project_id,
                ),
            )
            updated = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            return self._serialize_project(updated)

        return self._run_write(_update)

    def delete_project(self, project_id: str) -> Dict[str, Any]:
        if project_id == "misc":
            raise ValidationError("Cannot delete default 'misc' project")

        def _delete(conn: sqlite3.Connection) -> Dict[str, Any]:
            row = conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
            if not row:
                raise NotFoundError(f"Project not found: {project_id}")
            now = utc_now_iso()
            conn.execute(
                "UPDATE tasks SET project_id = 'misc', updated_at = ? WHERE project_id = ?",
                (now, project_id),
            )
            conn.execute(
                "UPDATE reports SET project_id = 'misc', updated_at = ? WHERE project_id = ?",
                (now, project_id),
            )
            conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            return {"ok": True, "reassigned_to": "misc"}

        return self._run_write(_delete)

    # ------------------------------------------------------------------
    # Tasks CRUD
    # ------------------------------------------------------------------

    def _linked_reports_by_task(self, conn: sqlite3.Connection, task_ids: List[str]) -> Dict[str, List[Dict[str, Any]]]:
        if not task_ids:
            return {}
        placeholders = ",".join("?" for _ in task_ids)
        rows = conn.execute(
            f"""
            SELECT id, task_id, title, format, source_path, updated_at
            FROM reports
            WHERE is_deleted = 0 AND task_id IN ({placeholders})
            ORDER BY created_at ASC
            """,
            task_ids,
        ).fetchall()
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for r in rows:
            grouped.setdefault(r["task_id"], []).append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "format": r["format"],
                    "source_path": r["source_path"],
                    "updated_at": r["updated_at"],
                }
            )
        return grouped

    def _validate_task_fields(
        self,
        conn: sqlite3.Connection,
        payload: Dict[str, Any],
        *,
        partial: bool = False,
        existing: Optional[sqlite3.Row] = None,
        fallback_misc_project: bool = False,
    ) -> Dict[str, Any]:
        status = str(
            payload.get("status", existing["status"] if existing else "done")
        ).strip() or "done"
        if status not in VALID_STATUSES:
            if fallback_misc_project:
                status = "done"
            else:
                raise ValidationError(f"Invalid status: {status}")

        def _validate_optional_or_required_time(raw_val: Any, field_name: str) -> str:
            if status == "todo":
                if raw_val is None or str(raw_val).strip() == "":
                    return ""
            return normalize_time(raw_val, field_name)

        if not partial:
            date = validate_date(payload.get("date"), "date")
            start_time = _validate_optional_or_required_time(payload.get("start_time"), "start_time")
            end_time = _validate_optional_or_required_time(payload.get("end_time"), "end_time")
            title = str(payload.get("title", "")).strip()
            if not title:
                raise ValidationError("Task title is required")
            project_id = str(payload.get("project_id", "")).strip()
            if not project_id:
                if fallback_misc_project:
                    project_id = "misc"
                else:
                    raise ValidationError("project_id is required")
        else:
            assert existing is not None
            date = validate_date(payload["date"], "date") if "date" in payload else existing["date"]
            start_time = (
                _validate_optional_or_required_time(payload["start_time"], "start_time")
                if "start_time" in payload
                else existing["start_time"]
            )
            end_time = (
                _validate_optional_or_required_time(payload["end_time"], "end_time")
                if "end_time" in payload
                else existing["end_time"]
            )
            title = (
                str(payload["title"]).strip() if "title" in payload else existing["title"]
            )
            if not title:
                raise ValidationError("Task title cannot be empty")
            project_id = (
                str(payload["project_id"]).strip()
                if "project_id" in payload
                else existing["project_id"]
            )

        proj_exists = conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not proj_exists:
            if fallback_misc_project:
                project_id = "misc"
            else:
                raise ValidationError(f"Unknown project_id: {project_id}")

        source = str(
            payload.get("source", existing["source"] if existing else "manual")
        ).strip() or "manual"
        if source not in VALID_SOURCES:
            if fallback_misc_project:
                source = "manual"
            else:
                raise ValidationError(f"Invalid source: {source}")

        category = str(
            payload.get("category", existing["category"] if existing else "feature")
        ).strip() or "feature"
        if category not in VALID_CATEGORIES:
            if fallback_misc_project:
                category = "misc"
            else:
                raise ValidationError(f"Invalid category: {category}")

        summary = str(
            payload.get("summary", existing["summary"] if existing else "")
        ).strip()
        outcome = str(
            payload.get("outcome", existing["outcome"] if existing else "")
        ).strip()
        if "tags" in payload:
            tags = _ensure_string_list(payload["tags"], "tags")
        elif existing is not None:
            tags = _json_loads_list(existing["tags"])
        else:
            tags = []

        return {
            "date": date,
            "start_time": start_time,
            "end_time": end_time,
            "project_id": project_id,
            "source": source,
            "category": category,
            "status": status,
            "title": title,
            "summary": summary,
            "outcome": outcome,
            "tags": tags,
        }

    def list_tasks(
        self,
        *,
        date: str = "",
        date_from: str = "",
        date_to: str = "",
        project_id: str = "",
        source: str = "",
        status: str = "",
        q: str = "",
        limit: int = 200,
    ) -> List[Dict[str, Any]]:
        conn = self._get_conn()
        clauses = ["is_deleted = 0"]
        params: List[Any] = []
        if date:
            clauses.append("date = ?")
            params.append(validate_date(date, "date"))
        if date_from:
            clauses.append("date >= ?")
            params.append(validate_date(date_from, "from"))
        if date_to:
            clauses.append("date <= ?")
            params.append(validate_date(date_to, "to"))
        if project_id:
            clauses.append("project_id = ?")
            params.append(project_id.strip())
        if source:
            clauses.append("source = ?")
            params.append(source.strip())
        if status:
            clauses.append("status = ?")
            params.append(status.strip())
        if q.strip():
            like = f"%{q.strip()}%"
            clauses.append("(title LIKE ? OR summary LIKE ? OR outcome LIKE ? OR tags LIKE ?)")
            params.extend([like, like, like, like])

        capped_limit = max(1, min(int(limit), 1000))
        sql = (
            "SELECT * FROM tasks WHERE "
            + " AND ".join(clauses)
            + " ORDER BY date DESC, start_time ASC, created_at ASC LIMIT ?"
        )
        params.append(capped_limit)
        rows = conn.execute(sql, params).fetchall()
        linked = self._linked_reports_by_task(conn, [r["id"] for r in rows])
        return [self._serialize_task(r, linked.get(r["id"], [])) for r in rows]

    def get_task(self, task_id: str) -> Dict[str, Any]:
        conn = self._get_conn()
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND is_deleted = 0", (task_id,)
        ).fetchone()
        if not row:
            raise NotFoundError(f"Task not found: {task_id}")
        linked = self._linked_reports_by_task(conn, [task_id])
        return self._serialize_task(row, linked.get(task_id, []))

    def create_task(self, payload: Dict[str, Any], *, fallback_misc_project: bool = False) -> Dict[str, Any]:
        def _create(conn: sqlite3.Connection) -> Dict[str, Any]:
            fields = self._validate_task_fields(
                conn, payload, partial=False, fallback_misc_project=fallback_misc_project
            )
            ext_key = payload.get("external_key")
            if ext_key is not None:
                ext_key = str(ext_key).strip() or None
            if ext_key and conn.execute("SELECT 1 FROM tasks WHERE external_key = ?", (ext_key,)).fetchone():
                raise ConflictError(f"Task external_key already exists: {ext_key}")

            task_id = f"task_{uuid.uuid4().hex[:16]}"
            now = utc_now_iso()
            conn.execute(
                """
                INSERT INTO tasks (
                    id, date, start_time, end_time, project_id, source, category, status,
                    title, summary, outcome, tags, external_key, is_user_edited, is_deleted,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                """,
                (
                    task_id,
                    fields["date"],
                    fields["start_time"],
                    fields["end_time"],
                    fields["project_id"],
                    fields["source"],
                    fields["category"],
                    fields["status"],
                    fields["title"],
                    fields["summary"],
                    fields["outcome"],
                    json.dumps(fields["tags"], ensure_ascii=False),
                    ext_key,
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return self._serialize_task(row, [])

        return self._run_write(_create)

    def update_task(self, task_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        def _update(conn: sqlite3.Connection) -> Dict[str, Any]:
            existing = conn.execute(
                "SELECT * FROM tasks WHERE id = ? AND is_deleted = 0", (task_id,)
            ).fetchone()
            if not existing:
                raise NotFoundError(f"Task not found: {task_id}")
            fields = self._validate_task_fields(conn, payload, partial=True, existing=existing)
            keys = existing.keys()
            auto_closed_date = existing["auto_closed_date"] if "auto_closed_date" in keys else ""
            auto_closed_reason = existing["auto_closed_reason"] if "auto_closed_reason" in keys else ""
            if fields["status"] != "done":
                auto_closed_date = ""
                auto_closed_reason = ""
                fields["tags"] = [t for t in fields["tags"] if t != "联动闭环"]
            now = utc_now_iso()
            conn.execute(
                """
                UPDATE tasks
                SET date = ?, start_time = ?, end_time = ?, project_id = ?, source = ?,
                    category = ?, status = ?, title = ?, summary = ?, outcome = ?, tags = ?,
                    auto_closed_date = ?, auto_closed_reason = ?,
                    is_user_edited = 1, updated_at = ?
                WHERE id = ?
                """,
                (
                    fields["date"],
                    fields["start_time"],
                    fields["end_time"],
                    fields["project_id"],
                    fields["source"],
                    fields["category"],
                    fields["status"],
                    fields["title"],
                    fields["summary"],
                    fields["outcome"],
                    json.dumps(fields["tags"], ensure_ascii=False),
                    auto_closed_date,
                    auto_closed_reason,
                    now,
                    task_id,
                ),
            )
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            linked = self._linked_reports_by_task(conn, [task_id])
            return self._serialize_task(row, linked.get(task_id, []))

        return self._run_write(_update)

    def delete_task(self, task_id: str, delete_reports: bool = False) -> Dict[str, Any]:
        def _delete(conn: sqlite3.Connection) -> Dict[str, Any]:
            row = conn.execute(
                "SELECT * FROM tasks WHERE id = ? AND is_deleted = 0", (task_id,)
            ).fetchone()
            if not row:
                raise NotFoundError(f"Task not found: {task_id}")

            now = utc_now_iso()
            if delete_reports:
                linked_reps = conn.execute(
                    "SELECT id, external_key FROM reports WHERE task_id = ? AND is_deleted = 0",
                    (task_id,),
                ).fetchall()
                for rep in linked_reps:
                    if rep["external_key"]:
                        conn.execute(
                            "UPDATE reports SET is_deleted = 1, updated_at = ? WHERE id = ?",
                            (now, rep["id"]),
                        )
                    else:
                        conn.execute("DELETE FROM reports WHERE id = ?", (rep["id"],))
            else:
                conn.execute(
                    "UPDATE reports SET task_id = NULL, updated_at = ? WHERE task_id = ?",
                    (now, task_id),
                )

            if row["external_key"]:
                conn.execute(
                    "UPDATE tasks SET is_deleted = 1, updated_at = ? WHERE id = ?",
                    (now, task_id),
                )
            else:
                conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            return {"ok": True}

        return self._run_write(_delete)

    def list_open_tasks(
        self,
        *,
        project_id: str = "",
        status: str = "",
        source: str = "",
        q: str = "",
        today_str: str = "",
    ) -> Dict[str, Any]:
        """Return open (blocked/in_progress/todo) tasks grouped by status, plus workspace summary."""
        effective_today = (
            validate_date(today_str, "today") if today_str.strip() else _shanghai_today_str()
        )
        today_date = datetime.strptime(effective_today, "%Y-%m-%d").date()

        conn = self._get_conn()
        proj_rows = conn.execute("SELECT id, name, color, icon FROM projects").fetchall()
        proj_meta = {
            r["id"]: {
                "project_name": r["name"],
                "project_color": r["color"],
                "project_icon": r["icon"],
            }
            for r in proj_rows
        }

        open_rows = conn.execute(
            """
            SELECT * FROM tasks
            WHERE is_deleted = 0 AND status IN ('blocked', 'in_progress', 'todo')
            """
        ).fetchall()
        linked_open = self._linked_reports_by_task(conn, [r["id"] for r in open_rows])

        all_open: List[Dict[str, Any]] = []
        for r in open_rows:
            item = self._serialize_task(r, linked_open.get(r["id"], []))
            meta = proj_meta.get(
                item["project_id"],
                {
                    "project_name": item["project_id"],
                    "project_color": "#64748b",
                    "project_icon": "📁",
                },
            )
            item.update(meta)
            try:
                task_date = datetime.strptime(item["date"], "%Y-%m-%d").date()
                item["age_days"] = max(0, (today_date - task_date).days)
            except ValueError:
                item["age_days"] = 0
            all_open.append(item)

        blocked_count = sum(1 for t in all_open if t["status"] == "blocked")
        in_progress_count = sum(1 for t in all_open if t["status"] == "in_progress")
        todo_count = sum(1 for t in all_open if t["status"] == "todo")
        by_project: Dict[str, int] = {}
        for t in all_open:
            pid = t["project_id"]
            by_project[pid] = by_project.get(pid, 0) + 1

        pid_f = project_id.strip()
        st_f = status.strip()
        src_f = source.strip()
        q_f = q.strip().lower()

        filtered: List[Dict[str, Any]] = []
        for t in all_open:
            if pid_f and t["project_id"] != pid_f:
                continue
            if st_f and t["status"] != st_f:
                continue
            if src_f and t["source"] != src_f:
                continue
            if q_f:
                haystack = " ".join(
                    [
                        t["title"],
                        t["summary"],
                        t["outcome"],
                        " ".join(t["tags"]),
                        t["project_name"],
                    ]
                ).lower()
                if q_f not in haystack:
                    continue
            filtered.append(t)

        def _sort_key(t: Dict[str, Any]) -> Tuple[str, str, str]:
            return (t["date"], t["start_time"], t["updated_at"])

        groups: Dict[str, List[Dict[str, Any]]] = {
            "blocked": sorted(
                [t for t in filtered if t["status"] == "blocked"], key=_sort_key, reverse=True
            ),
            "in_progress": sorted(
                [t for t in filtered if t["status"] == "in_progress"], key=_sort_key, reverse=True
            ),
            "todo": sorted(
                [t for t in filtered if t["status"] == "todo"], key=_sort_key, reverse=True
            ),
        }
        flat_tasks = groups["blocked"] + groups["in_progress"] + groups["todo"]

        closed_rows = conn.execute(
            """
            SELECT * FROM tasks
            WHERE is_deleted = 0 AND status = 'done' AND auto_closed_date != ''
            ORDER BY auto_closed_date DESC, updated_at DESC
            LIMIT 15
            """
        ).fetchall()
        linked_closed = self._linked_reports_by_task(conn, [r["id"] for r in closed_rows])
        recently_auto_closed: List[Dict[str, Any]] = []
        for r in closed_rows:
            item = self._serialize_task(r, linked_closed.get(r["id"], []))
            meta = proj_meta.get(
                item["project_id"],
                {
                    "project_name": item["project_id"],
                    "project_color": "#64748b",
                    "project_icon": "📁",
                },
            )
            item.update(meta)
            recently_auto_closed.append(item)

        latest_row = conn.execute(
            "SELECT MAX(date) AS latest_day FROM tasks WHERE is_deleted = 0"
        ).fetchone()
        latest_day: Optional[str] = (
            latest_row["latest_day"] if latest_row and latest_row["latest_day"] else None
        )
        today_has = conn.execute(
            "SELECT 1 FROM tasks WHERE is_deleted = 0 AND date = ? LIMIT 1",
            (effective_today,),
        ).fetchone()
        stats_date = effective_today if today_has else (latest_day or effective_today)
        day_rows = conn.execute(
            "SELECT status, start_time, end_time FROM tasks WHERE is_deleted = 0 AND date = ?",
            (stats_date,),
        ).fetchall()
        day_done = sum(1 for r in day_rows if r["status"] == "done")
        day_blocked = sum(1 for r in day_rows if r["status"] == "blocked")
        day_wip = sum(1 for r in day_rows if r["status"] == "in_progress")
        day_todo = sum(1 for r in day_rows if r["status"] == "todo")
        day_minutes = sum(
            compute_duration_minutes(r["start_time"], r["end_time"], r["status"])
            for r in day_rows
        )
        today_stats = {
            "date": stats_date,
            "total": len(day_rows),
            "done": day_done,
            "open": day_blocked + day_wip + day_todo,
            "blocked": day_blocked,
            "in_progress": day_wip,
            "todo": day_todo,
            "total_minutes": day_minutes,
        }

        summary = {
            "total_open": len(all_open),
            "blocked_count": blocked_count,
            "in_progress_count": in_progress_count,
            "todo_count": todo_count,
            "by_project": by_project,
            "recently_auto_closed": recently_auto_closed,
            "latest_day": latest_day,
            "today_stats": today_stats,
        }
        return {
            "groups": groups,
            "tasks": flat_tasks,
            "summary": summary,
            "recently_auto_closed": recently_auto_closed,
            "latest_day": latest_day,
            "today_stats": today_stats,
        }

    def auto_close_task(self, task_id: str, closed_date: str, reason: str) -> Dict[str, Any]:
        """Auto-close an open task due to cross-day reconciliation without marking is_user_edited."""
        closed_date = validate_date(closed_date, "closed_date")
        reason_clean = str(reason or "").strip()

        def _close(conn: sqlite3.Connection) -> Dict[str, Any]:
            existing = conn.execute(
                "SELECT * FROM tasks WHERE id = ? AND is_deleted = 0", (task_id,)
            ).fetchone()
            if not existing:
                raise NotFoundError(f"Task not found: {task_id}")

            cur_outcome = (existing["outcome"] or "").strip()
            note = f"[于 {closed_date} 联动闭环] {reason_clean}".strip()
            if f"[于 {closed_date} 联动闭环]" in cur_outcome:
                new_outcome = existing["outcome"] or ""
            elif cur_outcome:
                new_outcome = f"{cur_outcome}\n{note}"
            else:
                new_outcome = note

            tags = _json_loads_list(existing["tags"])
            if "联动闭环" not in tags:
                tags.append("联动闭环")

            now = utc_now_iso()
            conn.execute(
                """
                UPDATE tasks
                SET status = 'done',
                    auto_closed_date = ?,
                    auto_closed_reason = ?,
                    outcome = ?,
                    tags = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    closed_date,
                    reason_clean,
                    new_outcome,
                    json.dumps(tags, ensure_ascii=False),
                    now,
                    task_id,
                ),
            )
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            linked = self._linked_reports_by_task(conn, [task_id])
            return self._serialize_task(row, linked.get(task_id, []))

        return self._run_write(_close)

    def find_open_tasks_before(
        self, target_date: str, project_ids: List[str]
    ) -> List[Dict[str, Any]]:
        """Return open tasks dated before target_date in given projects, skipping recently reopened ones."""
        target_date = validate_date(target_date, "target_date")
        pids = [str(p).strip() for p in project_ids if str(p).strip()]
        if not pids:
            return []

        conn = self._get_conn()
        placeholders = ",".join("?" for _ in pids)
        sql = (
            f"""
            SELECT * FROM tasks
            WHERE is_deleted = 0
              AND status IN ('blocked', 'in_progress', 'todo')
              AND date < ?
              AND project_id IN ({placeholders})
              AND NOT (is_user_edited = 1 AND updated_at >= ?)
            ORDER BY date DESC, start_time ASC
            """
        )
        rows = conn.execute(sql, [target_date, *pids, target_date]).fetchall()
        linked = self._linked_reports_by_task(conn, [r["id"] for r in rows])
        return [self._serialize_task(r, linked.get(r["id"], [])) for r in rows]

    # ------------------------------------------------------------------
    # Reports CRUD
    # ------------------------------------------------------------------

    def _validate_report_fields(
        self,
        conn: sqlite3.Connection,
        payload: Dict[str, Any],
        *,
        partial: bool = False,
        existing: Optional[sqlite3.Row] = None,
        fallback_misc_project: bool = False,
    ) -> Dict[str, Any]:
        if not partial:
            date = validate_date(payload.get("date"), "date")
            title = str(payload.get("title", "")).strip()
            if not title:
                raise ValidationError("Report title is required")
            if "content" not in payload or payload["content"] is None:
                raise ValidationError("Report content is required")
            content = str(payload["content"])
            project_id = str(payload.get("project_id", "")).strip()
            if not project_id:
                if fallback_misc_project:
                    project_id = "misc"
                else:
                    raise ValidationError("project_id is required")
        else:
            assert existing is not None
            date = validate_date(payload["date"], "date") if "date" in payload else existing["date"]
            title = str(payload["title"]).strip() if "title" in payload else existing["title"]
            if not title:
                raise ValidationError("Report title cannot be empty")
            content = str(payload["content"]) if "content" in payload else existing["content"]
            project_id = (
                str(payload["project_id"]).strip()
                if "project_id" in payload
                else existing["project_id"]
            )

        if not conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():
            if fallback_misc_project:
                project_id = "misc"
            else:
                raise ValidationError(f"Unknown project_id: {project_id}")

        fmt = str(payload.get("format", existing["format"] if existing else "markdown")).strip() or "markdown"
        if fmt not in VALID_REPORT_FORMATS:
            raise ValidationError(f"Invalid report format: {fmt}")

        source_path = str(
            payload.get("source_path", existing["source_path"] if existing else "")
        ).strip()

        task_id: Optional[str]
        if "task_id" in payload:
            raw_tid = payload["task_id"]
            task_id = str(raw_tid).strip() if raw_tid else None
            if task_id:
                t_row = conn.execute(
                    "SELECT id FROM tasks WHERE id = ? AND is_deleted = 0", (task_id,)
                ).fetchone()
                if not t_row:
                    if fallback_misc_project:
                        task_id = None
                    else:
                        raise ValidationError(f"Unknown task_id: {task_id}")
        else:
            task_id = existing["task_id"] if existing else None

        return {
            "task_id": task_id,
            "date": date,
            "project_id": project_id,
            "title": title,
            "format": fmt,
            "content": content,
            "source_path": source_path,
        }

    def list_reports(
        self,
        *,
        project_id: str = "",
        date: str = "",
        date_from: str = "",
        date_to: str = "",
        task_id: str = "",
        q: str = "",
    ) -> List[Dict[str, Any]]:
        conn = self._get_conn()
        clauses = ["r.is_deleted = 0"]
        params: List[Any] = []
        if project_id:
            clauses.append("r.project_id = ?")
            params.append(project_id.strip())
        if date:
            clauses.append("r.date = ?")
            params.append(validate_date(date, "date"))
        if date_from:
            clauses.append("r.date >= ?")
            params.append(validate_date(date_from, "from"))
        if date_to:
            clauses.append("r.date <= ?")
            params.append(validate_date(date_to, "to"))
        if task_id:
            clauses.append("r.task_id = ?")
            params.append(task_id.strip())
        if q.strip():
            like = f"%{q.strip()}%"
            clauses.append("(r.title LIKE ? OR r.content LIKE ? OR r.source_path LIKE ?)")
            params.extend([like, like, like])

        sql = (
            """
            SELECT r.*, t.title AS task_title
            FROM reports r
            LEFT JOIN tasks t ON r.task_id = t.id AND t.is_deleted = 0
            WHERE
            """
            + " AND ".join(clauses)
            + " ORDER BY r.date DESC, r.created_at DESC"
        )
        rows = conn.execute(sql, params).fetchall()
        return [self._serialize_report_summary(r) for r in rows]

    def get_report(self, report_id: str) -> Dict[str, Any]:
        conn = self._get_conn()
        row = conn.execute(
            """
            SELECT r.*, t.title AS task_title
            FROM reports r
            LEFT JOIN tasks t ON r.task_id = t.id AND t.is_deleted = 0
            WHERE r.id = ? AND r.is_deleted = 0
            """,
            (report_id,),
        ).fetchone()
        if not row:
            raise NotFoundError(f"Report not found: {report_id}")
        return self._serialize_report_full(row, task_title=row["task_title"])

    def create_report(self, payload: Dict[str, Any], *, fallback_misc_project: bool = False) -> Dict[str, Any]:
        def _create(conn: sqlite3.Connection) -> Dict[str, Any]:
            fields = self._validate_report_fields(
                conn, payload, partial=False, fallback_misc_project=fallback_misc_project
            )
            ext_key = payload.get("external_key")
            if ext_key is not None:
                ext_key = str(ext_key).strip() or None
            if ext_key and conn.execute("SELECT 1 FROM reports WHERE external_key = ?", (ext_key,)).fetchone():
                raise ConflictError(f"Report external_key already exists: {ext_key}")

            report_id = f"rep_{uuid.uuid4().hex[:16]}"
            now = utc_now_iso()
            conn.execute(
                """
                INSERT INTO reports (
                    id, task_id, date, project_id, title, format, content,
                    source_path, external_key, is_user_edited, is_deleted,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                """,
                (
                    report_id,
                    fields["task_id"],
                    fields["date"],
                    fields["project_id"],
                    fields["title"],
                    fields["format"],
                    fields["content"],
                    fields["source_path"],
                    ext_key,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                """
                SELECT r.*, t.title AS task_title
                FROM reports r
                LEFT JOIN tasks t ON r.task_id = t.id AND t.is_deleted = 0
                WHERE r.id = ?
                """,
                (report_id,),
            ).fetchone()
            return self._serialize_report_full(row, task_title=row["task_title"])

        return self._run_write(_create)

    def update_report(self, report_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        def _update(conn: sqlite3.Connection) -> Dict[str, Any]:
            existing = conn.execute(
                "SELECT * FROM reports WHERE id = ? AND is_deleted = 0", (report_id,)
            ).fetchone()
            if not existing:
                raise NotFoundError(f"Report not found: {report_id}")
            fields = self._validate_report_fields(conn, payload, partial=True, existing=existing)
            now = utc_now_iso()
            conn.execute(
                """
                UPDATE reports
                SET task_id = ?, date = ?, project_id = ?, title = ?, format = ?,
                    content = ?, source_path = ?, is_user_edited = 1, updated_at = ?
                WHERE id = ?
                """,
                (
                    fields["task_id"],
                    fields["date"],
                    fields["project_id"],
                    fields["title"],
                    fields["format"],
                    fields["content"],
                    fields["source_path"],
                    now,
                    report_id,
                ),
            )
            row = conn.execute(
                """
                SELECT r.*, t.title AS task_title
                FROM reports r
                LEFT JOIN tasks t ON r.task_id = t.id AND t.is_deleted = 0
                WHERE r.id = ?
                """,
                (report_id,),
            ).fetchone()
            return self._serialize_report_full(row, task_title=row["task_title"])

        return self._run_write(_update)

    def delete_report(self, report_id: str) -> Dict[str, Any]:
        def _delete(conn: sqlite3.Connection) -> Dict[str, Any]:
            row = conn.execute(
                "SELECT id, external_key FROM reports WHERE id = ? AND is_deleted = 0",
                (report_id,),
            ).fetchone()
            if not row:
                raise NotFoundError(f"Report not found: {report_id}")
            now = utc_now_iso()
            if row["external_key"]:
                conn.execute(
                    "UPDATE reports SET is_deleted = 1, updated_at = ? WHERE id = ?",
                    (now, report_id),
                )
            else:
                conn.execute("DELETE FROM reports WHERE id = ?", (report_id,))
            return {"ok": True}

        return self._run_write(_delete)

    # ------------------------------------------------------------------
    # Daily reports & calendar
    # ------------------------------------------------------------------

    def get_calendar(self, month: str) -> Dict[str, Any]:
        month = validate_month(month)
        prefix = f"{month}-%"
        conn = self._get_conn()
        proj_order = {
            r["id"]: r["sort_order"]
            for r in conn.execute("SELECT id, sort_order FROM projects").fetchall()
        }

        tasks = conn.execute(
            "SELECT date, project_id, source, status, start_time, end_time FROM tasks WHERE is_deleted = 0 AND date LIKE ?",
            (prefix,),
        ).fetchall()
        reports = conn.execute(
            "SELECT date, project_id FROM reports WHERE is_deleted = 0 AND date LIKE ?",
            (prefix,),
        ).fetchall()
        daily_rows = conn.execute(
            "SELECT date, overview FROM daily_reports WHERE date LIKE ?", (prefix,)
        ).fetchall()

        overview_map = {r["date"]: bool((r["overview"] or "").strip()) for r in daily_rows}
        day_buckets: Dict[str, Dict[str, Any]] = {}

        def _ensure_day(d: str) -> Dict[str, Any]:
            if d not in day_buckets:
                day_buckets[d] = {
                    "date": d,
                    "task_count": 0,
                    "done_count": 0,
                    "in_progress_count": 0,
                    "blocked_count": 0,
                    "todo_count": 0,
                    "report_count": 0,
                    "total_minutes": 0,
                    "projects_set": set(),
                    "has_overview": overview_map.get(d, False),
                }
            return day_buckets[d]

        by_project: Dict[str, Dict[str, int]] = {}
        by_source: Dict[str, int] = {}
        total_tasks = 0
        done_tasks = 0
        in_progress_tasks = 0
        blocked_tasks = 0
        todo_tasks = 0
        total_minutes = 0

        for t in tasks:
            d = t["date"]
            b = _ensure_day(d)
            st = t["status"]
            mins = compute_duration_minutes(t["start_time"], t["end_time"], st)
            b["task_count"] += 1
            b["total_minutes"] += mins
            b["projects_set"].add(t["project_id"])
            total_tasks += 1
            total_minutes += mins

            if st == "done":
                b["done_count"] += 1
                done_tasks += 1
            elif st == "in_progress":
                b["in_progress_count"] += 1
                in_progress_tasks += 1
            elif st == "blocked":
                b["blocked_count"] += 1
                blocked_tasks += 1
            elif st == "todo":
                b["todo_count"] += 1
                todo_tasks += 1

            p_stat = by_project.setdefault(
                t["project_id"], {"tasks": 0, "done": 0, "minutes": 0, "reports": 0}
            )
            p_stat["tasks"] += 1
            if st == "done":
                p_stat["done"] += 1
            p_stat["minutes"] += mins
            by_source[t["source"]] = by_source.get(t["source"], 0) + 1

        total_reports = 0
        for r in reports:
            b = _ensure_day(r["date"])
            b["report_count"] += 1
            b["projects_set"].add(r["project_id"])
            total_reports += 1
            p_stat = by_project.setdefault(
                r["project_id"], {"tasks": 0, "done": 0, "minutes": 0, "reports": 0}
            )
            p_stat["reports"] += 1

        for d, has_ov in overview_map.items():
            if has_ov:
                _ensure_day(d)

        days_out: List[Dict[str, Any]] = []
        active_days = 0
        for d in sorted(day_buckets.keys()):
            b = day_buckets[d]
            if b["task_count"] > 0 or b["report_count"] > 0:
                active_days += 1
            ordered_projects = sorted(
                b["projects_set"], key=lambda pid: (proj_order.get(pid, 999), pid)
            )
            days_out.append(
                {
                    "date": d,
                    "task_count": b["task_count"],
                    "done_count": b["done_count"],
                    "in_progress_count": b["in_progress_count"],
                    "blocked_count": b["blocked_count"],
                    "todo_count": b["todo_count"],
                    "report_count": b["report_count"],
                    "total_minutes": b["total_minutes"],
                    "projects": ordered_projects,
                    "has_overview": b["has_overview"],
                }
            )

        return {
            "month": month,
            "days": days_out,
            "stats": {
                "total_tasks": total_tasks,
                "done_tasks": done_tasks,
                "in_progress_tasks": in_progress_tasks,
                "blocked_tasks": blocked_tasks,
                "todo_tasks": todo_tasks,
                "total_reports": total_reports,
                "active_days": active_days,
                "total_minutes": total_minutes,
                "by_project": by_project,
                "by_source": by_source,
            },
        }

    def list_days(
        self,
        *,
        date_from: str = "",
        date_to: str = "",
        project_id: str = "",
        source: str = "",
        status: str = "",
        q: str = "",
    ) -> List[Dict[str, Any]]:
        conn = self._get_conn()
        proj_order = {
            r["id"]: r["sort_order"]
            for r in conn.execute("SELECT id, sort_order FROM projects").fetchall()
        }

        t_clauses = ["is_deleted = 0"]
        t_params: List[Any] = []
        if date_from:
            date_from = validate_date(date_from, "from")
            t_clauses.append("date >= ?")
            t_params.append(date_from)
        if date_to:
            date_to = validate_date(date_to, "to")
            t_clauses.append("date <= ?")
            t_params.append(date_to)
        if project_id:
            t_clauses.append("project_id = ?")
            t_params.append(project_id.strip())
        if source:
            t_clauses.append("source = ?")
            t_params.append(source.strip())
        if status:
            t_clauses.append("status = ?")
            t_params.append(status.strip())
        if q.strip():
            like = f"%{q.strip()}%"
            t_clauses.append("(title LIKE ? OR summary LIKE ? OR outcome LIKE ? OR tags LIKE ?)")
            t_params.extend([like, like, like, like])

        tasks = conn.execute(
            "SELECT * FROM tasks WHERE " + " AND ".join(t_clauses), t_params
        ).fetchall()

        reports: List[sqlite3.Row] = []
        if not source and not status:
            r_clauses = ["is_deleted = 0"]
            r_params: List[Any] = []
            if date_from:
                r_clauses.append("date >= ?")
                r_params.append(date_from)
            if date_to:
                r_clauses.append("date <= ?")
                r_params.append(date_to)
            if project_id:
                r_clauses.append("project_id = ?")
                r_params.append(project_id.strip())
            if q.strip():
                like = f"%{q.strip()}%"
                r_clauses.append("(title LIKE ? OR content LIKE ? OR source_path LIKE ?)")
                r_params.extend([like, like, like])
            reports = conn.execute(
                "SELECT date, project_id FROM reports WHERE " + " AND ".join(r_clauses),
                r_params,
            ).fetchall()

        d_clauses = ["1=1"]
        d_params: List[Any] = []
        if date_from:
            d_clauses.append("date >= ?")
            d_params.append(date_from)
        if date_to:
            d_clauses.append("date <= ?")
            d_params.append(date_to)
        daily_rows = conn.execute(
            "SELECT * FROM daily_reports WHERE " + " AND ".join(d_clauses), d_params
        ).fetchall()
        daily_map = {r["date"]: self._serialize_daily_report(r) for r in daily_rows}

        buckets: Dict[str, Dict[str, Any]] = {}

        def _ensure(d: str) -> Dict[str, Any]:
            if d not in buckets:
                dr = daily_map.get(d) or self._default_day_shell(d)
                buckets[d] = {
                    "date": d,
                    "title": dr["title"],
                    "overview": dr["overview"],
                    "highlights": dr["highlights"],
                    "blockers": dr["blockers"],
                    "task_count": 0,
                    "done_count": 0,
                    "in_progress_count": 0,
                    "blocked_count": 0,
                    "todo_count": 0,
                    "report_count": 0,
                    "total_minutes": 0,
                    "projects_set": set(),
                }
            return buckets[d]

        for t in tasks:
            b = _ensure(t["date"])
            b["task_count"] += 1
            if t["status"] == "done":
                b["done_count"] += 1
            elif t["status"] == "in_progress":
                b["in_progress_count"] += 1
            elif t["status"] == "blocked":
                b["blocked_count"] += 1
            elif t["status"] == "todo":
                b["todo_count"] += 1
            b["total_minutes"] += compute_duration_minutes(
                t["start_time"], t["end_time"], t["status"]
            )
            b["projects_set"].add(t["project_id"])

        for r in reports:
            b = _ensure(r["date"])
            b["report_count"] += 1
            b["projects_set"].add(r["project_id"])

        if not project_id and not source and not status:
            q_low = q.strip().lower()
            for d, dr in daily_map.items():
                if not q_low:
                    _ensure(d)
                else:
                    haystack = " ".join(
                        [
                            dr["title"],
                            dr["overview"],
                            " ".join(dr["highlights"]),
                            " ".join(dr["blockers"]),
                            dr["ai_summary_md"],
                        ]
                    ).lower()
                    if q_low in haystack:
                        _ensure(d)

        out: List[Dict[str, Any]] = []
        for d in sorted(buckets.keys(), reverse=True):
            b = buckets[d]
            ordered_projects = sorted(
                b["projects_set"], key=lambda pid: (proj_order.get(pid, 999), pid)
            )
            out.append(
                {
                    "date": b["date"],
                    "title": b["title"],
                    "overview": b["overview"],
                    "highlights": b["highlights"],
                    "blockers": b["blockers"],
                    "task_count": b["task_count"],
                    "done_count": b["done_count"],
                    "in_progress_count": b["in_progress_count"],
                    "blocked_count": b["blocked_count"],
                    "todo_count": b["todo_count"],
                    "report_count": b["report_count"],
                    "total_minutes": b["total_minutes"],
                    "projects": ordered_projects,
                }
            )
        return out

    def get_day_detail(self, date: str) -> Dict[str, Any]:
        date = validate_date(date, "date")
        conn = self._get_conn()
        dr_row = conn.execute("SELECT * FROM daily_reports WHERE date = ?", (date,)).fetchone()
        day_obj = (
            self._serialize_daily_report(dr_row) if dr_row else self._default_day_shell(date)
        )

        task_rows = conn.execute(
            "SELECT * FROM tasks WHERE date = ? AND is_deleted = 0 ORDER BY start_time ASC, created_at ASC",
            (date,),
        ).fetchall()
        linked = self._linked_reports_by_task(conn, [r["id"] for r in task_rows])
        tasks = [self._serialize_task(r, linked.get(r["id"], [])) for r in task_rows]

        report_rows = conn.execute(
            "SELECT * FROM reports WHERE date = ? AND is_deleted = 0 ORDER BY created_at ASC",
            (date,),
        ).fetchall()
        reports = [self._serialize_report_summary(r) for r in report_rows]

        done_tasks = sum(1 for t in tasks if t["status"] == "done")
        in_progress_tasks = sum(1 for t in tasks if t["status"] == "in_progress")
        blocked_tasks = sum(1 for t in tasks if t["status"] == "blocked")
        todo_tasks = sum(1 for t in tasks if t["status"] == "todo")
        total_minutes = sum(t["duration_minutes"] for t in tasks)

        return {
            "date": date,
            "day": day_obj,
            "tasks": tasks,
            "reports": reports,
            "stats": {
                "total_tasks": len(tasks),
                "done_tasks": done_tasks,
                "in_progress_tasks": in_progress_tasks,
                "blocked_tasks": blocked_tasks,
                "todo_tasks": todo_tasks,
                "total_minutes": total_minutes,
                "report_count": len(reports),
            },
        }

    def upsert_daily_report(
        self,
        date: str,
        payload: Dict[str, Any],
        *,
        mark_edited: bool = True,
        sync_meta: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        date = validate_date(date, "date")

        def _upsert(conn: sqlite3.Connection) -> Dict[str, Any]:
            existing = conn.execute("SELECT * FROM daily_reports WHERE date = ?", (date,)).fetchone()
            now = utc_now_iso()
            base = (
                self._serialize_daily_report(existing)
                if existing
                else self._default_day_shell(date)
            )
            title = str(payload["title"]).strip() if "title" in payload else base["title"]
            if not title:
                title = f"{date} 工作日志"
            overview = (
                str(payload["overview"]).strip() if "overview" in payload else base["overview"]
            )
            highlights = (
                _ensure_string_list(payload["highlights"], "highlights")
                if "highlights" in payload
                else base["highlights"]
            )
            blockers = (
                _ensure_string_list(payload["blockers"], "blockers")
                if "blockers" in payload
                else base["blockers"]
            )
            ai_summary_md = (
                str(payload["ai_summary_md"])
                if "ai_summary_md" in payload
                else base["ai_summary_md"]
            )
            meta = sync_meta if sync_meta is not None else base["sync_meta"]
            is_edited_int = 1 if mark_edited else 0

            if existing:
                conn.execute(
                    """
                    UPDATE daily_reports
                    SET title = ?, overview = ?, highlights = ?, blockers = ?,
                        ai_summary_md = ?, is_edited = ?, sync_meta = ?, updated_at = ?
                    WHERE date = ?
                    """,
                    (
                        title,
                        overview,
                        json.dumps(highlights, ensure_ascii=False),
                        json.dumps(blockers, ensure_ascii=False),
                        ai_summary_md,
                        is_edited_int,
                        json.dumps(meta, ensure_ascii=False),
                        now,
                        date,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO daily_reports (
                        date, title, overview, highlights, blockers, ai_summary_md,
                        is_edited, sync_meta, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        date,
                        title,
                        overview,
                        json.dumps(highlights, ensure_ascii=False),
                        json.dumps(blockers, ensure_ascii=False),
                        ai_summary_md,
                        is_edited_int,
                        json.dumps(meta, ensure_ascii=False),
                        now,
                        now,
                    ),
                )
            row = conn.execute("SELECT * FROM daily_reports WHERE date = ?", (date,)).fetchone()
            return self._serialize_daily_report(row)

        return self._run_write(_upsert)

    def get_daily_report_raw(self, date: str) -> Optional[Dict[str, Any]]:
        date = validate_date(date, "date")
        conn = self._get_conn()
        row = conn.execute("SELECT * FROM daily_reports WHERE date = ?", (date,)).fetchone()
        return self._serialize_daily_report(row) if row else None

    def delete_day(self, date: str, with_tasks: bool = True) -> Dict[str, Any]:
        date = validate_date(date, "date")

        def _delete(conn: sqlite3.Connection) -> Dict[str, Any]:
            conn.execute("DELETE FROM daily_reports WHERE date = ?", (date,))
            deleted_tasks = 0
            deleted_reports = 0
            if with_tasks:
                now = utc_now_iso()
                cur_t = conn.execute(
                    "UPDATE tasks SET is_deleted = 1, updated_at = ? WHERE date = ? AND is_deleted = 0",
                    (now, date),
                )
                deleted_tasks = cur_t.rowcount if cur_t.rowcount >= 0 else 0
                cur_r = conn.execute(
                    "UPDATE reports SET is_deleted = 1, updated_at = ? WHERE date = ? AND is_deleted = 0",
                    (now, date),
                )
                deleted_reports = cur_r.rowcount if cur_r.rowcount >= 0 else 0
            return {
                "ok": True,
                "deleted_tasks": deleted_tasks,
                "deleted_reports": deleted_reports,
            }

        return self._run_write(_delete)

    # ------------------------------------------------------------------
    # Idempotent ingest / microlog / sync runs
    # ------------------------------------------------------------------

    def find_tasks_for_ingest_refine(self, items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Return subset of incoming tasks eligible for AI refinement."""
        conn = self._get_conn()
        eligible: List[Dict[str, Any]] = []
        for idx, item in enumerate(items):
            if not isinstance(item, dict) or not item.get("needs_refine"):
                continue
            ext_key = str(item.get("external_key") or "").strip()
            if ext_key:
                existing = conn.execute(
                    "SELECT is_user_edited, is_deleted FROM tasks WHERE external_key = ?",
                    (ext_key,),
                ).fetchone()
                if existing and (existing["is_user_edited"] or existing["is_deleted"]):
                    continue
            copy_item = dict(item)
            copy_item["_ingest_index"] = idx
            eligible.append(copy_item)
        return eligible

    def ingest_items(
        self,
        tasks_in: List[Dict[str, Any]],
        reports_in: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Idempotently upsert tasks and reports by external_key."""

        def _ingest(conn: sqlite3.Connection) -> Dict[str, Any]:
            now = utc_now_iso()
            tasks_upserted = 0
            tasks_skipped = 0
            reports_upserted = 0
            reports_skipped = 0
            ext_key_to_task_id: Dict[str, str] = {}
            touched_dates = set()

            for item in tasks_in:
                if not isinstance(item, dict):
                    continue
                ext_key = str(item.get("external_key") or "").strip() or None
                existing = None
                if ext_key:
                    existing = conn.execute(
                        "SELECT * FROM tasks WHERE external_key = ?", (ext_key,)
                    ).fetchone()

                if existing and (existing["is_user_edited"] or existing["is_deleted"]):
                    tasks_skipped += 1
                    if not existing["is_deleted"]:
                        ext_key_to_task_id[ext_key] = existing["id"]
                    continue

                fields = self._validate_task_fields(
                    conn, item, partial=False, fallback_misc_project=True
                )
                touched_dates.add(fields["date"])

                if existing:
                    task_id = existing["id"]
                    conn.execute(
                        """
                        UPDATE tasks
                        SET date = ?, start_time = ?, end_time = ?, project_id = ?, source = ?,
                            category = ?, status = ?, title = ?, summary = ?, outcome = ?, tags = ?,
                            updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            fields["date"],
                            fields["start_time"],
                            fields["end_time"],
                            fields["project_id"],
                            fields["source"],
                            fields["category"],
                            fields["status"],
                            fields["title"],
                            fields["summary"],
                            fields["outcome"],
                            json.dumps(fields["tags"], ensure_ascii=False),
                            now,
                            task_id,
                        ),
                    )
                else:
                    task_id = f"task_{uuid.uuid4().hex[:16]}"
                    conn.execute(
                        """
                        INSERT INTO tasks (
                            id, date, start_time, end_time, project_id, source, category, status,
                            title, summary, outcome, tags, external_key, is_user_edited, is_deleted,
                            created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                        """,
                        (
                            task_id,
                            fields["date"],
                            fields["start_time"],
                            fields["end_time"],
                            fields["project_id"],
                            fields["source"],
                            fields["category"],
                            fields["status"],
                            fields["title"],
                            fields["summary"],
                            fields["outcome"],
                            json.dumps(fields["tags"], ensure_ascii=False),
                            ext_key,
                            now,
                            now,
                        ),
                    )
                tasks_upserted += 1
                if ext_key:
                    ext_key_to_task_id[ext_key] = task_id

            for rep in reports_in:
                if not isinstance(rep, dict):
                    continue
                ext_key = str(rep.get("external_key") or "").strip() or None
                existing_rep = None
                if ext_key:
                    existing_rep = conn.execute(
                        "SELECT * FROM reports WHERE external_key = ?", (ext_key,)
                    ).fetchone()

                if existing_rep and (existing_rep["is_user_edited"] or existing_rep["is_deleted"]):
                    reports_skipped += 1
                    continue

                rep_copy = dict(rep)
                if not rep_copy.get("task_id") and rep_copy.get("task_external_key"):
                    t_ext = str(rep_copy["task_external_key"]).strip()
                    resolved_tid = ext_key_to_task_id.get(t_ext)
                    if not resolved_tid:
                        t_row = conn.execute(
                            "SELECT id FROM tasks WHERE external_key = ? AND is_deleted = 0",
                            (t_ext,),
                        ).fetchone()
                        if t_row:
                            resolved_tid = t_row["id"]
                    if resolved_tid:
                        rep_copy["task_id"] = resolved_tid

                fields = self._validate_report_fields(
                    conn, rep_copy, partial=False, fallback_misc_project=True
                )
                touched_dates.add(fields["date"])

                if existing_rep:
                    conn.execute(
                        """
                        UPDATE reports
                        SET task_id = ?, date = ?, project_id = ?, title = ?, format = ?,
                            content = ?, source_path = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            fields["task_id"],
                            fields["date"],
                            fields["project_id"],
                            fields["title"],
                            fields["format"],
                            fields["content"],
                            fields["source_path"],
                            now,
                            existing_rep["id"],
                        ),
                    )
                else:
                    report_id = f"rep_{uuid.uuid4().hex[:16]}"
                    conn.execute(
                        """
                        INSERT INTO reports (
                            id, task_id, date, project_id, title, format, content,
                            source_path, external_key, is_user_edited, is_deleted,
                            created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                        """,
                        (
                            report_id,
                            fields["task_id"],
                            fields["date"],
                            fields["project_id"],
                            fields["title"],
                            fields["format"],
                            fields["content"],
                            fields["source_path"],
                            ext_key,
                            now,
                            now,
                        ),
                    )
                reports_upserted += 1

            return {
                "tasks_upserted": tasks_upserted,
                "tasks_skipped": tasks_skipped,
                "reports_upserted": reports_upserted,
                "reports_skipped": reports_skipped,
                "touched_dates": sorted(touched_dates),
            }

        return self._run_write(_ingest)

    def microlog(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Quickly upsert a single task + optional inline report."""
        now_dt = datetime.now()
        default_date = now_dt.strftime("%Y-%m-%d")
        default_end = now_dt.strftime("%H:%M")

        task_payload = dict(payload)
        task_payload.setdefault("date", default_date)
        if str(task_payload.get("status") or "done").strip() == "todo":
            task_payload.setdefault("start_time", "")
            task_payload.setdefault("end_time", "")
        else:
            if not task_payload.get("end_time"):
                task_payload["end_time"] = default_end
            if not task_payload.get("start_time"):
                task_payload["start_time"] = task_payload["end_time"]
        if not task_payload.get("project_id"):
            task_payload["project_id"] = "misc"

        report_payload = task_payload.pop("report", None)

        def _micro(conn: sqlite3.Connection) -> Dict[str, Any]:
            now = utc_now_iso()
            ext_key = str(task_payload.get("external_key") or "").strip() or None
            existing_task = None
            if ext_key:
                existing_task = conn.execute(
                    "SELECT * FROM tasks WHERE external_key = ?", (ext_key,)
                ).fetchone()

            if existing_task and (existing_task["is_user_edited"] or existing_task["is_deleted"]):
                if existing_task["is_deleted"]:
                    raise ConflictError("Task external_key was deleted by user")
                task_id = existing_task["id"]
                task_date = existing_task["date"]
                task_project = existing_task["project_id"]
            elif existing_task:
                fields = self._validate_task_fields(
                    conn, task_payload, partial=False, fallback_misc_project=True
                )
                task_id = existing_task["id"]
                task_date = fields["date"]
                task_project = fields["project_id"]
                conn.execute(
                    """
                    UPDATE tasks
                    SET date = ?, start_time = ?, end_time = ?, project_id = ?, source = ?,
                        category = ?, status = ?, title = ?, summary = ?, outcome = ?, tags = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        fields["date"],
                        fields["start_time"],
                        fields["end_time"],
                        fields["project_id"],
                        fields["source"],
                        fields["category"],
                        fields["status"],
                        fields["title"],
                        fields["summary"],
                        fields["outcome"],
                        json.dumps(fields["tags"], ensure_ascii=False),
                        now,
                        task_id,
                    ),
                )
            else:
                fields = self._validate_task_fields(
                    conn, task_payload, partial=False, fallback_misc_project=True
                )
                task_id = f"task_{uuid.uuid4().hex[:16]}"
                task_date = fields["date"]
                task_project = fields["project_id"]
                conn.execute(
                    """
                    INSERT INTO tasks (
                        id, date, start_time, end_time, project_id, source, category, status,
                        title, summary, outcome, tags, external_key, is_user_edited, is_deleted,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                    """,
                    (
                        task_id,
                        fields["date"],
                        fields["start_time"],
                        fields["end_time"],
                        fields["project_id"],
                        fields["source"],
                        fields["category"],
                        fields["status"],
                        fields["title"],
                        fields["summary"],
                        fields["outcome"],
                        json.dumps(fields["tags"], ensure_ascii=False),
                        ext_key,
                        now,
                        now,
                    ),
                )

            report_obj: Optional[Dict[str, Any]] = None
            if isinstance(report_payload, dict) and report_payload.get("content") is not None:
                rep_in = dict(report_payload)
                rep_in.setdefault("date", task_date)
                rep_in.setdefault("project_id", task_project)
                rep_in.setdefault("title", task_payload.get("title") or "工作报告")
                rep_in["task_id"] = task_id
                rep_ext = str(rep_in.get("external_key") or "").strip() or None
                existing_rep = None
                if rep_ext:
                    existing_rep = conn.execute(
                        "SELECT * FROM reports WHERE external_key = ?", (rep_ext,)
                    ).fetchone()

                if existing_rep and (existing_rep["is_user_edited"] or existing_rep["is_deleted"]):
                    if not existing_rep["is_deleted"]:
                        report_obj = self._serialize_report_full(existing_rep)
                elif existing_rep:
                    r_fields = self._validate_report_fields(
                        conn, rep_in, partial=False, fallback_misc_project=True
                    )
                    conn.execute(
                        """
                        UPDATE reports
                        SET task_id = ?, date = ?, project_id = ?, title = ?, format = ?,
                            content = ?, source_path = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            r_fields["task_id"],
                            r_fields["date"],
                            r_fields["project_id"],
                            r_fields["title"],
                            r_fields["format"],
                            r_fields["content"],
                            r_fields["source_path"],
                            now,
                            existing_rep["id"],
                        ),
                    )
                    rep_row = conn.execute(
                        "SELECT * FROM reports WHERE id = ?", (existing_rep["id"],)
                    ).fetchone()
                    report_obj = self._serialize_report_full(rep_row)
                else:
                    r_fields = self._validate_report_fields(
                        conn, rep_in, partial=False, fallback_misc_project=True
                    )
                    report_id = f"rep_{uuid.uuid4().hex[:16]}"
                    conn.execute(
                        """
                        INSERT INTO reports (
                            id, task_id, date, project_id, title, format, content,
                            source_path, external_key, is_user_edited, is_deleted,
                            created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                        """,
                        (
                            report_id,
                            r_fields["task_id"],
                            r_fields["date"],
                            r_fields["project_id"],
                            r_fields["title"],
                            r_fields["format"],
                            r_fields["content"],
                            r_fields["source_path"],
                            rep_ext,
                            now,
                            now,
                        ),
                    )
                    rep_row = conn.execute(
                        "SELECT * FROM reports WHERE id = ?", (report_id,)
                    ).fetchone()
                    report_obj = self._serialize_report_full(rep_row)

            task_row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            linked = self._linked_reports_by_task(conn, [task_id])
            return {
                "ok": True,
                "task": self._serialize_task(task_row, linked.get(task_id, [])),
                "report": report_obj,
            }

        return self._run_write(_micro)

    def record_sync_run(
        self,
        *,
        mode: str,
        target_dates: List[str],
        tasks_upserted: int,
        reports_upserted: int,
        ai_refined: int,
        status: str = "ok",
        message: str = "",
    ) -> int:
        if mode not in VALID_SYNC_MODES:
            mode = "manual"

        def _insert(conn: sqlite3.Connection) -> int:
            cur = conn.execute(
                """
                INSERT INTO sync_runs (
                    run_at, mode, target_dates, tasks_upserted, reports_upserted,
                    ai_refined, status, message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    utc_now_iso(),
                    mode,
                    json.dumps(target_dates, ensure_ascii=False),
                    tasks_upserted,
                    reports_upserted,
                    ai_refined,
                    status,
                    message,
                ),
            )
            return int(cur.lastrowid)

        return self._run_write(_insert)

    def list_sync_runs(self, limit: int = 20) -> List[Dict[str, Any]]:
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT * FROM sync_runs ORDER BY id DESC LIMIT ?", (max(1, limit),)
        ).fetchall()
        return [
            {
                "id": r["id"],
                "run_at": r["run_at"],
                "mode": r["mode"],
                "target_dates": _json_loads_list(r["target_dates"]),
                "tasks_upserted": r["tasks_upserted"],
                "reports_upserted": r["reports_upserted"],
                "ai_refined": r["ai_refined"],
                "status": r["status"],
                "message": r["message"],
            }
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Maintenance helpers
    # ------------------------------------------------------------------

    def prune_sync_runs(self, keep: int) -> int:
        def _prune(conn: sqlite3.Connection) -> int:
            cur = conn.execute(
                """
                DELETE FROM sync_runs
                WHERE id NOT IN (
                    SELECT id FROM sync_runs ORDER BY id DESC LIMIT ?
                )
                """,
                (max(1, int(keep)),),
            )
            return cur.rowcount if cur.rowcount >= 0 else 0

        return self._run_write(_prune)

    def wal_checkpoint(self) -> Dict[str, int]:
        with self._write_lock:
            conn = self._get_conn()
            row = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            if row:
                return {"busy": int(row[0]), "log": int(row[1]), "checkpointed": int(row[2])}
            return {"busy": 0, "log": 0, "checkpointed": 0}

    def create_backup(self, backups_dir: Path, prefix: str = "worklog") -> Path:
        """Create an atomic timestamped SQLite backup using sqlite3.Connection.backup."""
        backups_dir = Path(backups_dir)
        backups_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        target = backups_dir / f"{prefix}-{stamp}.db"
        tmp_target = backups_dir / f".{prefix}-{stamp}.{uuid.uuid4().hex[:6]}.tmp"

        with self._write_lock:
            src_conn = self._get_conn()
            dst_conn = sqlite3.connect(str(tmp_target))
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
        os.replace(str(tmp_target), str(target))
        return target

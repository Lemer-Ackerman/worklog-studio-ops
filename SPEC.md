# Worklog Studio — Shared Architecture & API Specification

## Overview
Worklog Studio is a self-hosted work journal, daily report, embedded-report vault, and AI month-end rollup web application mounted at `/worklog` behind the existing portal on `lemer-server01` (`omb-portal` + Caddy + `lemer-id` `forward_auth`), completely isolated from `/bot/reports`.

## Base Path & Dual Access
- Browser access via Caddy: `/worklog` and `/worklog/*` → reverse-proxied to `{$WORKLOG_UPSTREAM}` (Caddy does NOT strip `/worklog`; backend strips leading `/worklog` prefix transparently so BOTH `/worklog/api/...` and `/api/...` work seamlessly!).
- Tailscale push access from Mac: `http://<tailscale-host>:<worklog-port>/api/...` authenticated via `Authorization: Bearer <WORKLOG_API_TOKEN>`.
- Loopback requests from Caddy are trusted as already authenticated by Caddy's `lemer-id` `forward_auth`. Non-loopback requests MUST present a valid Bearer token for ALL `/api/*` endpoints (and reject browser UI access without token, returning 401).

## Default Projects (Seeded on first init)
| id | name | description | color | icon | match_keywords | sort_order |
|---|---|---|---|---|---|---|
| `tk-schedule` | `TK发布排班台` | TikTok 发布排班台、发布器、账号排期与创意工具 | `#3b82f6` | `📅` | `["tk发布排班台","tk发布排版台","排班台","排版台","publisher","tiktok","短视频发布","tk原链接","对标视频","博主"]` | 10 |
| `andsee` | `andsee` | andsee 产品研发、前端交互与业务功能 | `#10b981` | `👁️` | `["andsee"]` | 20 |
| `ngs-proxy` | `NGSProxy` | NGS Proxy / Office Proxy 代理网关、客户端与节点管理 | `#8b5cf6` | `🛡️` | `["ngsproxy","ngs proxy","office-proxy","office proxy","ngs2","sing-box","代理","vpn","节点","mihomo"]` | 30 |
| `case` | `case` | 案例拆解、专项 Case 分析与复刻实验 | `#f59e0b` | `🧪` | `["case","案例","复刻","拆解","测号","实验","retakes","shortdrama","jimeng"]` | 40 |
| `misc` | `杂项` | 处理账号、二维码、环境排障、临时事务与工具维护 | `#64748b` | `🧩` | `["账号","二维码","qrcode","linktree","鼠标","portal","门户","bot","worklog","日报","飞书","考勤","打卡"]` | 99 |

## SQLite Schema (`data/worklog.db`, WAL mode, foreign keys ON)
1. `projects`:
   - `id TEXT PRIMARY KEY`
   - `name TEXT NOT NULL UNIQUE`
   - `description TEXT NOT NULL DEFAULT ''`
   - `color TEXT NOT NULL DEFAULT '#3b82f6'`
   - `icon TEXT NOT NULL DEFAULT '📁'`
   - `match_keywords TEXT NOT NULL DEFAULT '[]'` (JSON string array)
   - `sort_order INTEGER NOT NULL DEFAULT 50`
   - `created_at TEXT NOT NULL`
2. `daily_reports`:
   - `date TEXT PRIMARY KEY` (`YYYY-MM-DD`)
   - `title TEXT NOT NULL DEFAULT ''`
   - `overview TEXT NOT NULL DEFAULT ''`
   - `highlights TEXT NOT NULL DEFAULT '[]'` (JSON array of strings)
   - `blockers TEXT NOT NULL DEFAULT '[]'` (JSON array of strings)
   - `ai_summary_md TEXT NOT NULL DEFAULT ''`
   - `is_edited INTEGER NOT NULL DEFAULT 0`
   - `sync_meta TEXT NOT NULL DEFAULT '{}'` (JSON object)
   - `created_at TEXT NOT NULL`
   - `updated_at TEXT NOT NULL`
3. `tasks`:
   - `id TEXT PRIMARY KEY`
   - `date TEXT NOT NULL` (`YYYY-MM-DD`)
   - `start_time TEXT NOT NULL` (`HH:MM`)
   - `end_time TEXT NOT NULL` (`HH:MM`)
   - `project_id TEXT NOT NULL REFERENCES projects(id)`
   - `source TEXT NOT NULL DEFAULT 'manual'` (`codex` | `antigravity` | `manual` | `merged`)
   - `category TEXT NOT NULL DEFAULT 'feature'` (`feature` | `bugfix` | `optimize` | `ops` | `research` | `report` | `misc`)
   - `status TEXT NOT NULL DEFAULT 'done'` (`done` | `in_progress` | `blocked`)
   - `title TEXT NOT NULL`
   - `summary TEXT NOT NULL DEFAULT ''`
   - `outcome TEXT NOT NULL DEFAULT ''`
   - `tags TEXT NOT NULL DEFAULT '[]'` (JSON array of strings)
   - `external_key TEXT UNIQUE` (nullable)
   - `is_user_edited INTEGER NOT NULL DEFAULT 0`
   - `is_deleted INTEGER NOT NULL DEFAULT 0`
   - `created_at TEXT NOT NULL`
   - `updated_at TEXT NOT NULL`
4. `reports`:
   - `id TEXT PRIMARY KEY`
   - `task_id TEXT REFERENCES tasks(id) ON DELETE SET NULL`
   - `date TEXT NOT NULL`
   - `project_id TEXT NOT NULL REFERENCES projects(id)`
   - `title TEXT NOT NULL`
   - `format TEXT NOT NULL DEFAULT 'markdown'` (`markdown` | `html` | `text`)
   - `content TEXT NOT NULL`
   - `source_path TEXT NOT NULL DEFAULT ''`
   - `external_key TEXT UNIQUE` (nullable)
   - `is_user_edited INTEGER NOT NULL DEFAULT 0`
   - `is_deleted INTEGER NOT NULL DEFAULT 0`
   - `created_at TEXT NOT NULL`
   - `updated_at TEXT NOT NULL`
5. `sync_runs`:
   - `id INTEGER PRIMARY KEY AUTOINCREMENT`
   - `run_at TEXT NOT NULL`
   - `mode TEXT NOT NULL` (`microlog` | `pre_sync` | `daily_final` | `manual` | `backfill`)
   - `target_dates TEXT NOT NULL DEFAULT '[]'` (JSON array)
   - `tasks_upserted INTEGER NOT NULL DEFAULT 0`
   - `reports_upserted INTEGER NOT NULL DEFAULT 0`
   - `ai_refined INTEGER NOT NULL DEFAULT 0`
   - `status TEXT NOT NULL DEFAULT 'ok'`
   - `message TEXT NOT NULL DEFAULT ''`

## REST API Contract (all JSON responses use UTF-8; frontend detects base path from `window.location.pathname` prefix `/worklog` or `/`)

- `GET /health` -> `200 {"ok": true, "service": "worklog-studio", "db_ok": true, "disk_free_mb": 5600, "now": "..."}`
- `GET /api/projects` -> `200 {"projects": [{id, name, description, color, icon, match_keywords, sort_order, stats: {total_tasks, done_tasks, in_progress_tasks, total_reports, total_minutes}}]}`
- `POST /api/projects` -> body `{name, description?, color?, icon?, match_keywords?, sort_order?}` -> `201 {"project": {...}}`
- `PATCH /api/projects/<id>` -> body partial fields -> `200 {"project": {...}}`
- `DELETE /api/projects/<id>` -> cannot delete `misc`; moves tasks & reports to `misc` -> `200 {"ok": true, "reassigned_to": "misc"}`

- `GET /api/calendar?month=YYYY-MM` -> `200 {"month": "2026-12", "days": [{"date": "2026-12-14", "task_count": 5, "done_count": 4, "in_progress_count": 1, "blocked_count": 0, "report_count": 2, "total_minutes": 210, "projects": ["tk-schedule","andsee"], "has_overview": true}], "stats": {"total_tasks": 42, "done_tasks": 36, "in_progress_tasks": 5, "blocked_tasks": 1, "total_reports": 10, "active_days": 11, "total_minutes": 1820, "by_project": {...}, "by_source": {...}}}`

- `GET /api/days?from=YYYY-MM-DD&to=YYYY-MM-DD&project_id=&source=&status=&q=` -> `200 {"days": [{"date", "title", "overview", "highlights", "blockers", "task_count", "done_count", "in_progress_count", "report_count", "total_minutes", "projects": [...]}]}`
- `GET /api/days/<date>` -> `200 {"date": "YYYY-MM-DD", "day": {...daily_report or default shell...}, "tasks": [{...task, duration_minutes, reports: [{id, title, format, source_path, updated_at}]}], "reports": [{id, task_id, date, project_id, title, format, source_path, snippet, created_at, updated_at}], "stats": {total_tasks, done_tasks, in_progress_tasks, blocked_tasks, total_minutes, report_count}}`
- `PUT /api/days/<date>` -> body `{title?, overview?, highlights?, blockers?, ai_summary_md?}` -> sets `is_edited=1` -> `200 {"day": {...}}`
- `POST /api/days/<date>/regenerate` -> regenerates daily overview/highlights/blockers/ai_summary_md from current active tasks using AI (fallback deterministic), resets `is_edited=0` -> `200 {"day": {...}, "ai_refined": true|false}`
- `DELETE /api/days/<date>?with_tasks=1` -> deletes `daily_reports` row; if `with_tasks=1` (default `1`), soft-deletes tasks & reports on that date -> `200 {"ok": true, "deleted_tasks": N, "deleted_reports": M}`

- `GET /api/tasks?from=&to=&date=&project_id=&source=&status=&q=&limit=200` -> `200 {"tasks": [{...task, duration_minutes, reports: [...]}]}`
- `POST /api/tasks` -> body `{date, start_time, end_time, project_id, source?, category?, status?, title, summary?, outcome?, tags?}` -> `201 {"task": {...}}`
- `PATCH /api/tasks/<id>` -> partial update, sets `is_user_edited=1` -> `200 {"task": {...}}`
- `DELETE /api/tasks/<id>?delete_reports=0` -> soft-tombstone if `external_key` exists else delete -> `200 {"ok": true}`

- `GET /api/reports?project_id=&date=&from=&to=&task_id=&q=` -> `200 {"reports": [{id, task_id, task_title, date, project_id, title, format, source_path, snippet, char_count, created_at, updated_at}]}`
- `GET /api/reports/<id>` -> `200 {"report": {...full record including content...}}`
- `GET /api/reports/<id>/raw` -> raw `text/html` (with strict CSP sandbox header) or `text/markdown`
- `POST /api/reports` -> body `{date, project_id, task_id?, title, format?, content, source_path?}` -> `201 {"report": {...}}`
- `PATCH /api/reports/<id>` -> partial update, sets `is_user_edited=1` -> `200 {"report": {...}}`
- `DELETE /api/reports/<id>` -> soft-tombstone if `external_key` exists else delete -> `200 {"ok": true}`

- `GET /api/export?from=YYYY-MM-DD&to=YYYY-MM-DD&project_id=&format=ai_md|human_md|json&include_reports=1` -> returns `text/markdown` or `application/json` (or JSON envelope `{filename, format, content, stats}` when `?envelope=1`)
- `POST /api/ai/monthly-summary` -> body `{from, to, project_id?, style?: "executive"|"detailed"|"okr"}` -> `200 {"markdown": "...", "ai_refined": true|false, "stats": {...}}`

- `POST /api/ingest` -> body `{mode: "daily_final"|"pre_sync"|"manual"|"backfill"|"microlog", target_dates: ["YYYY-MM-DD"], tasks: [...], reports: [...], run_ai_refine: true}` -> idempotently upserts tasks & reports (skipping rows where `is_user_edited=1` or `is_deleted=1`), regenerates un-edited daily reports for `target_dates`, logs `sync_runs` -> `200 {"ok": true, "tasks_upserted": N, "tasks_skipped": K, "reports_upserted": M, "ai_refined_days": [...], "run_id": 123}`
- `POST /api/microlog` -> single task quick upsert + optional inline report -> `200 {"ok": true, "task": {...}, "report": {...}|null}`
- `GET /api/sync-status` -> `200 {"runs": [...last 20...], "storage": {"db_bytes": ..., "cache_bytes": ..., "backup_bytes": ..., "disk_free_mb": ...}, "llm_configured": true|false, "last_cleanup": {...}}`
- `POST /api/maintenance/cleanup` -> runs cache/temp/backup/old-sync-run cleanup -> `200 {"ok": true, "freed_bytes": ..., "removed_files": ..., "pruned_runs": ...}`

## Design & Security Requirements
- Zero hardcoded tokens, secrets, localhost dev URLs, or upstream vendor names in production templates, UI copy, or code.
- HTML report preview MUST run in sandboxed iframe (`sandbox="allow-same-origin"` or strict CSP, no script execution).
- Markdown rendering in UI MUST escape raw HTML to prevent XSS.
- Keep server footprint small and maintain automatic cleanup of caches, temporary files, and old SQLite backups (> 14 days).

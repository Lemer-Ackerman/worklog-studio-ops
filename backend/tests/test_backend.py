"""Comprehensive unit and HTTP integration tests for Worklog Studio backend."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from backend import server as server_mod
from backend.cleanup import LAST_CLEANUP_FILENAME, run_cleanup
from backend.config import Config
from backend.db import WorklogDB, compute_duration_minutes
from backend.exporter import export_worklog


class _MockLLMState:
    def __init__(self) -> None:
        self.calls = []
        self.mode = "ok"  # ok | fail_first | invalid_json


def _start_mock_llm_server(state: _MockLLMState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            req_json = json.loads(raw)
            state.calls.append(
                {
                    "auth": self.headers.get("Authorization", ""),
                    "model": req_json.get("model"),
                    "messages": req_json.get("messages"),
                }
            )
            model = req_json.get("model")
            if state.mode == "fail_first" and model == "bad-model":
                self.send_response(503)
                self.end_headers()
                self.wfile.write(b'{"error": "unavailable"}')
                return

            if state.mode == "invalid_json":
                content = "not valid json at all"
            else:
                sys_prompt = req_json["messages"][0]["content"]
                if "JSON 数组" in sys_prompt:
                    user_items = json.loads(req_json["messages"][1]["content"])
                    content = json.dumps(
                        [
                            {
                                "idx": item["idx"],
                                "title": f"精炼：{item['title'][:12]}",
                                "summary": "AI 提炼后的中文摘要。",
                                "outcome": "已完成并验证",
                                "category": "feature",
                                "status": "done"
                                if ("已修复" in (item.get("outcome") or "") or "测试通过" in (item.get("outcome") or ""))
                                else item.get("status", "done"),
                            }
                            for item in user_items
                        ],
                        ensure_ascii=False,
                    )
                elif "跨日状态核对" in sys_prompt:
                    req_payload = json.loads(req_json["messages"][1]["content"])
                    open_items = req_payload.get("open_tasks", [])
                    done_items = req_payload.get("recent_done_tasks", [])
                    closed = []
                    for o in open_items:
                        for d in done_items:
                            if o.get("project_id") == d.get("project_id") and (
                                "超时" in o.get("title", "") and "超时" in d.get("title", "")
                                or "排班" in o.get("title", "") and "排班" in d.get("title", "")
                            ):
                                closed.append(
                                    {
                                        "open_task_id": o["id"],
                                        "reason": f"已在 {d['date']} 任务「{d['title']}」中完成修复与上线",
                                    }
                                )
                                break
                    content = json.dumps({"closed": closed}, ensure_ascii=False)
                elif "月度/阶段复盘" in sys_prompt:
                    content = "# AI 月度复盘\n\n## 核心交付\n- 各项目稳步推进"
                else:
                    content = json.dumps(
                        {
                            "title": "2026-12-14 AI 精炼日报",
                            "overview": "今日重点推进核心模块研发与测试。",
                            "highlights": ["[TK发布排班台] 完成后端接口开发"],
                            "blockers": [],
                            "ai_summary_md": "## AI 摘要\n- ✅ 09:00–11:00 完成开发",
                        },
                        ensure_ascii=False,
                    )

            body = json.dumps(
                {"choices": [{"message": {"content": content}}]}, ensure_ascii=False
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, t


class TestUnitHelpers(unittest.TestCase):
    def test_compute_duration_minutes(self):
        self.assertEqual(compute_duration_minutes("09:00", "11:30"), 150)
        self.assertEqual(compute_duration_minutes("09:00", "11:30", status="todo"), 0)
        self.assertEqual(compute_duration_minutes("", "", status="done"), 0)
        self.assertEqual(compute_duration_minutes("9:05", "9:05"), 0)
        self.assertEqual(compute_duration_minutes("23:30", "00:30"), 60)
        self.assertEqual(compute_duration_minutes("14:00", "13:00"), 0)
        self.assertEqual(compute_duration_minutes("bad", "10:00"), 0)
        self.assertEqual(compute_duration_minutes("23:00", "24:00"), 60)

    def test_prefix_stripping(self):
        self.assertEqual(server_mod.strip_worklog_prefix("/worklog"), "/")
        self.assertEqual(server_mod.strip_worklog_prefix("/worklog/"), "/")
        self.assertEqual(server_mod.strip_worklog_prefix("/worklog/api/projects"), "/api/projects")
        self.assertEqual(server_mod.strip_worklog_prefix("/api/projects"), "/api/projects")
        self.assertEqual(server_mod.strip_worklog_prefix("/"), "/")


class TestWorklogBackendIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data_dir = self.root / "data"
        self.fe_dir = self.root / "frontend"
        (self.fe_dir / "assets").mkdir(parents=True)
        (self.fe_dir / "index.html").write_text("<html><body>Worklog UI</body></html>", encoding="utf-8")
        (self.fe_dir / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")

        self.token_file = self.root / "api_token.txt"
        self.token_file.write_text("test-secret-token-123\n", encoding="utf-8")

        self.config = Config(
            data_dir=self.data_dir,
            frontend_dir=self.fe_dir,
            bind_hosts=["127.0.0.1"],
            port=0,
            token_file=str(self.token_file),
            cache_max_age_hours=24,
            backup_keep_days=7,
            max_sync_runs=5,
            max_body_bytes=64 * 1024,
        )
        self.config.ensure_dirs()
        self.db = WorklogDB(self.config.db_path)
        self.srv = server_mod.WorklogHTTPServer(("127.0.0.1", 0), self.config, self.db)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(timeout=2)
        self.db.close()
        self.tmp.cleanup()

    def _request(self, method: str, path: str, body=None, headers=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        req_headers = dict(headers or {})
        data = None
        if body is not None:
            if isinstance(body, (dict, list)):
                data = json.dumps(body, ensure_ascii=False).encode("utf-8")
                req_headers.setdefault("Content-Type", "application/json")
            elif isinstance(body, bytes):
                data = body
            else:
                data = str(body).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read()
                return resp.status, dict(resp.headers), raw
        except urllib.error.HTTPError as err:
            raw = err.read()
            return err.code, dict(err.headers), raw

    def _json(self, method: str, path: str, body=None, headers=None):
        status, hdrs, raw = self._request(method, path, body=body, headers=headers)
        return status, hdrs, json.loads(raw.decode("utf-8"))

    # ------------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------------

    def test_default_projects_and_crud(self):
        status, _, data = self._json("GET", "/api/projects")
        self.assertEqual(status, 200)
        ids = [p["id"] for p in data["projects"]]
        self.assertEqual(ids, ["tk-schedule", "andsee", "ngs-proxy", "case", "misc"])

        # Create project
        status, _, created = self._json(
            "POST",
            "/api/projects",
            {"name": "Alpha Tool", "description": "desc", "match_keywords": ["alpha"], "sort_order": 5},
        )
        self.assertEqual(status, 201)
        pid = created["project"]["id"]
        self.assertEqual(pid, "alpha-tool")

        # Duplicate name -> 409
        status, _, _ = self._json("POST", "/api/projects", {"name": "Alpha Tool"})
        self.assertEqual(status, 409)

        # Create task under new project, then delete project -> reassigned to misc
        status, _, t_res = self._json(
            "POST",
            "/api/tasks",
            {
                "date": "2026-12-14",
                "start_time": "09:00",
                "end_time": "10:00",
                "project_id": pid,
                "title": "Build alpha",
            },
        )
        self.assertEqual(status, 201)
        tid = t_res["task"]["id"]

        # Cannot delete misc
        status, _, _ = self._json("DELETE", "/api/projects/misc")
        self.assertEqual(status, 400)

        # Delete alpha-tool
        status, _, del_res = self._json("DELETE", f"/api/projects/{pid}")
        self.assertEqual(status, 200)
        self.assertEqual(del_res["reassigned_to"], "misc")

        # Verify task moved to misc
        _, _, tasks_res = self._json("GET", "/api/tasks?date=2026-12-14")
        moved = next(t for t in tasks_res["tasks"] if t["id"] == tid)
        self.assertEqual(moved["project_id"], "misc")

    def test_tasks_reports_raw_csp_and_tombstones(self):
        # Create task
        status, _, t_res = self._json(
            "POST",
            "/api/tasks",
            {
                "date": "2026-12-14",
                "start_time": "10:00",
                "end_time": "12:15",
                "project_id": "tk-schedule",
                "source": "codex",
                "category": "feature",
                "status": "done",
                "title": "实现排班台接口",
                "summary": "完成全量接口",
                "outcome": "单测通过",
                "tags": ["backend", "api"],
            },
        )
        self.assertEqual(status, 201)
        task = t_res["task"]
        self.assertEqual(task["duration_minutes"], 135)

        # Patch task sets is_user_edited
        status, _, p_res = self._json(
            "PATCH", f"/api/tasks/{task['id']}", {"title": "实现排班台核心接口", "status": "in_progress"}
        )
        self.assertEqual(status, 200)
        self.assertTrue(p_res["task"]["is_user_edited"])
        self.assertEqual(p_res["task"]["status"], "in_progress")

        # Create HTML report linked to task
        status, _, r_res = self._json(
            "POST",
            "/api/reports",
            {
                "date": "2026-12-14",
                "project_id": "tk-schedule",
                "task_id": task["id"],
                "title": "压测报告",
                "format": "html",
                "content": "<html><body><h1>Report</h1><script>alert(1)</script></body></html>",
            },
        )
        self.assertEqual(status, 201)
        rid = r_res["report"]["id"]

        # Raw HTML serves strict CSP sandbox header
        status, hdrs, raw_body = self._request("GET", f"/api/reports/{rid}/raw")
        self.assertEqual(status, 200)
        self.assertIn("text/html", hdrs.get("Content-Type", ""))
        csp = hdrs.get("Content-Security-Policy", "")
        self.assertIn("default-src 'none'", csp)
        self.assertIn("frame-ancestors 'self'", csp)
        self.assertIn(b"<h1>Report</h1>", raw_body)

        # List reports shows task_title and snippet without script tag text
        status, _, rlist = self._json("GET", "/api/reports?project_id=tk-schedule")
        self.assertEqual(status, 200)
        self.assertEqual(len(rlist["reports"]), 1)
        self.assertEqual(rlist["reports"][0]["task_title"], "实现排班台核心接口")
        self.assertNotIn("alert(1)", rlist["reports"][0]["snippet"])

        # Hard delete manual task (no external_key) leaves report with task_id=None
        status, _, _ = self._json("DELETE", f"/api/tasks/{task['id']}?delete_reports=0")
        self.assertEqual(status, 200)
        status, _, r_after = self._json("GET", f"/api/reports/{rid}")
        self.assertEqual(status, 200)
        self.assertIsNone(r_after["report"]["task_id"])

    def test_ingest_idempotency_edit_protection_and_tombstone(self):
        payload = {
            "mode": "daily_final",
            "target_dates": ["2026-12-14"],
            "run_ai_refine": False,
            "tasks": [
                {
                    "external_key": "ext-task-1",
                    "date": "2026-12-14",
                    "start_time": "09:00",
                    "end_time": "10:30",
                    "project_id": "andsee",
                    "source": "antigravity",
                    "title": "初始任务1",
                    "outcome": "初版结果",
                },
                {
                    "external_key": "ext-task-2",
                    "date": "2026-12-14",
                    "start_time": "11:00",
                    "end_time": "12:00",
                    "project_id": "ngs-proxy",
                    "source": "codex",
                    "title": "初始任务2",
                },
            ],
            "reports": [
                {
                    "external_key": "ext-rep-1",
                    "task_external_key": "ext-task-1",
                    "date": "2026-12-14",
                    "project_id": "andsee",
                    "title": "关联Markdown报告",
                    "format": "markdown",
                    "content": "# 详情\n\n完成排查。",
                }
            ],
        }
        status, _, res1 = self._json("POST", "/api/ingest", payload)
        self.assertEqual(status, 200)
        self.assertEqual(res1["tasks_upserted"], 2)
        self.assertEqual(res1["reports_upserted"], 1)
        self.assertGreaterEqual(res1["run_id"], 1)

        # Verify task_external_key resolved to task_id
        _, _, detail = self._json("GET", "/api/days/2026-12-14")
        t1 = next(t for t in detail["tasks"] if t["external_key"] == "ext-task-1")
        t2 = next(t for t in detail["tasks"] if t["external_key"] == "ext-task-2")
        self.assertEqual(len(t1["reports"]), 1)
        self.assertEqual(t1["reports"][0]["title"], "关联Markdown报告")
        self.assertFalse(detail["day"]["is_edited"])

        # User edits t1 and daily report, and deletes t2 (soft tombstone)
        self._json("PATCH", f"/api/tasks/{t1['id']}", {"title": "用户手动修订标题"})
        self._json("DELETE", f"/api/tasks/{t2['id']}")
        self._json(
            "PUT",
            "/api/days/2026-12-14",
            {"title": "用户锁定日报", "overview": "人工总结内容"},
        )

        # Re-ingest same keys with modified titles -> t1 & t2 MUST be skipped, daily report MUST remain edited!
        payload["tasks"][0]["title"] = "覆盖尝试1"
        payload["tasks"][1]["title"] = "复活尝试2"
        status, _, res2 = self._json("POST", "/api/ingest", payload)
        self.assertEqual(status, 200)
        self.assertEqual(res2["tasks_upserted"], 0)
        self.assertEqual(res2["tasks_skipped"], 2)

        _, _, detail2 = self._json("GET", "/api/days/2026-12-14")
        self.assertEqual(len(detail2["tasks"]), 1)
        self.assertEqual(detail2["tasks"][0]["title"], "用户手动修订标题")
        self.assertEqual(detail2["day"]["title"], "用户锁定日报")
        self.assertTrue(detail2["day"]["is_edited"])

        # Regenerate daily report resets is_edited=0
        status, _, regen = self._json("POST", "/api/days/2026-12-14/regenerate")
        self.assertEqual(status, 200)
        self.assertFalse(regen["ai_refined"])
        self.assertFalse(regen["day"]["is_edited"])

        # Delete day with_tasks=1 soft-deletes tasks & reports on that day
        status, _, del_day = self._json("DELETE", "/api/days/2026-12-14?with_tasks=1")
        self.assertEqual(status, 200)
        self.assertEqual(del_day["deleted_tasks"], 1)
        self.assertEqual(del_day["deleted_reports"], 1)

    def test_microlog_calendar_and_exports(self):
        status, _, mres = self._json(
            "POST",
            "/api/microlog",
            {
                "date": "2026-12-10",
                "start_time": "14:00",
                "end_time": "15:30",
                "project_id": "case",
                "title": "复刻案例拆解",
                "outcome": "完成脚本验证",
                "report": {
                    "title": "Case 实验记录",
                    "format": "markdown",
                    "content": "## 实验结论\n验证成功",
                },
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(mres["ok"])
        self.assertIsNotNone(mres["report"])

        # Calendar aggregation
        status, _, cal = self._json("GET", "/api/calendar?month=2026-12")
        self.assertEqual(status, 200)
        self.assertEqual(cal["stats"]["total_tasks"], 1)
        self.assertEqual(cal["stats"]["total_minutes"], 90)
        self.assertEqual(cal["stats"]["active_days"], 1)
        self.assertIn("case", cal["stats"]["by_project"])

        # Days list search (percent-encoded UTF-8 query)
        q_encoded = urllib.parse.quote("复刻")
        status, _, days_res = self._json("GET", f"/api/days?from=2026-12-01&to=2026-12-31&q={q_encoded}")
        self.assertEqual(status, 200)
        self.assertEqual(len(days_res["days"]), 1)

        # Raw markdown report Content-Type check
        rep_id = mres["report"]["id"]
        status, r_hdrs, r_raw = self._request("GET", f"/api/reports/{rep_id}/raw")
        self.assertEqual(status, 200)
        self.assertIn("text/markdown", r_hdrs.get("Content-Type", ""))
        self.assertIn("验证成功", r_raw.decode("utf-8"))

        # Export ai_md, human_md, json, envelope=1
        status, hdrs, raw = self._request(
            "GET", "/api/export?from=2026-12-01&to=2026-12-31&format=ai_md"
        )
        self.assertEqual(status, 200)
        self.assertIn("text/markdown", hdrs.get("Content-Type", ""))
        self.assertIn("14:00–15:30", raw.decode("utf-8"))

        status, _, env = self._json(
            "GET", "/api/export?from=2026-12-01&to=2026-12-31&format=human_md&envelope=1"
        )
        self.assertEqual(status, 200)
        self.assertEqual(env["format"], "human_md")
        self.assertIn("复刻案例拆解", env["content"])

        status, _, jbundle = self._json(
            "GET", "/api/export?from=2026-12-01&to=2026-12-31&format=json"
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(jbundle["tasks"]), 1)
        self.assertEqual(len(jbundle["reports"]), 1)

        # Monthly summary deterministic fallback
        status, _, ms = self._json(
            "POST",
            "/api/ai/monthly-summary",
            {"from": "2026-12-01", "to": "2026-12-31", "style": "okr"},
        )
        self.assertEqual(status, 200)
        self.assertFalse(ms["ai_refined"])
        self.assertIn("复刻案例拆解", ms["markdown"])

    def test_llm_integration_and_fallback_models(self):
        state = _MockLLMState()
        state.mode = "fail_first"
        llm_srv, llm_thread = _start_mock_llm_server(state)
        try:
            llm_port = llm_srv.server_address[1]
            key_file = self.root / "llm_key.txt"
            key_file.write_text("llm-secret-key\n", encoding="utf-8")

            self.config.llm_url = f"http://127.0.0.1:{llm_port}/v1/chat/completions"
            self.config.llm_key_file = str(key_file)
            self.config.llm_model_raw = "bad-model, good-model"

            status, _, res = self._json(
                "POST",
                "/api/ingest",
                {
                    "mode": "daily_final",
                    "target_dates": ["2026-12-14"],
                    "run_ai_refine": True,
                    "tasks": [
                        {
                            "external_key": "raw-1",
                            "date": "2026-12-14",
                            "start_time": "09:00",
                            "end_time": "11:00",
                            "project_id": "tk-schedule",
                            "source": "codex",
                            "title": "raw verbose session log about fixing endpoints",
                            "needs_refine": True,
                        }
                    ],
                    "reports": [],
                },
            )
            self.assertEqual(status, 200)
            self.assertEqual(res["ai_refined_days"], ["2026-12-14"])

            _, _, day_detail = self._json("GET", "/api/days/2026-12-14")
            self.assertTrue(day_detail["tasks"][0]["title"].startswith("精炼："))
            self.assertEqual(day_detail["day"]["title"], "2026-12-14 AI 精炼日报")

            # Monthly summary via LLM
            status, _, ms = self._json(
                "POST",
                "/api/ai/monthly-summary",
                {"from": "2026-12-01", "to": "2026-12-31", "style": "executive"},
            )
            self.assertEqual(status, 200)
            self.assertTrue(ms["ai_refined"])
            self.assertIn("AI 月度复盘", ms["markdown"])
            self.assertTrue(any(c["auth"] == "Bearer llm-secret-key" for c in state.calls))
        finally:
            llm_srv.shutdown()
            llm_srv.server_close()
            llm_thread.join(timeout=2)

    def test_auth_prefix_static_and_body_limit(self):
        # Loopback works without token + /worklog prefix works
        status, html_hdrs, html = self._request("GET", "/worklog")
        self.assertEqual(status, 200)
        self.assertIn(b"Worklog UI", html)
        self.assertEqual(html_hdrs.get("Cache-Control"), "no-store")

        status, js_hdrs, js = self._request("GET", "/worklog/assets/app.js")
        self.assertEqual(status, 200)
        self.assertIn(b"console.log", js)
        self.assertEqual(js_hdrs.get("Cache-Control"), "private, max-age=3600")
        etag = js_hdrs.get("ETag", "")
        self.assertTrue(etag.startswith('W/"'))

        status, not_mod_hdrs, not_mod_body = self._request(
            "GET",
            "/worklog/assets/app.js",
            headers={"If-None-Match": etag},
        )
        self.assertEqual(status, 304)
        self.assertEqual(not_mod_body, b"")
        self.assertEqual(not_mod_hdrs.get("ETag"), etag)

        status, _, h_loop = self._json("GET", "/worklog/health")
        self.assertEqual(status, 200)
        self.assertEqual(h_loop["service"], "worklog-studio")
        self.assertTrue(h_loop["db_ok"])

        # Path traversal blocked
        status, _, _ = self._request("GET", "/assets/../api_token.txt")
        self.assertEqual(status, 404)

        # Oversized body -> 413
        big_payload = b'{"x":"' + (b"a" * (70 * 1024)) + b'"}'
        status, _, _ = self._request(
            "POST",
            "/api/projects",
            body=big_payload,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 413)

        # Simulate non-loopback client
        with mock.patch.object(server_mod, "is_loopback_address", return_value=False):
            # Health returns minimal response without token
            status, _, h_anon = self._json("GET", "/health")
            self.assertEqual(status, 200)
            self.assertEqual(h_anon, {"ok": True})

            # API & UI reject without token
            status, _, _ = self._json("GET", "/api/projects")
            self.assertEqual(status, 401)
            status, _, _ = self._json("GET", "/")
            self.assertEqual(status, 401)

            # Wrong token rejected
            status, _, _ = self._json(
                "GET", "/api/projects", headers={"Authorization": "Bearer wrong"}
            )
            self.assertEqual(status, 401)

            # Valid token succeeds
            status, _, ok_res = self._json(
                "GET",
                "/worklog/api/projects",
                headers={"Authorization": "Bearer test-secret-token-123"},
            )
            self.assertEqual(status, 200)
            self.assertGreaterEqual(len(ok_res["projects"]), 5)

    def test_cleanup_and_sync_status(self):
        # Populate old cache file, fresh cache file, old backup file, and >5 sync_runs
        old_cache = self.config.cache_dir / "stale.tmp"
        old_cache.write_bytes(b"0" * 1024)
        old_ts = time.time() - (48 * 3600)
        os.utime(old_cache, (old_ts, old_ts))

        fresh_cache = self.config.cache_dir / "fresh.tmp"
        fresh_cache.write_bytes(b"1" * 100)

        old_backup = self.config.backups_dir / "worklog-20200101-000000.db"
        old_backup.write_bytes(b"2" * 2048)
        old_b_ts = time.time() - (20 * 86400)
        os.utime(old_backup, (old_b_ts, old_b_ts))

        for i in range(8):
            self.db.record_sync_run(
                mode="manual",
                target_dates=["2026-12-14"],
                tasks_upserted=i,
                reports_upserted=0,
                ai_refined=0,
            )

        status, _, clean_res = self._json("POST", "/api/maintenance/cleanup")
        self.assertEqual(status, 200)
        self.assertTrue(clean_res["ok"])
        self.assertFalse(old_cache.exists())
        self.assertTrue(fresh_cache.exists())
        self.assertFalse(old_backup.exists())
        self.assertEqual(clean_res["removed_files"], 2)
        self.assertEqual(clean_res["freed_bytes"], 3072)
        self.assertEqual(clean_res["pruned_runs"], 3)
        self.assertTrue((self.config.cache_dir / LAST_CLEANUP_FILENAME).is_file())
        self.assertIsNotNone(clean_res["backup_created"])

        # Calling run_cleanup directly doesn't break last_cleanup.json
        summary2 = run_cleanup(self.config, db=self.db)
        self.assertTrue(summary2["ok"])

        status, _, sync_status = self._json("GET", "/api/sync-status")
        self.assertEqual(status, 200)
        self.assertEqual(len(sync_status["runs"]), 5)
        self.assertIn("db_bytes", sync_status["storage"])
        self.assertIsNotNone(sync_status["last_cleanup"])

    def test_todo_status_zero_duration_and_schema_migration(self):
        # Empty start/end allowed for todo, rejected for done
        status, _, _ = self._json(
            "POST",
            "/api/tasks",
            {
                "date": "2026-12-14",
                "start_time": "",
                "end_time": "",
                "project_id": "tk-schedule",
                "status": "done",
                "title": "Should fail without time",
            },
        )
        self.assertEqual(status, 400)

        status, _, todo1 = self._json(
            "POST",
            "/api/tasks",
            {
                "date": "2026-12-14",
                "start_time": "",
                "end_time": "",
                "project_id": "tk-schedule",
                "status": "todo",
                "title": "待办事项无时段",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(todo1["task"]["duration_minutes"], 0)
        self.assertEqual(todo1["task"]["status"], "todo")

        # Even if a todo task carries start/end times, duration_minutes must remain 0
        status, _, todo2 = self._json(
            "POST",
            "/api/tasks",
            {
                "date": "2026-12-14",
                "start_time": "09:00",
                "end_time": "12:00",
                "project_id": "tk-schedule",
                "status": "todo",
                "title": "待办事项带预估时段",
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(todo2["task"]["duration_minutes"], 0)

        # Add a 60m done task and confirm total_minutes stays 60 across all stats
        self._json(
            "POST",
            "/api/tasks",
            {
                "date": "2026-12-14",
                "start_time": "14:00",
                "end_time": "15:00",
                "project_id": "tk-schedule",
                "status": "done",
                "title": "实际执行任务",
            },
        )

        status, _, todo_micro = self._json(
            "POST",
            "/api/microlog",
            {
                "date": "2026-12-14",
                "start_time": "",
                "end_time": "",
                "project_id": "tk-schedule",
                "status": "todo",
                "title": "Microlog todo 任务",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(todo_micro["task"]["status"], "todo")
        self.assertEqual(todo_micro["task"]["start_time"], "")
        self.assertEqual(todo_micro["task"]["end_time"], "")
        self.assertEqual(todo_micro["task"]["duration_minutes"], 0)

        _, _, detail = self._json("GET", "/api/days/2026-12-14")
        self.assertEqual(detail["stats"]["todo_tasks"], 3)
        self.assertEqual(detail["stats"]["done_tasks"], 1)
        self.assertEqual(detail["stats"]["total_minutes"], 60)

        _, _, cal = self._json("GET", "/api/calendar?month=2026-12")
        self.assertEqual(cal["stats"]["todo_tasks"], 3)
        self.assertEqual(cal["stats"]["total_minutes"], 60)
        self.assertEqual(cal["days"][0]["todo_count"], 3)

        _, _, days = self._json("GET", "/api/days?from=2026-12-01&to=2026-12-31")
        self.assertEqual(days["days"][0]["todo_count"], 3)
        self.assertEqual(days["days"][0]["total_minutes"], 60)

        _, _, projs = self._json("GET", "/api/projects")
        tk_proj = next(p for p in projs["projects"] if p["id"] == "tk-schedule")
        self.assertEqual(tk_proj["stats"]["todo_tasks"], 3)
        self.assertEqual(tk_proj["stats"]["total_minutes"], 60)

        content, _, _, exp_stats = export_worklog(
            self.db, date_from="2026-12-01", date_to="2026-12-31", fmt="ai_md"
        )
        self.assertEqual(exp_stats["todo_tasks"], 3)
        self.assertEqual(exp_stats["total_minutes"], 60)
        self.assertIn("📌", content)

        # Safe migration test on legacy tasks table without auto_closed_* columns
        import sqlite3

        legacy_db_path = self.root / "legacy.db"
        conn = sqlite3.connect(legacy_db_path)
        conn.execute(
            """
            CREATE TABLE tasks (
                id TEXT PRIMARY KEY, date TEXT NOT NULL, start_time TEXT NOT NULL,
                end_time TEXT NOT NULL, project_id TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'manual',
                category TEXT NOT NULL DEFAULT 'feature', status TEXT NOT NULL DEFAULT 'done',
                title TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '', outcome TEXT NOT NULL DEFAULT '',
                tags TEXT NOT NULL DEFAULT '[]', external_key TEXT UNIQUE,
                is_user_edited INTEGER NOT NULL DEFAULT 0, is_deleted INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
        conn.close()
        migrated_db = WorklogDB(legacy_db_path)
        try:
            cols = {
                r["name"]
                for r in migrated_db._get_conn().execute("PRAGMA table_info(tasks)").fetchall()
            }
            self.assertIn("auto_closed_date", cols)
            self.assertIn("auto_closed_reason", cols)
        finally:
            migrated_db.close()

    def test_open_tasks_endpoint_grouping_age_and_filters(self):
        self._json(
            "POST",
            "/api/tasks",
            {
                "date": "2026-12-10",
                "start_time": "10:00",
                "end_time": "11:00",
                "project_id": "ngs-proxy",
                "source": "codex",
                "status": "blocked",
                "title": "网关证书同步卡住",
            },
        )
        self._json(
            "POST",
            "/api/tasks",
            {
                "date": "2026-12-12",
                "start_time": "15:00",
                "end_time": "16:00",
                "project_id": "tk-schedule",
                "source": "antigravity",
                "status": "in_progress",
                "title": "排班导出优化进行中",
            },
        )
        self._json(
            "POST",
            "/api/tasks",
            {
                "date": "2026-12-13",
                "start_time": "",
                "end_time": "",
                "project_id": "andsee",
                "source": "manual",
                "status": "todo",
                "title": "补充前端单元测试",
            },
        )
        self._json(
            "POST",
            "/api/tasks",
            {
                "date": "2026-12-14",
                "start_time": "09:00",
                "end_time": "10:00",
                "project_id": "tk-schedule",
                "source": "manual",
                "status": "done",
                "title": "当日已完成任务",
            },
        )

        status, _, data = self._json("GET", "/api/open-tasks?today=2026-12-14")
        self.assertEqual(status, 200)
        self.assertEqual(data["summary"]["total_open"], 3)
        self.assertEqual(data["summary"]["blocked_count"], 1)
        self.assertEqual(data["summary"]["in_progress_count"], 1)
        self.assertEqual(data["summary"]["todo_count"], 1)
        self.assertEqual(data["summary"]["latest_day"], "2026-12-14")
        self.assertEqual(data["summary"]["today_stats"]["done"], 1)
        self.assertEqual(data["summary"]["today_stats"]["total_minutes"], 60)

        self.assertEqual([t["status"] for t in data["tasks"]], ["blocked", "in_progress", "todo"])
        self.assertEqual(data["groups"]["blocked"][0]["age_days"], 4)
        self.assertEqual(data["groups"]["in_progress"][0]["age_days"], 2)
        self.assertEqual(data["groups"]["todo"][0]["age_days"], 1)
        self.assertEqual(data["groups"]["blocked"][0]["project_name"], "NGSProxy")

        # Filter by status & search still preserves global summary counts
        q_enc = urllib.parse.quote("证书")
        status, _, filtered = self._json(
            "GET", f"/api/open-tasks?today=2026-12-14&status=blocked&q={q_enc}"
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(filtered["tasks"]), 1)
        self.assertEqual(len(filtered["groups"]["in_progress"]), 0)
        self.assertEqual(filtered["summary"]["total_open"], 3)

    def test_ingest_calibration_auto_reconcile_and_undo(self):
        state = _MockLLMState()
        llm_srv, llm_thread = _start_mock_llm_server(state)
        try:
            llm_port = llm_srv.server_address[1]
            key_file = self.root / "llm_key_rec.txt"
            key_file.write_text("llm-secret-key\n", encoding="utf-8")
            self.config.llm_url = f"http://127.0.0.1:{llm_port}/v1/chat/completions"
            self.config.llm_key_file = str(key_file)
            self.config.llm_model_raw = "good-model"

            # Create an earlier open task on 2026-12-12
            _, _, old_wip = self._json(
                "POST",
                "/api/tasks",
                {
                    "date": "2026-12-12",
                    "start_time": "16:00",
                    "end_time": "17:00",
                    "project_id": "tk-schedule",
                    "status": "in_progress",
                    "title": "修复排班导出接口超时问题",
                    "outcome": "已定位超时原因，待提交上线",
                },
            )
            old_wip_id = old_wip["task"]["id"]

            # Create an older todo task on 2026-12-11
            _, _, old_todo = self._json(
                "POST",
                "/api/tasks",
                {
                    "date": "2026-12-11",
                    "start_time": "",
                    "end_time": "",
                    "project_id": "tk-schedule",
                    "status": "todo",
                    "title": "验证排班导出超时修复方案",
                },
            )
            old_todo_id = old_todo["task"]["id"]

            # Ingest on 2026-12-14:
            # - Task has false status='blocked' from raw text, but outcome says 已修复并测试通过 -> calibrated to 'done'!
            # - Done task triggers auto-reconciliation closing earlier matching open tasks!
            status, _, ingest_res = self._json(
                "POST",
                "/api/ingest",
                {
                    "mode": "daily_final",
                    "target_dates": ["2026-12-14"],
                    "run_ai_refine": True,
                    "tasks": [
                        {
                            "external_key": "raw-fix-timeout",
                            "date": "2026-12-14",
                            "start_time": "10:00",
                            "end_time": "11:00",
                            "project_id": "tk-schedule",
                            "source": "codex",
                            "status": "blocked",
                            "title": "修复排班导出接口超时问题并上线",
                            "outcome": "根因是查询卡顿阻塞，现已修复并测试通过",
                            "needs_refine": True,
                        }
                    ],
                    "reports": [],
                },
            )
            self.assertEqual(status, 200)
            self.assertEqual(ingest_res["auto_closed_count"], 2)

            # Verify false blocked -> done calibration
            _, _, day14 = self._json("GET", "/api/days/2026-12-14")
            self.assertEqual(day14["tasks"][0]["status"], "done")

            # Verify open tasks are now auto-closed & appear in recently_auto_closed
            _, _, open_after = self._json("GET", "/api/open-tasks?today=2026-12-14")
            self.assertEqual(open_after["summary"]["total_open"], 0)
            closed_ids = {t["id"] for t in open_after["summary"]["recently_auto_closed"]}
            self.assertIn(old_wip_id, closed_ids)
            self.assertIn(old_todo_id, closed_ids)

            closed_wip = next(
                t for t in open_after["summary"]["recently_auto_closed"] if t["id"] == old_wip_id
            )
            self.assertEqual(closed_wip["auto_closed_date"], "2026-12-14")
            self.assertIn("联动闭环", closed_wip["tags"])
            self.assertIn("[于 2026-12-14 联动闭环]", closed_wip["outcome"])
            self.assertFalse(closed_wip["is_user_edited"])

            # User undoes auto-close on old_wip_id via PATCH -> clears auto_closed_* and strips tag
            status, _, undo_res = self._json(
                "PATCH", f"/api/tasks/{old_wip_id}", {"status": "in_progress"}
            )
            self.assertEqual(status, 200)
            self.assertEqual(undo_res["task"]["status"], "in_progress")
            self.assertEqual(undo_res["task"]["auto_closed_date"], "")
            self.assertEqual(undo_res["task"]["auto_closed_reason"], "")
            self.assertNotIn("联动闭环", undo_res["task"]["tags"])
            self.assertTrue(undo_res["task"]["is_user_edited"])

            # Standalone reconcile skips the task user manually reopened on target_date
            status, _, rec_res = self._json(
                "POST",
                "/api/open-tasks/reconcile",
                {"target_date": "2026-12-14", "lookback_days": 14},
            )
            self.assertEqual(status, 200)
            self.assertEqual(rec_res["closed_count"], 0)

            # Reconcile on an unedited todo task closes it via POST /api/open-tasks/reconcile
            _, _, fresh_todo = self._json(
                "POST",
                "/api/tasks",
                {
                    "date": "2026-12-13",
                    "start_time": "",
                    "end_time": "",
                    "project_id": "tk-schedule",
                    "status": "todo",
                    "title": "复测排班超时修复",
                },
            )
            status, _, rec_res2 = self._json(
                "POST",
                "/api/open-tasks/reconcile",
                {"target_date": "2026-12-14", "lookback_days": 14},
            )
            self.assertEqual(status, 200)
            self.assertEqual(rec_res2["closed_count"], 1)
            self.assertEqual(rec_res2["closed"][0]["id"], fresh_todo["task"]["id"])
        finally:
            llm_srv.shutdown()
            llm_srv.server_close()
            llm_thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()

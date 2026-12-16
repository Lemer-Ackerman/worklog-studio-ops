"""Unit tests for Worklog Studio Mac collector."""

from __future__ import annotations

import json
import os
import plistlib
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from collector.classifier import classify_category, classify_project, resolve_project_id
from collector.install_launchd import build_agent_specs, install_cli_wrapper, write_plists
from collector.parsers import detect_task_status
from collector.parsers.agy_parser import parse_agy_date
from collector.parsers.codex_parser import parse_codex_date
from collector.parsers.microlog_parser import append_microlog, parse_microlog_date
from collector.sanitizer import sanitize_and_clean, sanitize_text
from collector.sync_client import (
    cleanup_local_cache,
    flush_pending_queue,
    load_pending_queue,
    merge_tracks,
    push_or_queue,
)
from collector.worklog_cli import main as cli_main


class TestSanitizer(unittest.TestCase):
    def test_redacts_secrets_and_preserves_clean_text(self) -> None:
        raw = (
            "在 lemer-server01 上排查问题：\n"
            "- 代理账号 1.2.3.4:7183:alice:secretpass123 和 socks5://bob:pw99@5.6.7.8:1080\n"
            "- OpenAI key sk-abc123def456ghi789\n"
            "- GitHub token ghp_1234567890abcdef123456\n"
            "- Google key AIzaSyD1234567890abcdef1234567890\n"
            "- Header Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.abc\n"
            "- DB password=my_super_secret_pw\n"
            "-----BEGIN RSA PRIVATE KEY-----\nMIIEpAIBAAKCAQEA\n-----END RSA PRIVATE KEY-----\n"
            "## 修复结果\n已完成 TK发布排班台 调度模块优化。"
        )
        cleaned = sanitize_text(raw)
        self.assertIn("[REDACTED_PROXY]", cleaned)
        self.assertNotIn("alice:secretpass123", cleaned)
        self.assertNotIn("bob:pw99", cleaned)
        self.assertIn("[REDACTED_KEY]", cleaned)
        self.assertNotIn("sk-abc123def456ghi789", cleaned)
        self.assertNotIn("ghp_1234567890abcdef123456", cleaned)
        self.assertNotIn("AIzaSyD1234567890abcdef1234567890", cleaned)
        self.assertIn("Bearer [REDACTED_TOKEN]", cleaned)
        self.assertIn("password=[REDACTED]", cleaned)
        self.assertIn("[REDACTED_PRIVATE_KEY]", cleaned)
        self.assertIn("lemer-server01", cleaned)
        self.assertIn("## 修复结果\n已完成 TK发布排班台 调度模块优化。", cleaned)

    def test_strips_wrappers_and_extracts_heartbeat(self) -> None:
        raw = (
            '<in-app-browser-context source="ambient">ignored</in-app-browser-context>\n'
            "<heartbeat>\n<message>检查 linktree 门户服务并记录状态</message>\n</heartbeat>\n"
            "# Files mentioned by the user:\n- /tmp/foo.py\n"
        )
        cleaned = sanitize_and_clean(raw)
        self.assertEqual(cleaned, "检查 linktree 门户服务并记录状态")


class TestClassifier(unittest.TestCase):
    def test_all_five_projects_and_special_rules(self) -> None:
        self.assertEqual(
            classify_project("/Users/dev/Documents/Project/TK发布排班台", "排班优化", ""),
            "tk-schedule",
        )
        self.assertEqual(
            classify_project("/Users/dev/Documents/Work", "TK发布排版台字段校验", ""),
            "tk-schedule",
        )
        self.assertEqual(
            classify_project("/Users/dev/Documents/Project/andsee", "素材列表页重构", ""),
            "andsee",
        )
        self.assertEqual(
            classify_project("/Users/dev/Documents/Project/office-proxy", "sing-box 配置", ""),
            "ngs-proxy",
        )
        self.assertEqual(
            classify_project("", "NGSProxy 网关 ngs2 零停机发布", ""),
            "ngs-proxy",
        )
        self.assertEqual(
            classify_project("/Users/dev/Documents/Project/shortdrama-retakes", "短剧复刻拆解", ""),
            "case",
        )
        # VPN + QR code provisioning in chat -> misc (not ngs-proxy!)
        self.assertEqual(
            classify_project("", "飞书群发一下员工VPN二维码和账号", "开通账号并发送二维码"),
            "misc",
        )
        # Custom server keyword overrides
        self.assertEqual(
            classify_project(
                "",
                "apollo 引擎联调",
                "",
                custom_keywords={"andsee": ["andsee", "apollo"]},
            ),
            "andsee",
        )
        self.assertEqual(resolve_project_id("TK发布排版台"), "tk-schedule")
        self.assertEqual(resolve_project_id("杂项"), "misc")
        self.assertEqual(classify_category("修复 502 报错", ""), "bugfix")
        self.assertEqual(classify_category("新增月报导出接口", ""), "feature")


class TestCodexParser(unittest.TestCase):
    def test_clustering_subagents_and_heartbeat(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            codex_dir = Path(tmp)
            state_db = codex_dir / "state_5.sqlite"
            hist_db = codex_dir / "thread_history_1.sqlite"

            s_conn = sqlite3.connect(state_db)
            s_conn.execute(
                "CREATE TABLE threads (id TEXT PRIMARY KEY, rollout_path TEXT, created_at INTEGER, "
                "updated_at INTEGER, source TEXT, model_provider TEXT, cwd TEXT, title TEXT, "
                "first_user_message TEXT, attached_thread_parent_id TEXT)"
            )
            s_conn.execute(
                "CREATE TABLE thread_spawn_edges (parent_thread_id TEXT, child_thread_id TEXT PRIMARY KEY, status TEXT)"
            )

            # Asia/Shanghai (UTC+8): 2026-12-14 09:00 -> UTC 2026-12-14 01:00
            t0 = int(datetime(2026, 12, 14, 1, 0, 0, tzinfo=timezone.utc).timestamp())
            t1 = t0 + 20 * 60   # 09:20 (+20 min, same block)
            t2 = t0 + 120 * 60  # 11:00 (+100 min gap, new block!)
            hb = t0 + 180 * 60  # 12:00

            s_conn.execute(
                "INSERT INTO threads VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t-main", "", t0, t2 + 300, "vscode", "openai", "/Users/dev/Documents/Project/TK发布排班台", "优化排班导出", "", None),
            )
            s_conn.execute(
                "INSERT INTO threads VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t-child", "", t0, t0 + 60, "subagent", "openai", "/Users/dev/Documents/Project/TK发布排班台", "Child task", "", None),
            )
            s_conn.execute(
                "INSERT INTO threads VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t-hb", "", hb, hb, "exec", "openai", "/Users/dev/Documents/Work", "<heartbeat><message>linktree巡检</message></heartbeat>", "", None),
            )
            s_conn.execute("INSERT INTO thread_spawn_edges VALUES ('t-main', 't-child', 'completed')")
            s_conn.commit()
            s_conn.close()

            h_conn = sqlite3.connect(hist_db)
            h_conn.execute(
                "CREATE TABLE thread_turns (thread_id TEXT, turn_id TEXT, rollout_ordinal INTEGER, status TEXT, "
                "error_json TEXT, started_at INTEGER, completed_at INTEGER, duration_ms INTEGER, "
                "first_user_item_id TEXT, final_agent_item_id TEXT)"
            )
            h_conn.execute(
                "CREATE TABLE thread_items (thread_id TEXT, turn_id TEXT, item_id TEXT, rollout_ordinal INTEGER, "
                "created_at_ms INTEGER, item_json TEXT, item_type TEXT)"
            )

            # Main thread: turn 1 (09:00-09:05), turn 2 (09:20-09:30), turn 3 (11:00-11:10)
            turns_data = [
                ("t-main", "turn1", 1, "completed", None, t0, t0 + 300, 300000, "u1", "a1"),
                ("t-main", "turn2", 2, "completed", None, t1, t1 + 600, 600000, "u2", "a2"),
                ("t-main", "turn3", 3, "completed", None, t2, t2 + 600, 600000, "u3", "a3"),
                ("t-child", "turnc", 1, "completed", None, t0, t0 + 60, 60000, "uc", "ac"),
                # Heartbeat single instant turn with ms timestamp
                ("t-hb", "turnhb", 1, "completed", None, hb * 1000, hb * 1000, 0, "uhb", "ahb"),
            ]
            h_conn.executemany("INSERT INTO thread_turns VALUES (?,?,?,?,?,?,?,?,?,?)", turns_data)

            items_data = [
                ("t-main", "turn1", "u1", 1, t0 * 1000, json.dumps({"type": "userMessage", "content": [{"type": "text", "text": "## My request:\n修复排班导出"}]}), "userMessage"),
                ("t-main", "turn1", "a1", 2, (t0 + 300) * 1000, json.dumps({"type": "agentMessage", "text": "已定位导出逻辑。"}), "agentMessage"),
                ("t-main", "turn2", "u2", 3, t1 * 1000, json.dumps({"type": "userMessage", "content": [{"type": "text", "text": "顺便补单测"}]}), "userMessage"),
                ("t-main", "turn2", "a2", 4, (t1 + 600) * 1000, json.dumps({"type": "agentMessage", "text": "单测通过，令牌 sk-1234567890abcdef 已清理。"}), "agentMessage"),
                ("t-main", "turn3", "u3", 5, t2 * 1000, json.dumps({"type": "userMessage", "content": [{"type": "text", "text": "部署到测试环境"}]}), "userMessage"),
                ("t-main", "turn3", "a3", 6, (t2 + 600) * 1000, json.dumps({"type": "agentMessage", "text": "部署完成。"}), "agentMessage"),
                ("t-child", "turnc", "uc", 1, t0 * 1000, json.dumps({"type": "userMessage", "content": [{"type": "text", "text": "subagent"}]}), "userMessage"),
                ("t-child", "turnc", "ac", 2, (t0 + 60) * 1000, json.dumps({"type": "agentMessage", "text": "subagent done"}), "agentMessage"),
                ("t-hb", "turnhb", "uhb", 1, hb * 1000, json.dumps({"type": "userMessage", "content": [{"type": "text", "text": "<heartbeat><message>检查 linktree 页面</message></heartbeat>"}]}), "userMessage"),
                ("t-hb", "turnhb", "ahb", 2, hb * 1000, json.dumps({"type": "agentMessage", "text": "linktree 状态正常"}), "agentMessage"),
            ]
            h_conn.executemany("INSERT INTO thread_items VALUES (?,?,?,?,?,?,?)", items_data)
            h_conn.commit()
            h_conn.close()

            tasks, _reports = parse_codex_date("2026-12-14", codex_dir=codex_dir)
            keys = [t["external_key"] for t in tasks]
            self.assertEqual(len(tasks), 3)
            self.assertNotIn("codex:t-child:2026-12-14:0", keys)

            b0 = next(t for t in tasks if t["external_key"] == "codex:t-main:2026-12-14:0")
            self.assertEqual((b0["start_time"], b0["end_time"]), ("09:00", "09:30"))
            self.assertEqual(b0["project_id"], "tk-schedule")
            self.assertIn("[REDACTED_KEY]", b0["outcome"])
            self.assertNotIn("sk-1234567890abcdef", b0["outcome"])

            b1 = next(t for t in tasks if t["external_key"] == "codex:t-main:2026-12-14:1")
            self.assertEqual((b1["start_time"], b1["end_time"]), ("11:00", "11:10"))

            hb_task = next(t for t in tasks if t["external_key"] == "codex:t-hb:2026-12-14:0")
            self.assertEqual((hb_task["start_time"], hb_task["end_time"]), ("12:00", "12:05"))
            self.assertEqual(hb_task["project_id"], "misc")
            self.assertEqual(hb_task["category"], "ops")


class TestAgyParser(unittest.TestCase):
    def test_utc_to_shanghai_blocks_subagent_and_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            agy_dir = Path(tmp)
            db_path = agy_dir / "conversation_summaries.db"
            conn = sqlite3.connect(db_path)
            conn.execute(
                "CREATE TABLE conversation_summaries ("
                "conversation_id TEXT PRIMARY KEY, title TEXT, preview TEXT, step_count INTEGER, "
                "last_modified_time TEXT, workspace_uris TEXT, status TEXT, parent_conversation_id TEXT)"
            )
            conn.execute(
                "CREATE TABLE conversation_parents (conversation_id TEXT PRIMARY KEY, parent_id TEXT NOT NULL)"
            )
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?,?,?,?,?,?,?,?)",
                (
                    "conv-1",
                    "andsee 详情页调研",
                    "",
                    4,
                    "2026-12-14 08:00:00+00:00",
                    json.dumps(["file:///Users/dev/Documents/Project/andsee"]),
                    "CASCADE_RUN_STATUS_IDLE",
                    "",
                ),
            )
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?,?,?,?,?,?,?,?)",
                (
                    "conv-sub",
                    "Subagent",
                    "",
                    2,
                    "2026-12-14 08:00:00+00:00",
                    json.dumps(["file:///Users/dev/Documents/Project/andsee"]),
                    "CASCADE_RUN_STATUS_IDLE",
                    "conv-1",
                ),
            )
            conn.execute("INSERT INTO conversation_parents VALUES ('conv-sub', 'conv-1')")
            conn.commit()
            conn.close()

            # conv-1 transcript:
            # 2026-12-13T20:00:00Z -> 2026-12-14 04:00 Asia/Shanghai!
            # 2026-12-14T02:00:00Z -> 2026-12-14 10:00 Asia/Shanghai (>45m gap -> block 1!)
            conv_dir = agy_dir / "brain" / "conv-1"
            log_dir = conv_dir / ".system_generated" / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            lines = [
                {
                    "step_index": 0,
                    "source": "USER_EXPLICIT",
                    "type": "USER_INPUT",
                    "status": "DONE",
                    "created_at": "2026-12-13T20:00:00Z",
                    "content": "<USER_REQUEST>调研详情页方案</USER_REQUEST>",
                },
                {
                    "step_index": 1,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-12-13T20:10:00Z",
                    "content": {"response": "已完成初版方案对比。"},
                },
                {
                    "step_index": 2,
                    "source": "USER_EXPLICIT",
                    "type": "USER_INPUT",
                    "status": "DONE",
                    "created_at": "2026-12-14T02:00:00Z",
                    "content": "<USER_REQUEST>输出审计报告</USER_REQUEST>",
                },
                {
                    "step_index": 3,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": "2026-12-14T02:30:00Z",
                    "content": "已输出详细审计报告。",
                },
            ]
            (log_dir / "transcript.jsonl").write_text(
                "\n".join(json.dumps(x) for x in lines) + "\n",
                encoding="utf-8",
            )

            # Subagent transcript (must be excluded)
            sub_log_dir = agy_dir / "brain" / "conv-sub" / ".system_generated" / "logs"
            sub_log_dir.mkdir(parents=True, exist_ok=True)
            (sub_log_dir / "transcript.jsonl").write_text(
                json.dumps(lines[0]) + "\n",
                encoding="utf-8",
            )

            # Artifacts in brain/conv-1/
            audit_md = conv_dir / "audit_report.md"
            audit_md.write_text("# Andsee 架构审计报告\n\n" + ("详细内容说明。" * 40), encoding="utf-8")
            tiny_task = conv_dir / "task.md"
            tiny_task.write_text("- [x] step 1\n", encoding="utf-8")
            meta_json = conv_dir / "audit_report.md.metadata.json"
            meta_json.write_text('{"summary": "meta"}', encoding="utf-8")

            # Set mtime on 2026-12-14 10:30 Asia/Shanghai
            mtime_ts = datetime(2026, 12, 14, 2, 30, 0, tzinfo=timezone.utc).timestamp()
            os.utime(audit_md, (mtime_ts, mtime_ts))
            os.utime(tiny_task, (mtime_ts, mtime_ts))

            tasks, reports = parse_agy_date("2026-12-14", agy_dir=agy_dir)
            self.assertEqual(len(tasks), 2)
            self.assertEqual(tasks[0]["external_key"], "agy:conv-1:2026-12-14:0")
            self.assertEqual((tasks[0]["start_time"], tasks[0]["end_time"]), ("04:00", "04:10"))
            self.assertEqual(tasks[0]["project_id"], "andsee")

            self.assertEqual(tasks[1]["external_key"], "agy:conv-1:2026-12-14:1")
            self.assertEqual((tasks[1]["start_time"], tasks[1]["end_time"]), ("10:00", "10:30"))

            self.assertEqual(len(reports), 1)
            self.assertEqual(reports[0]["external_key"], "agy-report:conv-1:audit_report.md")
            self.assertEqual(reports[0]["task_external_key"], "agy:conv-1:2026-12-14:1")
            self.assertEqual(reports[0]["title"], "Andsee 架构审计报告")


class TestSyncAndCleanup(unittest.TestCase):
    def test_track_a_b_dedup_merge(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            append_microlog(
                {
                    "date": "2026-12-14",
                    "start_time": "10:00",
                    "end_time": "10:40",
                    "project_id": "tk-schedule",
                    "source": "codex",
                    "category": "feature",
                    "status": "done",
                    "title": "Track A 精炼摘要：重构排班导出",
                    "summary": "详细语义摘要",
                    "outcome": "已交付",
                    "tags": ["codex"],
                    "external_key": "microlog:2026-12-14:tk-schedule:abc",
                },
                local_data_dir=data_dir,
            )
            a_tasks, a_reports = parse_microlog_date("2026-12-14", local_data_dir=data_dir)
            b_tasks = [
                {
                    "date": "2026-12-14",
                    "start_time": "10:15",
                    "end_time": "10:50",
                    "project_id": "tk-schedule",
                    "source": "codex",
                    "title": "raw codex block",
                    "external_key": "codex:t1:2026-12-14:0",
                },
                {
                    "date": "2026-12-14",
                    "start_time": "15:00",
                    "end_time": "15:30",
                    "project_id": "andsee",
                    "source": "antigravity",
                    "title": "non-overlapping task",
                    "external_key": "agy:c1:2026-12-14:0",
                },
            ]
            b_reports = [
                {
                    "date": "2026-12-14",
                    "project_id": "tk-schedule",
                    "task_external_key": "codex:t1:2026-12-14:0",
                    "title": "Export Spec",
                    "format": "markdown",
                    "content": "# Export Spec",
                    "external_key": "mentioned-report:123:spec.md",
                }
            ]
            merged_tasks, merged_reports = merge_tracks(a_tasks, a_reports, b_tasks, b_reports)
            self.assertEqual(len(merged_tasks), 2)
            ext_keys = [t["external_key"] for t in merged_tasks]
            self.assertIn("microlog:2026-12-14:tk-schedule:abc", ext_keys)
            self.assertIn("agy:c1:2026-12-14:0", ext_keys)
            self.assertNotIn("codex:t1:2026-12-14:0", ext_keys)
            self.assertEqual(
                merged_reports[0]["task_external_key"],
                "microlog:2026-12-14:tk-schedule:abc",
            )

    def test_offline_pending_queue_and_flush(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            cfg = {"server_url": "https://worklog.example.com", "api_token": "tok"}

            with mock.patch("collector.sync_client._api_request", side_effect=OSError("offline")):
                res1 = push_or_queue("/api/ingest", {"tasks": []}, cfg, local_data_dir=data_dir)
                self.assertFalse(res1["pushed"])
                self.assertTrue(res1["queued"])
                self.assertEqual(len(load_pending_queue(data_dir)), 1)

            with mock.patch("collector.sync_client._api_request", return_value={"ok": True}):
                res2 = flush_pending_queue(cfg, local_data_dir=data_dir)
                self.assertEqual(res2["flushed"], 1)
                self.assertEqual(res2["remaining"], 0)
                self.assertEqual(len(load_pending_queue(data_dir)), 0)

    def test_cleanup_preserves_pending_queue(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            (data_dir / "logs").mkdir(parents=True)
            (data_dir / "tmp").mkdir(parents=True)
            (data_dir / "micrologs").mkdir(parents=True)

            old_log = data_dir / "logs" / "old.log"
            old_log.write_text("old log", encoding="utf-8")
            new_log = data_dir / "logs" / "new.log"
            new_log.write_text("new log", encoding="utf-8")

            old_micro = data_dir / "micrologs" / "2026-11-01.jsonl"
            old_micro.write_text("{}\n", encoding="utf-8")
            new_micro = data_dir / "micrologs" / "2026-12-13.jsonl"
            new_micro.write_text("{}\n", encoding="utf-8")

            pq = data_dir / "pending_queue.json"
            pq.write_text('[{"endpoint":"/api/ingest"}]', encoding="utf-8")

            now_dt = datetime(2026, 12, 14, 12, 0, 0)
            old_ts = (now_dt - timedelta(days=20)).timestamp()
            new_ts = (now_dt - timedelta(days=1)).timestamp()
            os.utime(old_log, (old_ts, old_ts))
            os.utime(new_log, (new_ts, new_ts))
            os.utime(pq, (old_ts, old_ts))

            res = cleanup_local_cache(data_dir, retention_days=14, now_dt=now_dt)
            self.assertEqual(res["removed_files"], 2)
            self.assertFalse(old_log.exists())
            self.assertFalse(old_micro.exists())
            self.assertTrue(new_log.exists())
            self.assertTrue(new_micro.exists())
            self.assertTrue(pq.exists())


class TestCliAndLaunchd(unittest.TestCase):
    def test_cli_init_log_status_and_launchd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cfg_path = base / "config.json"
            data_dir = base / "data"
            rep_file = base / "note.md"
            rep_file.write_text("# Test Note\n\nContent line.", encoding="utf-8")

            rc = cli_main(
                [
                    "--config",
                    str(cfg_path),
                    "init-config",
                    "--server-url",
                    "https://worklog.example.com",
                    "--token",
                    "secret-test-token",
                    "--local-data-dir",
                    str(data_dir),
                ]
            )
            self.assertEqual(rc, 0)
            self.assertTrue(cfg_path.is_file())

            rc = cli_main(
                [
                    "--config",
                    str(cfg_path),
                    "log",
                    "--project",
                    "排班台",
                    "--title",
                    "调试定时任务",
                    "--date",
                    "2026-12-14",
                    "--start",
                    "14:00",
                    "--end",
                    "14:30",
                    "--report",
                    str(rep_file),
                    "--no-push",
                ]
            )
            self.assertEqual(rc, 0)
            tasks, reports = parse_microlog_date("2026-12-14", local_data_dir=data_dir)
            self.assertEqual(len(tasks), 1)
            self.assertEqual(tasks[0]["project_id"], "tk-schedule")
            self.assertEqual(len(reports), 1)
            self.assertEqual(reports[0]["title"], "Test Note")

            specs = build_agent_specs(repo_root=Path("/Users/dev/Documents/Project/worklog-studio"))
            self.assertEqual(len(specs), 3)
            plists = write_plists(specs, agents_dir=base / "LaunchAgents", logs_dir=base / "logs")
            self.assertEqual(len(plists), 3)
            with plists[1].open("rb") as fh:
                loaded_plist = plistlib.load(fh)
            self.assertEqual(loaded_plist["Label"], "com.lemer.worklog.daily")
            self.assertEqual(loaded_plist["StartCalendarInterval"], {"Hour": 21, "Minute": 0})
            self.assertIn("2", loaded_plist["ProgramArguments"])

            wrapper = install_cli_wrapper(
                repo_root=Path("/Users/dev/Documents/Project/worklog-studio"),
                bin_dir=base / "bin",
            )
            self.assertTrue(wrapper.is_file())

    def test_detect_task_status_tightened_and_cli_todo(self) -> None:
        # Solved bug mentioning 卡顿/阻塞 in explanation -> done
        self.assertEqual(
            detect_task_status(
                ["completed"],
                [
                    "此前接口出现卡顿和阻塞报错，现已修复并全部通过，已部署上线。",
                ],
            ),
            "done",
        )
        # Only checks final reply conclusion, ignoring earlier reply text
        self.assertEqual(
            detect_task_status(
                ["completed", "completed"],
                [
                    "当前卡住无法继续，需要确认日志。",
                    "权限已开通，问题已解决并验证通过。",
                ],
            ),
            "done",
        )
        # Explicit unresolved tail -> in_progress
        self.assertEqual(
            detect_task_status(
                ["completed"],
                ["已完成核心代码调整，但尚未部署，待复测。"],
            ),
            "in_progress",
        )
        # Explicit blocked tail -> blocked
        self.assertEqual(
            detect_task_status(
                ["completed"],
                ["已排查到鉴权问题，目前卡住无法继续，待确认配置。"],
            ),
            "blocked",
        )

        # CLI `worklog log --status todo` without start/end stores empty times
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cfg_path = base / "config.json"
            data_dir = base / "data"
            cli_main(
                [
                    "--config",
                    str(cfg_path),
                    "init-config",
                    "--local-data-dir",
                    str(data_dir),
                ]
            )
            rc = cli_main(
                [
                    "--config",
                    str(cfg_path),
                    "log",
                    "--project",
                    "排班台",
                    "--title",
                    "补全压测脚本",
                    "--status",
                    "todo",
                    "--date",
                    "2026-12-14",
                    "--no-push",
                ]
            )
            self.assertEqual(rc, 0)
            tasks, _ = parse_microlog_date("2026-12-14", local_data_dir=data_dir)
            self.assertEqual(len(tasks), 1)
            self.assertEqual(tasks[0]["status"], "todo")
            self.assertEqual(tasks[0]["start_time"], "")
            self.assertEqual(tasks[0]["end_time"], "")


if __name__ == "__main__":
    unittest.main()

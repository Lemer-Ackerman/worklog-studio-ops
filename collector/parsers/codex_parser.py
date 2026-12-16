"""Codex SQLite session & turn parser for Worklog Studio collector."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from collector.classifier import classify_category, classify_project
from collector.parsers import (
    DEFAULT_TZ_NAME,
    cluster_events,
    connect_sqlite_ro,
    detect_task_status,
    epoch_to_local,
    extract_mentioned_reports,
    format_time_range,
    get_tz,
    make_concise_title,
    summarize_block_texts,
)
from collector.sanitizer import sanitize_and_clean


def _extract_item_text(item_type: str, item_json_str: str) -> str:
    """Extract readable text from a Codex thread_items item_json payload."""
    if not item_json_str:
        return ""
    try:
        data = json.loads(item_json_str)
    except (ValueError, TypeError):
        return ""
    if not isinstance(data, dict):
        return ""

    if isinstance(data.get("text"), str) and data["text"].strip():
        return data["text"].strip()

    content = data.get("content")
    if isinstance(content, str) and content.strip():
        return content.strip()
    if isinstance(content, list):
        parts: List[str] = []
        for part in content:
            if isinstance(part, dict):
                txt = part.get("text")
                if isinstance(txt, str) and txt.strip():
                    parts.append(txt.strip())
            elif isinstance(part, str) and part.strip():
                parts.append(part.strip())
        return "\n".join(parts).strip()

    if item_type == "agentMessage" and isinstance(data.get("message"), str):
        return data["message"].strip()
    return ""


def _load_thread_metadata(
    state_conn,
    thread_ids: Sequence[str],
) -> Tuple[set, Dict[str, Dict[str, Any]]]:
    """Load subagent exclusions and thread metadata from state_5.sqlite."""
    excluded_ids: set = set()
    meta_by_id: Dict[str, Dict[str, Any]] = {}
    if state_conn is None or not thread_ids:
        return excluded_ids, meta_by_id

    try:
        for (child_id,) in state_conn.execute(
            "SELECT child_thread_id FROM thread_spawn_edges"
        ):
            if child_id:
                excluded_ids.add(child_id)
    except Exception:
        pass

    cols_info = [r[1] for r in state_conn.execute("PRAGMA table_info(threads)")]
    has_attached_parent = "attached_thread_parent_id" in cols_info
    has_first_user = "first_user_message" in cols_info

    select_cols = ["id", "cwd", "title", "source", "created_at", "updated_at"]
    if has_attached_parent:
        select_cols.append("attached_thread_parent_id")
    if has_first_user:
        select_cols.append("first_user_message")

    placeholders = ",".join("?" for _ in thread_ids)
    sql = f"SELECT {', '.join(select_cols)} FROM threads WHERE id IN ({placeholders})"
    for row in state_conn.execute(sql, list(thread_ids)):
        rec = dict(zip(select_cols, row))
        tid = rec["id"]
        if has_attached_parent and rec.get("attached_thread_parent_id"):
            excluded_ids.add(tid)
            continue
        meta_by_id[tid] = rec

    return excluded_ids, meta_by_id


def parse_codex_date(
    target_date: str,
    codex_dir: Path = Path.home() / ".codex",
    tz_name: str = DEFAULT_TZ_NAME,
    project_keywords: Optional[Dict[str, List[str]]] = None,
    allowed_report_roots: Optional[Sequence[Path]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Parse Codex turns for target_date (YYYY-MM-DD in tz_name) into tasks and reports."""
    tz = get_tz(tz_name)
    day_start = datetime.strptime(target_date, "%Y-%m-%d").replace(tzinfo=tz)
    day_end = day_start + timedelta(days=1)

    state_db = codex_dir / "state_5.sqlite"
    history_db = codex_dir / "thread_history_1.sqlite"

    history_conn = connect_sqlite_ro(history_db)
    if history_conn is None:
        return [], []
    state_conn = connect_sqlite_ro(state_db)

    tasks: List[Dict[str, Any]] = []
    reports: List[Dict[str, Any]] = []
    seen_report_paths: set = set()

    try:
        start_sec = int(day_start.timestamp()) - 60
        end_sec = int(day_end.timestamp()) + 60
        start_ms = start_sec * 1000
        end_ms = end_sec * 1000

        # Direct scan on thread_turns handles both threads in state_5 and newly active threads
        matched_rows = history_conn.execute(
            "SELECT DISTINCT thread_id FROM thread_turns "
            "WHERE (started_at >= ? AND started_at < ?) "
            "OR (started_at >= ? AND started_at < ?)",
            (start_sec, end_sec, start_ms, end_ms),
        ).fetchall()
        candidate_ids = [r[0] for r in matched_rows if r[0]]
        if not candidate_ids:
            return [], []

        excluded_ids, meta_by_id = _load_thread_metadata(state_conn, candidate_ids)

        for thread_id in candidate_ids:
            if thread_id in excluded_ids:
                continue
            meta = meta_by_id.get(thread_id, {})

            turns = history_conn.execute(
                "SELECT turn_id, rollout_ordinal, status, started_at, completed_at, "
                "duration_ms, first_user_item_id, final_agent_item_id "
                "FROM thread_turns WHERE thread_id = ? ORDER BY rollout_ordinal ASC",
                (thread_id,),
            ).fetchall()
            if not turns:
                continue

            # Fetch userMessage and agentMessage items for this thread once
            items_rows = history_conn.execute(
                "SELECT turn_id, item_id, item_type, item_json, created_at_ms "
                "FROM thread_items "
                "WHERE thread_id = ? AND item_type IN ('userMessage', 'agentMessage') "
                "ORDER BY rollout_ordinal ASC",
                (thread_id,),
            ).fetchall()

            items_by_id: Dict[str, Tuple[str, str, int]] = {}
            items_by_turn: Dict[str, List[Tuple[str, str, str, int]]] = {}
            for turn_id, item_id, item_type, item_json, created_at_ms in items_rows:
                items_by_id[item_id] = (item_type, item_json, created_at_ms or 0)
                items_by_turn.setdefault(turn_id, []).append(
                    (item_id, item_type, item_json, created_at_ms or 0)
                )

            day_events: List[Dict[str, Any]] = []
            for (
                turn_id,
                _ord,
                status,
                started_at,
                completed_at,
                duration_ms,
                first_user_item_id,
                final_agent_item_id,
            ) in turns:
                turn_items = items_by_turn.get(turn_id, [])
                start_dt = epoch_to_local(started_at, tz)
                if start_dt is None and turn_items:
                    start_dt = epoch_to_local(turn_items[0][3], tz)
                if start_dt is None:
                    continue

                if start_dt.strftime("%Y-%m-%d") != target_date:
                    continue

                end_dt = epoch_to_local(completed_at, tz)
                if end_dt is None and duration_ms:
                    end_dt = start_dt + timedelta(milliseconds=float(duration_ms))
                if end_dt is None and turn_items:
                    end_dt = epoch_to_local(turn_items[-1][3], tz)
                if end_dt is None or end_dt < start_dt:
                    end_dt = start_dt

                # Extract user and agent texts for this turn
                user_texts: List[str] = []
                agent_texts: List[str] = []

                if first_user_item_id and first_user_item_id in items_by_id:
                    t_type, t_json, _ = items_by_id[first_user_item_id]
                    txt = _extract_item_text(t_type, t_json)
                    if txt:
                        user_texts.append(txt)
                if not user_texts:
                    for _iid, itype, ijson, _cms in turn_items:
                        if itype == "userMessage":
                            txt = _extract_item_text(itype, ijson)
                            if txt:
                                user_texts.append(txt)

                if final_agent_item_id and final_agent_item_id in items_by_id:
                    t_type, t_json, _ = items_by_id[final_agent_item_id]
                    txt = _extract_item_text(t_type, t_json)
                    if txt:
                        agent_texts.append(txt)
                if not agent_texts:
                    for _iid, itype, ijson, _cms in reversed(turn_items):
                        if itype == "agentMessage":
                            txt = _extract_item_text(itype, ijson)
                            if txt:
                                agent_texts.append(txt)
                                break

                if not user_texts and not agent_texts:
                    continue

                day_events.append(
                    {
                        "start_dt": start_dt,
                        "end_dt": end_dt,
                        "status": status or "completed",
                        "user_texts": user_texts,
                        "agent_texts": agent_texts,
                    }
                )

            if not day_events:
                continue

            blocks = cluster_events(day_events, gap_minutes=45)
            raw_thread_title = meta.get("title") or meta.get("first_user_message") or ""
            cwd = meta.get("cwd") or ""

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

                title = make_concise_title(
                    raw_thread_title if block_idx == 0 else "",
                    block_users if block_users else block_agents,
                    fallback=make_concise_title(raw_thread_title, block_agents, fallback="Codex 会话任务"),
                )
                summary, outcome = summarize_block_texts(block_users, block_agents)
                combined_text = f"{raw_thread_title}\n{title}\n{summary}\n{outcome}"

                project_id = classify_project(
                    cwd_or_workspace=cwd,
                    title=f"{raw_thread_title} {title}".strip(),
                    text=combined_text,
                    custom_keywords=project_keywords,
                )
                category = classify_category(title=title, text=combined_text)
                cleaned_agents = [sanitize_and_clean(a) for a in block_agents]
                status = detect_task_status(block_statuses, cleaned_agents)

                tags: List[str] = ["codex"]
                if "heartbeat" in "\n".join(block_users).lower():
                    tags.append("heartbeat")
                if cwd:
                    ws_name = Path(cwd).name
                    if ws_name and ws_name not in tags:
                        tags.append(ws_name[:32])

                ext_key = f"codex:{thread_id}:{target_date}:{block_idx}"
                tasks.append(
                    {
                        "date": target_date,
                        "start_time": start_str,
                        "end_time": end_str,
                        "project_id": project_id,
                        "source": "codex",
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
    finally:
        if state_conn is not None:
            state_conn.close()
        history_conn.close()

    tasks.sort(key=lambda t: (t["start_time"], t["end_time"], t["external_key"]))
    return tasks, reports

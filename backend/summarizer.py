"""AI summarization & deterministic Chinese fallback for Worklog Studio."""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .config import Config
from .db import VALID_CATEGORIES, VALID_STATUSES, compute_duration_minutes, make_snippet

LOGGER = logging.getLogger("worklog.summarizer")

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


def _task_duration_minutes(task: Dict[str, Any]) -> int:
    if task.get("status") == "todo":
        return 0
    if isinstance(task.get("duration_minutes"), int):
        return task["duration_minutes"]
    return compute_duration_minutes(
        task.get("start_time", ""), task.get("end_time", ""), task.get("status", "done")
    )


def _format_minutes_cn(minutes: int) -> str:
    if minutes <= 0:
        return "0分钟"
    hours, mins = divmod(minutes, 60)
    if hours and mins:
        return f"{hours}小时{mins}分钟"
    if hours:
        return f"{hours}小时"
    return f"{mins}分钟"


def _extract_json_value(text: str) -> Optional[Any]:
    if not text:
        return None
    stripped = text.strip()
    candidates = [stripped]
    for m in _JSON_FENCE_RE.finditer(stripped):
        candidates.insert(0, m.group(1).strip())

    # Also attempt slice from first '{' or '[' to last '}' or ']'
    first_brace = stripped.find("{")
    last_brace = stripped.rfind("}")
    if 0 <= first_brace < last_brace:
        candidates.append(stripped[first_brace : last_brace + 1])
    first_brack = stripped.find("[")
    last_brack = stripped.rfind("]")
    if 0 <= first_brack < last_brack:
        candidates.append(stripped[first_brack : last_brack + 1])

    for cand in candidates:
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            continue
    return None


def _call_chat_completion(
    config: Config,
    messages: List[Dict[str, str]],
    *,
    temperature: float = 0.2,
    max_tokens: int = 1800,
    timeout: float = 35.0,
) -> Optional[str]:
    """Call configured OpenAI-compatible endpoint across fallback models. Never logs secrets."""
    if not config.is_llm_configured():
        return None

    url = config.llm_url
    api_key = config.get_llm_key()
    models = config.get_llm_models()

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    for model in models:
        payload = json.dumps(
            {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            },
            ensure_ascii=False,
        ).encode("utf-8")

        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            choices = data.get("choices") or []
            if choices and isinstance(choices[0], dict):
                msg = choices[0].get("message") or {}
                content = msg.get("content")
                if isinstance(content, str) and content.strip():
                    return content.strip()
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            LOGGER.warning("LLM request failed for model=%s: %s", model, type(exc).__name__)
            continue
    return None


def _project_lookup(projects: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {p["id"]: p for p in projects}


def _deterministic_daily_report(
    date: str,
    tasks: List[Dict[str, Any]],
    reports: List[Dict[str, Any]],
    projects: List[Dict[str, Any]],
) -> Dict[str, Any]:
    proj_map = _project_lookup(projects)
    total_tasks = len(tasks)
    done_tasks = [t for t in tasks if t.get("status") == "done"]
    wip_tasks = [t for t in tasks if t.get("status") == "in_progress"]
    blocked_tasks = [t for t in tasks if t.get("status") == "blocked"]
    todo_tasks = [t for t in tasks if t.get("status") == "todo"]
    total_minutes = sum(_task_duration_minutes(t) for t in tasks)

    if total_tasks == 0 and not reports:
        return {
            "title": f"{date} 工作日志",
            "overview": f"{date} 暂无记录的工作任务或产出报告。",
            "highlights": [],
            "blockers": [],
            "ai_summary_md": f"## {date} 工作摘要\n\n当日暂无任务与报告记录。",
        }

    # Group by project preserving project sort_order
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for t in tasks:
        grouped.setdefault(t.get("project_id", "misc"), []).append(t)

    proj_names: List[str] = []
    for pid in grouped:
        p = proj_map.get(pid)
        proj_names.append(p["name"] if p else pid)

    hours_label = _format_minutes_cn(total_minutes)
    title = f"{date} 工作日报（{total_tasks}项任务 / {hours_label}）"
    overview_parts = [
        f"{date} 共推进 {total_tasks} 项任务（已完成 {len(done_tasks)} 项",
    ]
    if wip_tasks:
        overview_parts.append(f"进行中 {len(wip_tasks)} 项")
    if blocked_tasks:
        overview_parts.append(f"阻塞 {len(blocked_tasks)} 项")
    if todo_tasks:
        overview_parts.append(f"待办 {len(todo_tasks)} 项")
    overview = "，".join(overview_parts) + f"），累计投入 {hours_label}。"
    if proj_names:
        overview += f"主要围绕 {'、'.join(proj_names)} 展开"
        if reports:
            overview += f"，沉淀产出报告 {len(reports)} 份。"
        else:
            overview += "。"
    elif reports:
        overview += f"当日沉淀产出报告 {len(reports)} 份。"

    highlights: List[str] = []
    for t in done_tasks[:5]:
        p = proj_map.get(t.get("project_id", "misc"))
        pname = p["name"] if p else t.get("project_id", "misc")
        outcome = (t.get("outcome") or "").strip()
        if outcome:
            highlights.append(f"[{pname}] {t['title']}：{outcome}")
        else:
            highlights.append(f"[{pname}] {t['title']}")

    blockers: List[str] = []
    for t in blocked_tasks + wip_tasks:
        p = proj_map.get(t.get("project_id", "misc"))
        pname = p["name"] if p else t.get("project_id", "misc")
        prefix = "阻塞" if t.get("status") == "blocked" else "跟进中"
        detail = (t.get("outcome") or t.get("summary") or "").strip()
        if detail:
            blockers.append(f"[{prefix}][{pname}] {t['title']}（{detail}）")
        else:
            blockers.append(f"[{prefix}][{pname}] {t['title']}")
        if len(blockers) >= 5:
            break

    md_lines = [
        f"## {date} 结构化工作摘要",
        "",
        f"- **任务统计**：共 {total_tasks} 项（完成 {len(done_tasks)} / 进行中 {len(wip_tasks)} / 阻塞 {len(blocked_tasks)} / 待办 {len(todo_tasks)}），总耗时 {hours_label}，报告 {len(reports)} 份",
        "",
    ]

    ordered_pids = sorted(
        grouped.keys(),
        key=lambda pid: (proj_map.get(pid, {}).get("sort_order", 999), pid),
    )
    for pid in ordered_pids:
        p = proj_map.get(pid)
        pname = p["name"] if p else pid
        p_tasks = sorted(grouped[pid], key=lambda x: (x.get("start_time", ""), x.get("title", "")))
        p_mins = sum(_task_duration_minutes(t) for t in p_tasks)
        md_lines.append(f"### {pname}（{len(p_tasks)}项 / {_format_minutes_cn(p_mins)}）")
        for t in p_tasks:
            st_icon = {"done": "✅", "in_progress": "🚧", "blocked": "⛔", "todo": "📌"}.get(
                t.get("status", "done"), "✅"
            )
            slot = (
                f"{t.get('start_time', '')}–{t.get('end_time', '')}"
                if (t.get("start_time") or t.get("end_time"))
                else "待办"
            )
            line = f"- {st_icon} `{slot}` **{t.get('title', '')}**"
            outcome = (t.get("outcome") or "").strip()
            summary = (t.get("summary") or "").strip()
            if outcome:
                line += f" — 结果：{outcome}"
            elif summary:
                line += f" — {summary}"
            md_lines.append(line)
        md_lines.append("")

    if reports:
        md_lines.append("### 关联报告文档")
        for r in reports:
            p = proj_map.get(r.get("project_id", "misc"))
            pname = p["name"] if p else r.get("project_id", "misc")
            md_lines.append(f"- 📄 [{pname}] **{r.get('title', '')}**（{r.get('format', 'markdown')}）")

    return {
        "title": title,
        "overview": overview,
        "highlights": highlights,
        "blockers": blockers,
        "ai_summary_md": "\n".join(md_lines).strip(),
    }


def refine_daily_report(
    config: Config,
    date: str,
    tasks: List[Dict[str, Any]],
    reports: List[Dict[str, Any]],
    projects: List[Dict[str, Any]],
    *,
    allow_llm: bool = True,
) -> Tuple[Dict[str, Any], bool]:
    """Generate daily summary via LLM with deterministic Chinese fallback."""
    fallback = _deterministic_daily_report(date, tasks, reports, projects)
    if not allow_llm or not config.is_llm_configured() or (not tasks and not reports):
        return fallback, False

    proj_map = _project_lookup(projects)
    compact_tasks = [
        {
            "time": f"{t.get('start_time', '')}-{t.get('end_time', '')}",
            "duration_min": t.get("duration_minutes", 0),
            "project": proj_map.get(t.get("project_id", ""), {}).get("name", t.get("project_id", "")),
            "source": t.get("source", ""),
            "category": t.get("category", ""),
            "status": t.get("status", ""),
            "title": t.get("title", ""),
            "summary": t.get("summary", ""),
            "outcome": t.get("outcome", ""),
            "tags": t.get("tags", []),
        }
        for t in tasks
    ]
    compact_reports = [
        {
            "project": proj_map.get(r.get("project_id", ""), {}).get("name", r.get("project_id", "")),
            "title": r.get("title", ""),
            "format": r.get("format", ""),
            "snippet": r.get("snippet") or make_snippet(r.get("content", ""), r.get("format", "markdown")),
        }
        for r in reports
    ]

    system_prompt = (
        "你是资深研发团队的工作日报整理助手。请根据当天任务与报告记录，"
        "输出严格合法的 JSON 对象（不要输出额外解释），字段如下：\n"
        "- title: 简短中文日报标题（如 '2026-12-14 工作日报：...'）\n"
        "- overview: 2-3句简明中文总结，覆盖主要项目推进、关键成果与整体进度\n"
        "- highlights: 字符串数组，提炼3-5条核心完成项/产出（中文，带项目前缀）\n"
        "- blockers: 字符串数组，列出阻塞项或待续跟进项（无则空数组 []）\n"
        "- ai_summary_md: 紧凑结构化中文 Markdown 摘要（按项目分组，保留时间段与结果，适合月底 AI 汇总）"
    )
    user_payload = json.dumps(
        {"date": date, "tasks": compact_tasks, "reports": compact_reports},
        ensure_ascii=False,
    )
    raw = _call_chat_completion(
        config,
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_payload},
        ],
        temperature=0.2,
        max_tokens=1600,
    )
    if not raw:
        return fallback, False

    parsed = _extract_json_value(raw)
    if not isinstance(parsed, dict):
        return fallback, False

    title = str(parsed.get("title") or "").strip() or fallback["title"]
    overview = str(parsed.get("overview") or "").strip() or fallback["overview"]
    raw_hl = parsed.get("highlights")
    highlights = (
        [str(x).strip() for x in raw_hl if str(x).strip()]
        if isinstance(raw_hl, list)
        else fallback["highlights"]
    )
    raw_bl = parsed.get("blockers")
    blockers = (
        [str(x).strip() for x in raw_bl if str(x).strip()]
        if isinstance(raw_bl, list)
        else fallback["blockers"]
    )
    ai_summary_md = str(parsed.get("ai_summary_md") or "").strip() or fallback["ai_summary_md"]

    return {
        "title": title,
        "overview": overview,
        "highlights": highlights,
        "blockers": blockers,
        "ai_summary_md": ai_summary_md,
    }, True


def refine_raw_tasks(
    config: Config,
    tasks: List[Dict[str, Any]],
    projects: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], int]:
    """Refine auto-scanned tasks (where needs_refine=True) into crisp Chinese summaries."""
    candidates = [
        (idx, t)
        for idx, t in enumerate(tasks)
        if isinstance(t, dict) and t.get("needs_refine")
    ]
    if not candidates or not config.is_llm_configured():
        return tasks, 0

    proj_map = _project_lookup(projects)
    system_prompt = (
        "你是工程工作日志整理助手。将传入的原始会话/任务片段提炼为精炼中文任务条目。"
        "返回严格合法的 JSON 数组（不要输出任何额外解释），每个元素包含：\n"
        "- idx: 原样返回输入中的整数 idx\n"
        "- title: 精炼中文标题（10-28字，动作+对象，清晰体现该时段具体做了什么；绝对不要只写项目名、序号或碎片原话）\n"
        "- summary: 1-2句清晰可读的工作内容概括（中文，不含本地 file:// 路径和冗长日志）\n"
        "- outcome: 一句话明确交付结果/结论（若未闭环写明当前进展与下一步，不含本地 file:// 路径）\n"
        "- category: 必须为 feature|bugfix|optimize|ops|research|report|misc 之一\n"
        "- status: 必须为 done|in_progress|blocked|todo 之一；请严格按以下规则校准状态："
        "如果结果/回复明确说明问题已修复、已上线、已验证、已确认或已交付，status 必须为 `done`，"
        "切勿因为问题描述里出现'卡顿/失败/阻塞/报错'字样就误判为 `blocked`；"
        "仅当结尾明确表示尚未提交/未部署/待复测/进行中时标 `in_progress`；"
        "仅当存在未解决外部依赖或明确卡住无法推进时标 `blocked`；"
        "尚未开始动工的计划标 `todo`。\n"
        "禁止修改时间、日期或项目；禁止编造不存在的细节。"
    )

    updated_tasks = [dict(t) if isinstance(t, dict) else t for t in tasks]
    refined_count = 0
    chunk_size = 8

    for start in range(0, len(candidates), chunk_size):
        chunk = candidates[start : start + chunk_size]
        batch_items = [
            {
                "idx": idx,
                "project": proj_map.get(t.get("project_id", ""), {}).get("name", t.get("project_id", "")),
                "title": t.get("title", ""),
                "summary": (t.get("summary") or "")[:450],
                "outcome": (t.get("outcome") or "")[:350],
                "category": t.get("category", "feature"),
                "status": t.get("status", "done"),
            }
            for idx, t in chunk
        ]

        raw = _call_chat_completion(
            config,
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(batch_items, ensure_ascii=False)},
            ],
            temperature=0.2,
            max_tokens=2200,
        )
        if not raw:
            continue

        parsed = _extract_json_value(raw)
        if not isinstance(parsed, list):
            continue

        refined_map: Dict[int, Dict[str, Any]] = {}
        for entry in parsed:
            if isinstance(entry, dict) and isinstance(entry.get("idx"), int):
                refined_map[entry["idx"]] = entry

        for idx, _t in chunk:
            upd = refined_map.get(idx)
            if not upd:
                continue
            new_title = str(upd.get("title") or "").strip()
            if new_title:
                updated_tasks[idx]["title"] = new_title
            if "summary" in upd and str(upd.get("summary") or "").strip():
                updated_tasks[idx]["summary"] = str(upd["summary"]).strip()
            if "outcome" in upd and str(upd.get("outcome") or "").strip():
                updated_tasks[idx]["outcome"] = str(upd["outcome"]).strip()
            new_cat = str(upd.get("category") or "").strip()
            if new_cat in VALID_CATEGORIES:
                updated_tasks[idx]["category"] = new_cat
            new_status = str(upd.get("status") or "").strip()
            if new_status in VALID_STATUSES:
                updated_tasks[idx]["status"] = new_status
            refined_count += 1

    return updated_tasks, refined_count


def reconcile_open_tasks_with_ai(
    config: Config,
    open_tasks: List[Dict[str, Any]],
    recent_done_tasks: List[Dict[str, Any]],
    projects: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    """Conservatively match earlier open tasks resolved by newer same-project done tasks."""
    if not open_tasks or not recent_done_tasks or not config.is_llm_configured():
        return []

    proj_map = _project_lookup(projects)
    valid_open_ids = {str(t["id"]) for t in open_tasks if t.get("id")}
    if not valid_open_ids:
        return []

    compact_open = [
        {
            "id": t["id"],
            "date": t.get("date", ""),
            "project_id": t.get("project_id", ""),
            "project": proj_map.get(t.get("project_id", ""), {}).get("name", t.get("project_id", "")),
            "status": t.get("status", ""),
            "title": t.get("title", ""),
            "summary": (t.get("summary") or "")[:200],
            "outcome": (t.get("outcome") or "")[:200],
        }
        for t in open_tasks[:40]
    ]
    compact_done = [
        {
            "id": t.get("id", ""),
            "date": t.get("date", ""),
            "project_id": t.get("project_id", ""),
            "project": proj_map.get(t.get("project_id", ""), {}).get("name", t.get("project_id", "")),
            "title": t.get("title", ""),
            "summary": (t.get("summary") or "")[:200],
            "outcome": (t.get("outcome") or "")[:250],
        }
        for t in recent_done_tasks[:60]
    ]

    system_prompt = (
        "你是工程任务跨日状态核对专家。请非常保守、审慎地判断：哪些历史未闭环任务（open_tasks）"
        "已经被同一项目后续的已完成任务（recent_done_tasks）明确且具体地解决或交付。\n"
        "判断原则：\n"
        "1. 必须是同一个项目（project_id 相同），且后续 done 任务的标题/摘要/结果明确覆盖或解决了该历史任务的具体问题或待办；\n"
        "2. 宁缺毋滥：若只有模糊相似或无法确认是否完全解决，绝不要闭环；\n"
        "3. 请严格输出合法 JSON 对象（不要输出额外解释）："
        '{"closed": [{"open_task_id": "历史任务id", "reason": "简短中文原因，说明被哪天哪项任务解决"}]}'
        '，若无明确匹配则返回 {"closed": []}。'
    )
    user_payload = json.dumps(
        {"open_tasks": compact_open, "recent_done_tasks": compact_done},
        ensure_ascii=False,
    )
    raw = _call_chat_completion(
        config,
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_payload},
        ],
        temperature=0.1,
        max_tokens=1400,
    )
    if not raw:
        return []

    parsed = _extract_json_value(raw)
    if isinstance(parsed, dict):
        items = parsed.get("closed") or parsed.get("matches") or parsed.get("items") or []
    elif isinstance(parsed, list):
        items = parsed
    else:
        return []

    if not isinstance(items, list):
        return []

    results: List[Dict[str, str]] = []
    seen_ids = set()
    for entry in items:
        if not isinstance(entry, dict):
            continue
        oid = str(entry.get("open_task_id") or "").strip()
        reason = str(entry.get("reason") or "").strip()
        if not oid or oid not in valid_open_ids or oid in seen_ids or not reason:
            continue
        seen_ids.add(oid)
        results.append({"open_task_id": oid, "reason": reason})
    return results


def compute_period_stats(
    tasks: List[Dict[str, Any]],
    reports: List[Dict[str, Any]],
) -> Dict[str, Any]:
    total_minutes = sum(_task_duration_minutes(t) for t in tasks)
    done_tasks = sum(1 for t in tasks if t.get("status") == "done")
    in_progress_tasks = sum(1 for t in tasks if t.get("status") == "in_progress")
    blocked_tasks = sum(1 for t in tasks if t.get("status") == "blocked")
    todo_tasks = sum(1 for t in tasks if t.get("status") == "todo")
    active_dates = {t["date"] for t in tasks if t.get("date")} | {
        r["date"] for r in reports if r.get("date")
    }

    by_project: Dict[str, Dict[str, int]] = {}
    by_source: Dict[str, int] = {}
    for t in tasks:
        pid = t.get("project_id", "misc")
        mins = _task_duration_minutes(t)
        p = by_project.setdefault(pid, {"tasks": 0, "done": 0, "minutes": 0, "reports": 0})
        p["tasks"] += 1
        if t.get("status") == "done":
            p["done"] += 1
        p["minutes"] += mins
        src = t.get("source", "manual")
        by_source[src] = by_source.get(src, 0) + 1

    for r in reports:
        pid = r.get("project_id", "misc")
        p = by_project.setdefault(pid, {"tasks": 0, "done": 0, "minutes": 0, "reports": 0})
        p["reports"] += 1

    return {
        "total_tasks": len(tasks),
        "done_tasks": done_tasks,
        "in_progress_tasks": in_progress_tasks,
        "blocked_tasks": blocked_tasks,
        "todo_tasks": todo_tasks,
        "total_reports": len(reports),
        "active_days": len(active_dates),
        "total_minutes": total_minutes,
        "by_project": by_project,
        "by_source": by_source,
    }


def _deterministic_monthly_summary(
    date_from: str,
    date_to: str,
    tasks: List[Dict[str, Any]],
    reports: List[Dict[str, Any]],
    projects: List[Dict[str, Any]],
    stats: Dict[str, Any],
    style: str,
) -> str:
    proj_map = _project_lookup(projects)
    style_label = {
        "executive": "管理层摘要版",
        "detailed": "详细复盘版",
        "okr": "OKR 结果导向版",
    }.get(style, "管理层摘要版")

    lines = [
        f"# 阶段工作总结（{date_from} ~ {date_to} · {style_label}）",
        "",
        "## 一、核心指标概览",
        f"- **活跃天数**：{stats['active_days']} 天",
        f"- **任务总览**：共 {stats['total_tasks']} 项（已完成 {stats['done_tasks']} / 进行中 {stats['in_progress_tasks']} / 阻塞 {stats['blocked_tasks']} / 待办 {stats['todo_tasks']}）",
        f"- **累计投入工时**：{_format_minutes_cn(stats['total_minutes'])}（{stats['total_minutes']} 分钟）",
        f"- **沉淀专题报告**：{stats['total_reports']} 份",
        "",
    ]

    if not tasks and not reports:
        lines.append("> 该时间段内暂无任务或报告记录。")
        return "\n".join(lines)

    grouped_tasks: Dict[str, List[Dict[str, Any]]] = {}
    for t in tasks:
        grouped_tasks.setdefault(t.get("project_id", "misc"), []).append(t)

    grouped_reports: Dict[str, List[Dict[str, Any]]] = {}
    for r in reports:
        grouped_reports.setdefault(r.get("project_id", "misc"), []).append(r)

    all_pids = sorted(
        set(grouped_tasks.keys()) | set(grouped_reports.keys()),
        key=lambda pid: (proj_map.get(pid, {}).get("sort_order", 999), pid),
    )

    lines.append("## 二、分项目进展与关键成果")
    lines.append("")
    for pid in all_pids:
        p = proj_map.get(pid)
        pname = p["name"] if p else pid
        p_tasks = sorted(
            grouped_tasks.get(pid, []),
            key=lambda x: (x.get("date", ""), x.get("start_time", "")),
        )
        p_reps = grouped_reports.get(pid, [])
        p_stat = stats["by_project"].get(pid, {"tasks": 0, "done": 0, "minutes": 0, "reports": 0})
        lines.append(
            f"### {pname}（任务 {p_stat['tasks']} 项 / 完成 {p_stat['done']} 项 / 耗时 {_format_minutes_cn(p_stat['minutes'])} / 报告 {p_stat['reports']} 份）"
        )

        wins = [t for t in p_tasks if t.get("status") == "done"]
        ongoing = [t for t in p_tasks if t.get("status") in ("in_progress", "blocked", "todo")]

        if wins:
            lines.append("**关键成果：**")
            limit = len(wins) if style == "detailed" else min(len(wins), 8)
            for t in wins[:limit]:
                out = (t.get("outcome") or t.get("summary") or "").strip()
                suffix = f" — {out}" if out else ""
                lines.append(f"- [{t.get('date', '')}] {t.get('title', '')}{suffix}")
            if len(wins) > limit:
                lines.append(f"- *另有 {len(wins) - limit} 项已完成任务*")

        if ongoing:
            lines.append("**进行中 / 待解决：**")
            for t in ongoing:
                tag = {"blocked": "阻塞", "in_progress": "进行中", "todo": "待办"}.get(
                    t.get("status", ""), "进行中"
                )
                out = (t.get("outcome") or t.get("summary") or "").strip()
                suffix = f" — {out}" if out else ""
                lines.append(f"- [{tag}][{t.get('date', '')}] {t.get('title', '')}{suffix}")

        if p_reps:
            lines.append("**关联文档：**")
            for r in p_reps[:6]:
                lines.append(f"- 📄 {r.get('date', '')}《{r.get('title', '')}》")
        lines.append("")

    ongoing_all = [t for t in tasks if t.get("status") in ("in_progress", "blocked", "todo")]
    lines.append("## 三、下一步重点与待跟进项")
    if ongoing_all:
        for t in ongoing_all[:10]:
            p = proj_map.get(t.get("project_id", "misc"))
            pname = p["name"] if p else t.get("project_id", "misc")
            lines.append(f"- [{pname}] 推进「{t.get('title', '')}」（当前状态：{t.get('status')}）")
    else:
        lines.append("- 当前区间内登记任务均已闭环，可规划下一阶段迭代重点。")

    return "\n".join(lines).strip()


def generate_monthly_summary(
    config: Config,
    date_from: str,
    date_to: str,
    tasks: List[Dict[str, Any]],
    reports: List[Dict[str, Any]],
    projects: List[Dict[str, Any]],
    style: str = "executive",
) -> Tuple[str, bool, Dict[str, Any]]:
    """Generate monthly/period rollup Markdown via LLM with deterministic fallback."""
    if style not in ("executive", "detailed", "okr"):
        style = "executive"
    stats = compute_period_stats(tasks, reports)
    fallback_md = _deterministic_monthly_summary(
        date_from, date_to, tasks, reports, projects, stats, style
    )

    if not config.is_llm_configured() or (not tasks and not reports):
        return fallback_md, False, stats

    proj_map = _project_lookup(projects)
    grouped_digest: Dict[str, List[Dict[str, Any]]] = {}
    for t in tasks:
        pid = t.get("project_id", "misc")
        grouped_digest.setdefault(pid, []).append(
            {
                "date": t.get("date", ""),
                "time": f"{t.get('start_time', '')}-{t.get('end_time', '')}",
                "status": t.get("status", ""),
                "category": t.get("category", ""),
                "title": t.get("title", ""),
                "outcome": t.get("outcome", ""),
                "summary": t.get("summary", "")[:160],
            }
        )

    named_projects = {
        proj_map.get(pid, {}).get("name", pid): items for pid, items in grouped_digest.items()
    }
    report_digests = [
        {
            "date": r.get("date", ""),
            "project": proj_map.get(r.get("project_id", ""), {}).get("name", r.get("project_id", "")),
            "title": r.get("title", ""),
            "snippet": r.get("snippet") or make_snippet(r.get("content", ""), r.get("format", "markdown")),
        }
        for r in reports[:40]
    ]

    style_instructions = {
        "executive": "管理层汇报口径：突出 KPI 指标、各项目核心业务/工程交付、风险阻塞与下阶段规划，结构紧凑。",
        "detailed": "详细复盘口径：按项目完整梳理交付轨迹、技术优化细节、问题排查与沉淀文档。",
        "okr": "OKR 复盘口径：提炼阶段目标 (Objective)、量化关键结果 (KR)、支撑交付项与后续改进动作。",
    }[style]

    system_prompt = (
        "你是研发团队月度/阶段复盘专家。请基于给定的真实统计数据、分项目任务明细和报告摘要，"
        "生成高质量中文 Markdown 阶段工作总结。\n"
        f"风格要求：{style_instructions}\n"
        "约束：严禁编造未出现的数字或项目；保留 KPI 统计、分项目成果、进行中/阻塞项、下一步计划。"
    )
    user_payload = json.dumps(
        {
            "period": {"from": date_from, "to": date_to},
            "stats": stats,
            "tasks_by_project": named_projects,
            "reports": report_digests,
        },
        ensure_ascii=False,
    )

    md = _call_chat_completion(
        config,
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_payload},
        ],
        temperature=0.25,
        max_tokens=2600,
    )
    if not md:
        return fallback_md, False, stats
    return md, True, stats

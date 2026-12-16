"""Export formatter for Worklog Studio (ai_md, human_md, json)."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Tuple

from .db import ValidationError, WorklogDB, make_snippet, validate_date
from .summarizer import compute_period_stats

VALID_EXPORT_FORMATS = ("ai_md", "human_md", "json")


def _format_minutes_short(minutes: int) -> str:
    if minutes <= 0:
        return "0m"
    h, m = divmod(minutes, 60)
    if h and m:
        return f"{h}h{m}m"
    if h:
        return f"{h}h"
    return f"{m}m"


def _format_minutes_cn(minutes: int) -> str:
    if minutes <= 0:
        return "0分钟"
    h, m = divmod(minutes, 60)
    if h and m:
        return f"{h}小时{m}分钟"
    if h:
        return f"{h}小时"
    return f"{m}分钟"


def _status_icon(status: str) -> str:
    return {"done": "✅", "in_progress": "🚧", "blocked": "⛔", "todo": "📌"}.get(status, "✅")


def _render_ai_md(
    date_from: str,
    date_to: str,
    project_id: str,
    projects: List[Dict[str, Any]],
    tasks: List[Dict[str, Any]],
    reports: List[Dict[str, Any]],
    stats: Dict[str, Any],
    include_reports: bool,
) -> str:
    proj_map = {p["id"]: p for p in projects}
    lines: List[str] = [
        f"# WORKLOG_EXPORT_AI_MD ({date_from}..{date_to})",
        f"- scope_project: {project_id or 'ALL'}",
        f"- stats: active_days={stats['active_days']}, tasks={stats['total_tasks']} (done={stats['done_tasks']}, wip={stats['in_progress_tasks']}, blocked={stats['blocked_tasks']}, todo={stats['todo_tasks']}), total_time={_format_minutes_short(stats['total_minutes'])}, reports={stats['total_reports']}",
        "",
    ]

    if not tasks and (not include_reports or not reports):
        lines.append("(no records in selected range)")
        return "\n".join(lines)

    tasks_by_proj: Dict[str, List[Dict[str, Any]]] = {}
    for t in tasks:
        tasks_by_proj.setdefault(t["project_id"], []).append(t)

    reports_by_proj: Dict[str, List[Dict[str, Any]]] = {}
    if include_reports:
        for r in reports:
            reports_by_proj.setdefault(r["project_id"], []).append(r)

    all_pids = sorted(
        set(tasks_by_proj.keys()) | set(reports_by_proj.keys()),
        key=lambda pid: (proj_map.get(pid, {}).get("sort_order", 999), pid),
    )

    for pid in all_pids:
        p = proj_map.get(pid)
        pname = p["name"] if p else pid
        p_stat = stats["by_project"].get(pid, {"tasks": 0, "done": 0, "minutes": 0, "reports": 0})
        lines.append(
            f"## [{pid}] {pname} | tasks={p_stat['tasks']} done={p_stat['done']} time={_format_minutes_short(p_stat['minutes'])}"
        )

        # Group tasks by date ascending
        by_date: Dict[str, List[Dict[str, Any]]] = {}
        for t in tasks_by_proj.get(pid, []):
            by_date.setdefault(t["date"], []).append(t)

        for d in sorted(by_date.keys()):
            lines.append(f"### {d}")
            day_tasks = sorted(by_date[d], key=lambda x: (x["start_time"], x["title"]))
            for t in day_tasks:
                icon = _status_icon(t["status"])
                slot = (
                    f"{t['start_time']}–{t['end_time']}"
                    if (t.get("start_time") or t.get("end_time"))
                    else "待办"
                )
                tags_str = f" #{' #'.join(t['tags'])}" if t.get("tags") else ""
                row = f"- {icon} {slot} [{t['category']}/{t['source']}] {t['title']}{tags_str}"
                if t.get("outcome"):
                    row += f" => {t['outcome']}"
                elif t.get("summary"):
                    row += f" :: {t['summary']}"
                lines.append(row)

        if include_reports and reports_by_proj.get(pid):
            lines.append("### Reports")
            for r in sorted(reports_by_proj[pid], key=lambda x: (x["date"], x["title"])):
                snippet = r.get("snippet") or make_snippet(r.get("content", ""), r.get("format", "markdown"), max_len=240)
                lines.append(
                    f"- 📄 [{r['date']}] {r['title']} ({r['format']}, {r['char_count']} chars): {snippet}"
                )

        lines.append("")

    open_items = [t for t in tasks if t["status"] in ("in_progress", "blocked", "todo")]
    if open_items:
        lines.append("## OPEN_ITEMS")
        for t in open_items:
            p = proj_map.get(t["project_id"])
            pname = p["name"] if p else t["project_id"]
            lines.append(
                f"- {_status_icon(t['status'])} [{t['date']}][{pname}] {t['title']} ({t['status']})"
            )

    return "\n".join(lines).strip()


def _render_human_md(
    date_from: str,
    date_to: str,
    project_id: str,
    projects: List[Dict[str, Any]],
    days_map: Dict[str, Dict[str, Any]],
    tasks: List[Dict[str, Any]],
    reports: List[Dict[str, Any]],
    stats: Dict[str, Any],
    include_reports: bool,
) -> str:
    proj_map = {p["id"]: p for p in projects}
    scope_name = proj_map[project_id]["name"] if project_id and project_id in proj_map else "全部项目"

    lines: List[str] = [
        f"# 工作日志报告（{date_from} ~ {date_to}）",
        "",
        f"> 范围：**{scope_name}** · 活跃天数 **{stats['active_days']}** 天 · "
        f"任务 **{stats['total_tasks']}** 项（完成 {stats['done_tasks']} / 进行中 {stats['in_progress_tasks']} / 阻塞 {stats['blocked_tasks']} / 待办 {stats['todo_tasks']}）· "
        f"累计工时 **{_format_minutes_cn(stats['total_minutes'])}** · 报告 **{stats['total_reports']}** 份",
        "",
    ]

    if not tasks and (not include_reports or not reports):
        lines.append("选定时间范围内暂无记录。")
        return "\n".join(lines)

    tasks_by_date: Dict[str, List[Dict[str, Any]]] = {}
    for t in tasks:
        tasks_by_date.setdefault(t["date"], []).append(t)

    reports_by_date: Dict[str, List[Dict[str, Any]]] = {}
    if include_reports:
        for r in reports:
            reports_by_date.setdefault(r["date"], []).append(r)

    all_dates = sorted(set(tasks_by_date.keys()) | set(reports_by_date.keys()), reverse=True)
    for d in all_dates:
        dr = days_map.get(d)
        day_title = dr["title"] if dr and dr.get("title") else f"{d} 工作日志"
        lines.append(f"## {day_title}")
        if dr and dr.get("overview"):
            lines.append("")
            lines.append(dr["overview"])

        day_tasks = sorted(tasks_by_date.get(d, []), key=lambda x: (x["start_time"], x["title"]))
        if day_tasks:
            lines.append("")
            for t in day_tasks:
                p = proj_map.get(t["project_id"])
                pname = p["name"] if p else t["project_id"]
                icon = _status_icon(t["status"])
                if t.get("start_time") or t.get("end_time"):
                    slot_part = f"`{t['start_time']}–{t['end_time']}` "
                else:
                    slot_part = ""
                dur_label = "待办" if t["status"] == "todo" else _format_minutes_cn(t["duration_minutes"])
                lines.append(
                    f"- {icon} {slot_part}**[{pname}] {t['title']}**（{dur_label}）"
                )
                if t.get("summary"):
                    lines.append(f"  - 内容：{t['summary']}")
                if t.get("outcome"):
                    lines.append(f"  - 结果：{t['outcome']}")

        day_reps = reports_by_date.get(d, []) if include_reports else []
        if day_reps:
            lines.append("")
            lines.append("**当日产出报告：**")
            for r in day_reps:
                p = proj_map.get(r["project_id"])
                pname = p["name"] if p else r["project_id"]
                lines.append(f"- 📄 [{pname}] 《{r['title']}》（{r['format']}）：{r['snippet']}")
        lines.append("")

    return "\n".join(lines).strip()


def export_worklog(
    db: WorklogDB,
    *,
    date_from: str,
    date_to: str,
    project_id: str = "",
    fmt: str = "ai_md",
    include_reports: bool = True,
) -> Tuple[str, str, str, Dict[str, Any]]:
    """Export worklog data in ai_md, human_md, or json format."""
    if fmt not in VALID_EXPORT_FORMATS:
        raise ValidationError(f"Invalid export format: {fmt}")
    date_from = validate_date(date_from, "from")
    date_to = validate_date(date_to, "to")
    if date_from > date_to:
        raise ValidationError("'from' date must not be after 'to' date")

    projects = db.list_projects(include_stats=False)
    tasks = db.list_tasks(
        date_from=date_from,
        date_to=date_to,
        project_id=project_id,
        limit=1000,
    )
    reports = (
        db.list_reports(date_from=date_from, date_to=date_to, project_id=project_id)
        if include_reports
        else []
    )
    stats = compute_period_stats(tasks, reports)

    scope_slug = project_id or "all"
    if fmt == "json":
        full_reports: List[Dict[str, Any]] = []
        if include_reports:
            for r in reports:
                full_reports.append(db.get_report(r["id"]))
        days_list = db.list_days(
            date_from=date_from,
            date_to=date_to,
            project_id=project_id,
        )
        bundle = {
            "period": {"from": date_from, "to": date_to},
            "project_id": project_id or None,
            "stats": stats,
            "projects": projects,
            "days": days_list,
            "tasks": tasks,
            "reports": full_reports,
        }
        content = json.dumps(bundle, ensure_ascii=False, indent=2)
        filename = f"worklog-{scope_slug}-{date_from}_to_{date_to}.json"
        return content, "application/json; charset=utf-8", filename, stats

    if fmt == "ai_md":
        content = _render_ai_md(
            date_from, date_to, project_id, projects, tasks, reports, stats, include_reports
        )
        filename = f"worklog-ai-{scope_slug}-{date_from}_to_{date_to}.md"
        return content, "text/markdown; charset=utf-8", filename, stats

    # human_md
    days_list = db.list_days(
        date_from=date_from,
        date_to=date_to,
        project_id=project_id,
    )
    days_map = {d["date"]: d for d in days_list}
    content = _render_human_md(
        date_from,
        date_to,
        project_id,
        projects,
        days_map,
        tasks,
        reports,
        stats,
        include_reports,
    )
    filename = f"worklog-{scope_slug}-{date_from}_to_{date_to}.md"
    return content, "text/markdown; charset=utf-8", filename, stats

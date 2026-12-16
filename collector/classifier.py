"""Project and task-category classifier for Worklog Studio collector."""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import unquote

DEFAULT_PROJECTS: List[Dict[str, object]] = [
    {
        "id": "tk-schedule",
        "name": "TK发布排班台",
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
    },
    {
        "id": "andsee",
        "name": "andsee",
        "match_keywords": ["andsee"],
    },
    {
        "id": "ngs-proxy",
        "name": "NGSProxy",
        "match_keywords": [
            "ngsproxy",
            "ngs proxy",
            "office-proxy",
            "office proxy",
            "ngs1",
            "ngs2",
            "ngs3",
            "sing-box",
            "mihomo",
            "clash verge",
            "虚拟网卡",
            "代理",
            "vpn",
            "节点",
        ],
    },
    {
        "id": "case",
        "name": "case",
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
    },
    {
        "id": "misc",
        "name": "杂项",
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
    },
]

# Workspace / cwd directory match rules (Priority 1)
_WORKSPACE_RULES: List[Tuple[str, Tuple[str, ...]]] = [
    ("misc", ("worklog-studio", "worklog", "linktree", "omb-portal")),
    ("tk-schedule", ("tk发布排班台", "tk发布排版台", "publisher")),
    ("andsee", ("andsee",)),
    ("ngs-proxy", ("office-proxy", "office_proxy", "ngs-proxy", "ngsproxy", "ngs2", "ngs")),
    ("case", ("复刻", "shortdrama", "retakes", "brand-watch", "case")),
]

_NGS_DEV_KEYWORDS = (
    "office-proxy",
    "office proxy",
    "ngsproxy",
    "ngs proxy",
    "ngs1",
    "ngs2",
    "ngs3",
    "sing-box",
    "mihomo",
    "clash verge",
    "虚拟网卡",
    "proxy-gateway",
    "office-admin",
)

_MISC_STRONG_KEYWORDS = (
    "二维码",
    "qrcode",
    "鼠标",
    "linktree",
    "门户",
    "portal",
    "worklog",
    "考勤",
    "打卡",
)

_MISC_PROVISIONING_KEYWORDS = (
    "二维码",
    "飞书",
    "开通",
    "分配",
    "发一下",
    "发我",
    "权限",
    "配置",
    "群",
    "申请",
    "链接",
)

_PROJECT_ALIASES: Dict[str, str] = {
    "tk-schedule": "tk-schedule",
    "tk发布排班台": "tk-schedule",
    "tk发布排版台": "tk-schedule",
    "排班台": "tk-schedule",
    "排版台": "tk-schedule",
    "tk": "tk-schedule",
    "publisher": "tk-schedule",
    "andsee": "andsee",
    "ngs-proxy": "ngs-proxy",
    "ngsproxy": "ngs-proxy",
    "ngs": "ngs-proxy",
    "office-proxy": "ngs-proxy",
    "case": "case",
    "案例": "case",
    "misc": "misc",
    "杂项": "misc",
}

_CATEGORY_RULES: List[Tuple[str, Tuple[str, ...]]] = [
    ("bugfix", ("fix", "bug", "报错", "修复", "排查", "异常", "失败", "crash", "502", "500", "401", "故障", "不通", "error")),
    ("ops", ("部署", "deploy", "docker", "nginx", "caddy", "systemd", "launchd", "重启", "备份", "服务器", "heartbeat", "同步", "迁移", "ssh", "监控")),
    ("optimize", ("优化", "重构", "refactor", "perf", "性能", "提速", "清理", "简化", "polish", "美化", "样式")),
    ("feature", ("新增", "实现", "开发", "接入", "支持", "创建", "搭建", "build", "add", "implement", "feature", "功能", "接口", "页面")),
    ("research", ("调研", "研究", "分析", "拆解", "对比", "方案", "架构", "设计", "explore", "spec", "investigate", "复刻")),
    ("report", ("报告", "日报", "周报", "月报", "总结", "审计", "audit", "report", "handoff", "walkthrough")),
]


def _normalize_workspaces(cwd_or_workspace: object) -> List[str]:
    if not cwd_or_workspace:
        return []
    if isinstance(cwd_or_workspace, str):
        raw_items: Iterable[str] = [cwd_or_workspace]
    elif isinstance(cwd_or_workspace, Sequence):
        raw_items = [str(item) for item in cwd_or_workspace if item]
    else:
        raw_items = [str(cwd_or_workspace)]

    paths: List[str] = []
    for item in raw_items:
        decoded = unquote(item.strip())
        if decoded.startswith("file://"):
            decoded = decoded[7:]
        if decoded:
            paths.append(decoded.lower())
    return paths


def _match_workspace(paths: List[str]) -> Optional[str]:
    for path in paths:
        # Check path segments (e.g., avoid matching generic parent ~/Documents/Project)
        parts = [p for p in re.split(r"[\\/]+", path) if p]
        for project_id, tokens in _WORKSPACE_RULES:
            for part in parts:
                for token in tokens:
                    if token == part or (len(token) >= 4 and token in part):
                        return project_id
    return None


def _build_keyword_map(
    custom_keywords: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, List[str]]:
    merged: Dict[str, List[str]] = {
        str(p["id"]): [str(k).lower() for k in p["match_keywords"]]  # type: ignore[index]
        for p in DEFAULT_PROJECTS
    }
    if custom_keywords:
        for pid, kws in custom_keywords.items():
            if kws:
                merged[pid] = [str(k).lower() for k in kws if str(k).strip()]
    return merged


def _keyword_present(kw: str, haystack: str) -> bool:
    if not kw:
        return False
    # For short ASCII tokens like "case" or "bot", use word boundary to avoid false substring hits
    if re.fullmatch(r"[a-z0-9_-]{2,6}", kw):
        return bool(re.search(rf"(?<![a-z0-9_]){re.escape(kw)}(?![a-z0-9_])", haystack))
    return kw in haystack


def classify_project(
    cwd_or_workspace: object = "",
    title: str = "",
    text: str = "",
    custom_keywords: Optional[Dict[str, List[str]]] = None,
) -> str:
    """Classify a session/task into one of the Worklog Studio project IDs."""
    title_l = (title or "").lower()
    text_l = (text or "").lower()
    combined = f"{title_l}\n{text_l}"

    # Priority 0: Explicit conversation-title project markers override incidental workspace/turn words
    if any(k in title_l for k in ("worklog", "work log", "工作记录", "日报系统", "lemer agent bot", "门户登录")):
        return "misc"
    if any(k in title_l for k in ("ngsproxy", "ngs proxy", "office-proxy", "office proxy")):
        return "ngs-proxy"
    if "andsee" in title_l and "tiktok" not in title_l and "发布" not in title_l:
        return "andsee"
    if any(k in title_l for k in ("tk发布排班台", "tk发布排版台")):
        return "tk-schedule"

    # Priority 1: Explicit workspace / cwd directory match
    ws_paths = _normalize_workspaces(cwd_or_workspace)
    ws_match = _match_workspace(ws_paths)
    if ws_match:
        # Special guard: if workspace is TK发布排班台 but conversation is explicitly about worklog-studio,
        # keep worklog in misc rather than polluting tk-schedule.
        if ws_match == "tk-schedule" and ("worklog-studio" in combined or "worklog studio" in combined or "work log" in combined):
            return "misc"
        return ws_match

    # Special rule: account/QR/VPN provisioning in chat/misc -> misc unless NGSProxy code development
    has_ngs_dev = any(_keyword_present(kw, combined) for kw in _NGS_DEV_KEYWORDS)
    if not has_ngs_dev:
        if any(_keyword_present(kw, combined) for kw in _MISC_STRONG_KEYWORDS):
            return "misc"
        if ("vpn" in combined or "账号" in combined) and any(
            kw in combined for kw in _MISC_PROVISIONING_KEYWORDS
        ):
            return "misc"

    # Priority 2: Title & content keyword scoring
    keyword_map = _build_keyword_map(custom_keywords)
    scores: Dict[str, int] = {}
    for pid, keywords in keyword_map.items():
        score = 0
        for kw in keywords:
            if _keyword_present(kw, title_l):
                score += 3
            elif _keyword_present(kw, text_l):
                score += 1
        if score > 0:
            scores[pid] = score

    if not scores:
        return "misc"

    # Priority order tie-breaker matching SPEC.md order
    order = ["tk-schedule", "andsee", "ngs-proxy", "case", "misc"]
    best_pid = max(
        scores.keys(),
        key=lambda pid: (scores[pid], -(order.index(pid) if pid in order else 50)),
    )
    return best_pid


def classify_category(title: str = "", text: str = "") -> str:
    """Classify a task into one of feature|bugfix|optimize|ops|research|report|misc."""
    combined = f"{title or ''}\n{text or ''}".lower()
    if not combined.strip():
        return "misc"
    if "heartbeat" in combined or "linktree" in combined:
        return "ops"

    title_l = (title or "").lower()
    for category, keywords in _CATEGORY_RULES:
        if any(_keyword_present(kw, title_l) for kw in keywords):
            return category
    for category, keywords in _CATEGORY_RULES:
        if any(_keyword_present(kw, combined) for kw in keywords):
            return category
    return "misc"


def resolve_project_id(
    project_ref: str,
    projects: Optional[List[Dict[str, object]]] = None,
) -> str:
    """Resolve a user-supplied project ID, display name, or alias to canonical project_id."""
    raw = (project_ref or "").strip()
    if not raw:
        return "misc"
    lowered = raw.lower()

    if projects:
        for proj in projects:
            pid = str(proj.get("id", "")).strip()
            pname = str(proj.get("name", "")).strip()
            if pid and (pid.lower() == lowered or pname.lower() == lowered):
                return pid

    if lowered in _PROJECT_ALIASES:
        return _PROJECT_ALIASES[lowered]

    # Fallback partial match against defaults
    for pid, alias_target in _PROJECT_ALIASES.items():
        if lowered == pid:
            return alias_target
    return lowered if lowered in {"tk-schedule", "andsee", "ngs-proxy", "case", "misc"} else "misc"

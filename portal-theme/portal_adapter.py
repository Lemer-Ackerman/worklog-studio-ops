"""Read-only portal adapter; authentication belongs to portal.Handler.do_GET."""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from reading import article_json, render as reading_page
from safeurl import Problem
from zhicang_web import page

CSP = (
    "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; "
    "img-src 'self' data:; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
)


class Sources(os.PathLike):
    def __init__(self, settings: dict):
        self.root = Path(settings["vault"])
        self.files = {
            "channels.md": Path(settings["channels"]),
            "capabilities.json": Path(settings["capabilities"]),
        }

    def __fspath__(self) -> str:
        return str(self.root)

    def __truediv__(self, name: str) -> Path:
        return self.files[name] if name in self.files else self.root / name


def api_response(target: str, settings: dict):
    req = urlsplit(target)
    status, payload = article_json(settings, req.path)
    return (
        status,
        json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        "application/json; charset=utf-8",
        [("Cache-Control", "private, no-store")],
    )


def response(target: str, settings: dict):
    request = urlsplit(target)
    path = "/zhicang/knowledge" if request.path in ("/zhicang", "/zhicang/") else request.path
    is_learn = path == "/learn" or path.startswith("/learn/chapter/")
    is_half_open = False
    try:
        query = parse_qs(request.query)
        if path in ("/learn", "/zhicang/knowledge", "/zhicang/note") or path.startswith(("/learn/chapter/", "/zhicang/note/")):
            body, is_half_open = reading_page(settings, path, query)
        else:
            body = page(Sources(settings), path, query)
        status = 200
    except LookupError:
        body, status = '<div class="standalone-col"><div class="empty-state"><h3>页面不存在</h3><p><a class="btn-primary" href="/zhicang/knowledge">返回知藏精选</a></p></div></div>', 404
    except Problem as error:
        if error.code == "not_found":
            body, status = '<div class="standalone-col"><div class="empty-state"><h3>记录不存在</h3><p><a class="btn-primary" href="/zhicang/knowledge">返回知藏精选</a></p></div></div>', 404
        else:
            body, status = '<div class="standalone-col"><div class="empty-state"><h3>资料暂不可读</h3></div></div>', 503
    except Exception:
        body, status = '<div class="standalone-col"><div class="empty-state"><h3>资料暂不可读</h3></div></div>', 503

    picks_sel = "false" if is_learn else "true"
    learn_sel = "true" if is_learn else "false"
    body_cls = ' class="is-half-open"' if is_half_open else ""
    page_title = "AI 学习专区 · LEMER // WORKSPACE" if is_learn else "知藏精选 · LEMER // WORKSPACE"

    topbar = (
        '<header class="topbar"><div class="topbar-inner">'
        '<a class="brand" href="/">'
        '<svg class="brand-mark" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">'
        '<polygon points="8 1.5 14.5 8 8 14.5 1.5 8"/>'
        '</svg>'
        '<span>LEMER</span><span class="brand-sep">//</span><span>WORKSPACE</span></a>'
        '<nav class="seg-nav" id="main-nav" role="tablist" aria-label="主导航">'
        '<span class="seg-slider" aria-hidden="true"></span>'
        '<a class="seg-btn" role="tab" aria-selected="false" href="/">主路由</a>'
        '<a class="seg-btn" role="tab" aria-selected="false" href="/worklog/">工作记录</a>'
        '<a class="seg-btn" role="tab" aria-selected="false" href="/bot/tasks">任务中心</a>'
        '<a class="seg-btn" role="tab" aria-selected="false" href="/bot/reports">报告台</a>'
        f'<a class="seg-btn" role="tab" aria-selected="{picks_sel}" href="/zhicang/knowledge">知藏精选</a>'
        f'<a class="seg-btn" role="tab" aria-selected="{learn_sel}" href="/learn">AI 学习</a>'
        "</nav>"
        '<div class="topbar-right">'
        '<span class="clock" id="clock">--:--:--</span>'
        '<button class="theme-btn tip-left" type="button" id="theme-toggle" aria-label="切换明暗主题" data-tip="切换主题">'
        '<span class="theme-ic" aria-hidden="true">'
        '<svg class="ic-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>'
        '<svg class="ic-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>'
        '</span></button>'
        '<a class="theme-btn tip-left" href="https://github.com/Lemer-Ackerman" target="_blank" rel="noopener noreferrer" aria-label="GitHub" data-tip="GitHub">'
        '<svg class="gh-ic" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0 1 12 6.844a9.59 9.59 0 0 1 2.504.337c1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.02 10.02 0 0 0 22 12.017C22 6.484 17.522 2 12 2z"/></svg>'
        '</a></div></div></header>'
    )

    document = (
        f'<!doctype html><html lang="zh-CN" data-theme="light"><head>'
        f'<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        f'<meta name="color-scheme" content="light dark"><title>{page_title}</title>'
        f'<link rel="stylesheet" href="/_reading.css">'
        f'<script src="/_reading.js" defer></script></head>'
        f"<body{body_cls}>{topbar}<main class=\"shell\">{body}</main><div class=\"toast\" id=\"toast\" role=\"status\" aria-live=\"polite\"></div></body></html>"
    )
    return (
        status,
        document.encode("utf-8"),
        "text/html; charset=utf-8",
        [("Cache-Control", "private, no-store"), ("Content-Security-Policy", CSP)],
    )

"""Sanitization and prompt-wrapper stripping utilities for Worklog Studio collector."""

from __future__ import annotations

import re

# Proxy credential strings like 1.2.3.4:7183:user:pass or socks5://user:pass@1.2.3.4:1080
_PROXY_URL_RE = re.compile(
    r"\b(?:https?|socks5h?|socks4)://[^\s:@/]+:[^\s@/]+@[^\s/]+(?:/[^\s]*)?",
    re.IGNORECASE,
)
_PROXY_COLON_RE = re.compile(
    r"\b(?:\d{1,3}\.){3}\d{1,3}:\d{2,5}:[^\s:]+:[^\s:]+\b"
)

# API keys, OAuth/PAT tokens, Bearer headers
_KEY_PREFIX_RE = re.compile(
    r"\b(?:"
    r"sk-[A-Za-z0-9_-]{12,}"
    r"|gh[pousr]_[A-Za-z0-9]{16,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|AIza[A-Za-z0-9_-]{20,}"
    r"|xox[baprs]-[A-Za-z0-9-]{12,}"
    r"|AKIA[0-9A-Z]{16}"
    r")\b"
)
_BEARER_RE = re.compile(
    r"\b(Bearer)\s+([A-Za-z0-9._~+/=-]{16,})\b",
    re.IGNORECASE,
)
_KV_SECRET_RE = re.compile(
    r"(?i)\b(password|passwd|secret|token|apikey|api_key|access_key|secret_key|auth_token)"
    r"(\s*[:=]\s*['\"]?)([^\s'\"\n,;\]\}]{6,})(['\"]?)"
)

# PEM private key blocks
_PEM_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.MULTILINE,
)

# Prompt wrappers in Codex / Antigravity logs
_IN_APP_BROWSER_RE = re.compile(
    r"<in-app-browser-context\b[^>]*>[\s\S]*?</in-app-browser-context>",
    re.IGNORECASE,
)
_ADDITIONAL_META_RE = re.compile(
    r"<ADDITIONAL_METADATA>[\s\S]*?</ADDITIONAL_METADATA>",
    re.IGNORECASE,
)
_SYSTEM_MSG_RE = re.compile(
    r"<SYSTEM_MESSAGE>[\s\S]*?</SYSTEM_MESSAGE>",
    re.IGNORECASE,
)
_HEARTBEAT_RE = re.compile(
    r"<heartbeat\b[^>]*>([\s\S]*?)</heartbeat>",
    re.IGNORECASE,
)
_HEARTBEAT_MSG_RE = re.compile(
    r"<message\b[^>]*>([\s\S]*?)</message>",
    re.IGNORECASE,
)
_USER_REQUEST_OPEN_CLOSE_RE = re.compile(
    r"</?USER_REQUEST>",
    re.IGNORECASE,
)
_MY_REQUEST_HEADER_RE = re.compile(r"^\s*##\s*My request:\s*", re.MULTILINE)
_FILES_MENTIONED_RE = re.compile(
    r"(?:^|\n)#\s*Files mentioned by the user:[\s\S]*?(?=\n\s*\n##|\n\s*\n#[^#]|\Z)",
    re.IGNORECASE,
)

_PLACEHOLDER_PREFIXES = (
    "[redacted",
    "<your",
    "<token",
    "<api",
    "<secret",
    "your_",
    "your-",
    "example",
    "changeme",
    "dummy",
    "placeholder",
    "${",
    "{{",
)


def _redact_kv(match: re.Match) -> str:
    key, sep, val, quote = match.group(1), match.group(2), match.group(3), match.group(4)
    lower = val.lower()
    if val.startswith("$") or any(lower.startswith(p) for p in _PLACEHOLDER_PREFIXES):
        return match.group(0)
    return f"{key}{sep}[REDACTED]{quote}"


def sanitize_text(text: str) -> str:
    """Redact proxy credentials, API tokens, secret key-values, and private keys."""
    if not text:
        return ""
    cleaned = _PEM_RE.sub("[REDACTED_PRIVATE_KEY]", text)
    cleaned = _PROXY_URL_RE.sub("[REDACTED_PROXY]", cleaned)
    cleaned = _PROXY_COLON_RE.sub("[REDACTED_PROXY]", cleaned)
    cleaned = _KEY_PREFIX_RE.sub("[REDACTED_KEY]", cleaned)
    cleaned = _BEARER_RE.sub(lambda m: f"{m.group(1)} [REDACTED_TOKEN]", cleaned)
    cleaned = _KV_SECRET_RE.sub(_redact_kv, cleaned)
    return cleaned


def _replace_heartbeat(match: re.Match) -> str:
    inner = match.group(1)
    msg_match = _HEARTBEAT_MSG_RE.search(inner)
    if msg_match:
        return msg_match.group(1).strip()
    return inner.strip()


def strip_prompt_wrappers(text: str) -> str:
    """Remove ambient IDE/browser/system prompt wrappers and extract heartbeat messages."""
    if not text:
        return ""
    cleaned = _IN_APP_BROWSER_RE.sub("", text)
    cleaned = _ADDITIONAL_META_RE.sub("", cleaned)
    cleaned = _SYSTEM_MSG_RE.sub("", cleaned)
    cleaned = _HEARTBEAT_RE.sub(_replace_heartbeat, cleaned)
    cleaned = _USER_REQUEST_OPEN_CLOSE_RE.sub("", cleaned)
    cleaned = _FILES_MENTIONED_RE.sub("\n", cleaned)
    cleaned = _MY_REQUEST_HEADER_RE.sub("", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def sanitize_and_clean(text: str) -> str:
    """Strip prompt wrappers and redact sensitive secrets."""
    return sanitize_text(strip_prompt_wrappers(text))

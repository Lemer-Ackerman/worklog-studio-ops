"""Configuration loader for Worklog Studio backend."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List


def _default_frontend_dir() -> Path:
    return (Path(__file__).resolve().parent.parent / "frontend").resolve()


def _parse_int_env(name: str, default: int, minimum: int = 1) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
        return max(minimum, value)
    except ValueError:
        return default


def _parse_hosts_env(name: str, default: str) -> List[str]:
    raw = os.environ.get(name, default).strip()
    if not raw:
        return [default]
    hosts = [part.strip() for part in raw.split(",") if part.strip()]
    return hosts or [default]


@dataclass
class Config:
    """Runtime configuration populated from environment variables."""

    data_dir: Path = field(default_factory=lambda: Path("./data").resolve())
    frontend_dir: Path = field(default_factory=_default_frontend_dir)
    bind_hosts: List[str] = field(default_factory=lambda: ["127.0.0.1"])
    port: int = 8830
    token_file: str = ""
    api_token_env: str = ""
    llm_url: str = ""
    llm_key_file: str = ""
    llm_key_env: str = ""
    llm_model_raw: str = ""
    cache_max_age_hours: int = 48
    backup_keep_days: int = 14
    max_sync_runs: int = 200
    max_body_bytes: int = 16 * 1024 * 1024

    @classmethod
    def from_env(cls) -> "Config":
        data_raw = os.environ.get("WORKLOG_DATA_DIR", "./data").strip() or "./data"
        fe_raw = os.environ.get("WORKLOG_FRONTEND_DIR", "").strip()
        frontend_dir = Path(fe_raw).resolve() if fe_raw else _default_frontend_dir()

        return cls(
            data_dir=Path(data_raw).resolve(),
            frontend_dir=frontend_dir,
            bind_hosts=_parse_hosts_env("WORKLOG_BIND_HOSTS", "127.0.0.1"),
            port=_parse_int_env("WORKLOG_PORT", 8830, minimum=1),
            token_file=os.environ.get("WORKLOG_TOKEN_FILE", "").strip(),
            api_token_env=os.environ.get("WORKLOG_API_TOKEN", "").strip(),
            llm_url=os.environ.get("WORKLOG_LLM_URL", "").strip(),
            llm_key_file=os.environ.get("WORKLOG_LLM_KEY_FILE", "").strip(),
            llm_key_env=os.environ.get("WORKLOG_LLM_KEY", "").strip(),
            llm_model_raw=os.environ.get("WORKLOG_LLM_MODEL", "").strip(),
            cache_max_age_hours=_parse_int_env("WORKLOG_CACHE_MAX_AGE_HOURS", 48, minimum=1),
            backup_keep_days=_parse_int_env("WORKLOG_BACKUP_KEEP_DAYS", 14, minimum=1),
            max_sync_runs=_parse_int_env("WORKLOG_MAX_SYNC_RUNS", 200, minimum=10),
        )

    @property
    def db_path(self) -> Path:
        return self.data_dir / "worklog.db"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.backups_dir.mkdir(parents=True, exist_ok=True)

    def get_api_token(self) -> str:
        """Read API bearer token at runtime from token file or env fallback."""
        if self.token_file:
            path = Path(self.token_file)
            if path.is_file():
                try:
                    val = path.read_text(encoding="utf-8").strip()
                    if val:
                        return val
                except OSError:
                    pass
        return self.api_token_env

    def get_llm_key(self) -> str:
        """Read LLM API key at runtime from key file or env fallback."""
        if self.llm_key_file:
            path = Path(self.llm_key_file)
            if path.is_file():
                try:
                    val = path.read_text(encoding="utf-8").strip()
                    if val:
                        return val
                except OSError:
                    pass
        return self.llm_key_env

    def get_llm_models(self) -> List[str]:
        """Return ordered list of configured LLM model names."""
        if not self.llm_model_raw:
            return []
        return [m.strip() for m in self.llm_model_raw.split(",") if m.strip()]

    def is_llm_configured(self) -> bool:
        """Return True if an LLM endpoint URL and model (and optional key) are set."""
        return bool(self.llm_url and self.get_llm_models())

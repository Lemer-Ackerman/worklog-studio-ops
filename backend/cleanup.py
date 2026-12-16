"""Maintenance cleanup and backup utility for Worklog Studio."""

from __future__ import annotations

import json
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from .config import Config
from .db import WorklogDB, utc_now_iso

LAST_CLEANUP_FILENAME = "last_cleanup.json"


def dir_size_bytes(directory: Path) -> int:
    total = 0
    if not directory.exists():
        return 0
    for entry in directory.rglob("*"):
        if entry.is_file():
            try:
                total += entry.stat().st_size
            except OSError:
                pass
    return total


def db_total_bytes(db_path: Path) -> int:
    total = 0
    for suffix in ("", "-wal", "-shm"):
        p = Path(f"{db_path}{suffix}")
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def disk_free_mb(path: Path) -> int:
    target = path if path.exists() else path.parent
    usage = shutil.disk_usage(str(target))
    return int(usage.free // (1024 * 1024))


def read_last_cleanup(config: Config) -> Optional[Dict[str, Any]]:
    meta_path = config.cache_dir / LAST_CLEANUP_FILENAME
    if not meta_path.is_file():
        return None
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return None


def get_storage_stats(config: Config) -> Dict[str, Any]:
    config.ensure_dirs()
    return {
        "db_bytes": db_total_bytes(config.db_path),
        "cache_bytes": dir_size_bytes(config.cache_dir),
        "backup_bytes": dir_size_bytes(config.backups_dir),
        "disk_free_mb": disk_free_mb(config.data_dir),
    }


def _prune_old_files(
    directory: Path,
    max_age_seconds: float,
    *,
    exclude_names: Optional[set] = None,
    now_ts: Optional[float] = None,
) -> tuple[int, int]:
    """Delete files older than max_age_seconds; returns (removed_count, freed_bytes)."""
    if not directory.exists():
        return 0, 0
    cutoff = (now_ts if now_ts is not None else time.time()) - max_age_seconds
    excludes = exclude_names or set()
    removed = 0
    freed = 0

    for item in list(directory.iterdir()):
        if item.name in excludes:
            continue
        if item.is_file():
            try:
                st = item.stat()
                if st.st_mtime < cutoff:
                    size = st.st_size
                    item.unlink()
                    removed += 1
                    freed += size
            except OSError:
                pass
        elif item.is_dir():
            sub_removed, sub_freed = _prune_old_files(
                item, max_age_seconds, now_ts=now_ts
            )
            removed += sub_removed
            freed += sub_freed
            try:
                if not any(item.iterdir()):
                    item.rmdir()
            except OSError:
                pass
    return removed, freed


def run_cleanup(
    config: Config,
    db: Optional[WorklogDB] = None,
    *,
    ensure_daily_backup: bool = True,
) -> Dict[str, Any]:
    """Run cache, backup, sync_runs pruning and WAL checkpoint."""
    config.ensure_dirs()
    owns_db = db is None
    if db is None:
        db = WorklogDB(config.db_path)

    try:
        backup_created: Optional[str] = None
        if ensure_daily_backup and config.db_path.is_file():
            today_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
            has_today = any(
                p.name.startswith(f"worklog-{today_tag}") and p.name.endswith(".db")
                for p in config.backups_dir.iterdir()
                if p.is_file()
            )
            if not has_today:
                b_path = db.create_backup(config.backups_dir)
                backup_created = b_path.name

        now_ts = time.time()
        cache_removed, cache_freed = _prune_old_files(
            config.cache_dir,
            config.cache_max_age_hours * 3600.0,
            exclude_names={LAST_CLEANUP_FILENAME},
            now_ts=now_ts,
        )
        backup_removed, backup_freed = _prune_old_files(
            config.backups_dir,
            config.backup_keep_days * 86400.0,
            now_ts=now_ts,
        )
        pruned_runs = db.prune_sync_runs(config.max_sync_runs)
        wal_info = db.wal_checkpoint()

        summary: Dict[str, Any] = {
            "ok": True,
            "ran_at": utc_now_iso(),
            "freed_bytes": cache_freed + backup_freed,
            "removed_files": cache_removed + backup_removed,
            "pruned_runs": pruned_runs,
            "backup_created": backup_created,
            "wal_checkpoint": wal_info,
        }

        meta_path = config.cache_dir / LAST_CLEANUP_FILENAME
        tmp_path = config.cache_dir / f".{LAST_CLEANUP_FILENAME}.tmp"
        tmp_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(str(tmp_path), str(meta_path))
        return summary
    finally:
        if owns_db:
            db.close()


def main() -> None:
    cfg = Config.from_env()
    result = run_cleanup(cfg)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()

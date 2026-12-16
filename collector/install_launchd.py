#!/usr/bin/env python3
"""Generate and optionally install macOS launchd agents and `worklog` CLI wrapper."""

from __future__ import annotations

import argparse
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_AGENTS_DIR = Path.home() / "Library" / "LaunchAgents"
DEFAULT_BIN_DIR = Path.home() / ".local" / "bin"
DEFAULT_LOGS_DIR = Path.home() / ".worklog-studio" / "logs"
DEFAULT_RUNTIME_DIR = Path.home() / ".worklog-studio" / "runtime"


def sync_runtime_collector(
    repo_root: Path,
    runtime_dir: Path = DEFAULT_RUNTIME_DIR,
) -> Path:
    """Copy collector/ outside ~/Documents so macOS launchd TCC does not block execution."""
    src_collector = (repo_root / "collector").resolve()
    dst_collector = runtime_dir / "collector"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    if dst_collector.exists():
        shutil.rmtree(dst_collector)
    shutil.copytree(
        src_collector,
        dst_collector,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tests", "launchd"),
    )
    return runtime_dir


def build_agent_specs(
    repo_root: Path,
    python_bin: str = sys.executable,
    logs_dir: Path = DEFAULT_LOGS_DIR,
    working_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    cli_path = str((repo_root / "collector" / "worklog_cli.py").resolve())
    log_dir_str = str(logs_dir)
    work_dir_str = str((working_dir or repo_root).resolve())

    return [
        {
            "Label": "com.lemer.worklog.presync",
            "ProgramArguments": [python_bin, cli_path, "sync", "--mode", "pre_sync", "--days", "1"],
            "StartCalendarInterval": {"Hour": 18, "Minute": 30},
            "WorkingDirectory": work_dir_str,
            "StandardOutPath": f"{log_dir_str}/presync.log",
            "StandardErrorPath": f"{log_dir_str}/presync.err.log",
            "RunAtLoad": False,
        },
        {
            "Label": "com.lemer.worklog.daily",
            "ProgramArguments": [python_bin, cli_path, "sync", "--mode", "daily_final", "--days", "2"],
            "StartCalendarInterval": {"Hour": 21, "Minute": 0},
            "WorkingDirectory": work_dir_str,
            "StandardOutPath": f"{log_dir_str}/daily.log",
            "StandardErrorPath": f"{log_dir_str}/daily.err.log",
            "RunAtLoad": False,
        },
        {
            "Label": "com.lemer.worklog.cleanup",
            "ProgramArguments": [python_bin, cli_path, "cleanup", "--days", "14"],
            "StartCalendarInterval": {"Weekday": 0, "Hour": 3, "Minute": 30},
            "WorkingDirectory": work_dir_str,
            "StandardOutPath": f"{log_dir_str}/cleanup.log",
            "StandardErrorPath": f"{log_dir_str}/cleanup.err.log",
            "RunAtLoad": False,
        },
    ]


def install_cli_wrapper(
    repo_root: Path,
    bin_dir: Path = DEFAULT_BIN_DIR,
    python_bin: str = sys.executable,
) -> Path:
    """Install ~/.local/bin/worklog executable wrapper pointing to worklog_cli.py."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    wrapper_path = bin_dir / "worklog"
    cli_path = (repo_root / "collector" / "worklog_cli.py").resolve()
    content = (
        "#!/bin/sh\n"
        f'exec "{python_bin}" "{cli_path}" "$@"\n'
    )
    wrapper_path.write_text(content, encoding="utf-8")
    os.chmod(wrapper_path, 0o755)
    return wrapper_path


def write_plists(
    specs: List[Dict[str, Any]],
    agents_dir: Path = DEFAULT_AGENTS_DIR,
    logs_dir: Path = DEFAULT_LOGS_DIR,
) -> List[Path]:
    agents_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []
    for spec in specs:
        plist_path = agents_dir / f"{spec['Label']}.plist"
        with plist_path.open("wb") as fh:
            plistlib.dump(spec, fh)
        written.append(plist_path)
    return written


def load_launchd_agents(plist_paths: List[Path]) -> List[Dict[str, Any]]:
    uid = os.getuid()
    results: List[Dict[str, Any]] = []
    for plist_path in plist_paths:
        label = plist_path.stem
        # Bootout existing job if present (ignore errors when not loaded)
        subprocess.run(
            ["launchctl", "bootout", f"gui/{uid}", str(plist_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        proc = subprocess.run(
            ["launchctl", "bootstrap", f"gui/{uid}", str(plist_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        results.append(
            {
                "label": label,
                "plist": str(plist_path),
                "returncode": proc.returncode,
                "stderr": proc.stderr.strip(),
            }
        )
    return results


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate and install Worklog Studio launchd agents")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write plists to ~/Library/LaunchAgents, install ~/.local/bin/worklog, and load via launchctl",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Directory to write generated plists (default: ~/Library/LaunchAgents when --apply, else ./collector/launchd)",
    )
    parser.add_argument(
        "--bin-dir",
        default=str(DEFAULT_BIN_DIR),
        help="Directory for `worklog` CLI wrapper (default: ~/.local/bin)",
    )
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parent.parent

    if args.apply:
        runtime_root = sync_runtime_collector(repo_root=repo_root)
        work_dir = Path.home() / ".worklog-studio"
        specs = build_agent_specs(repo_root=runtime_root, working_dir=work_dir)
        agents_dir = Path(args.output_dir).expanduser() if args.output_dir else DEFAULT_AGENTS_DIR
        written = write_plists(specs, agents_dir=agents_dir)
        wrapper = install_cli_wrapper(repo_root=runtime_root, bin_dir=Path(args.bin_dir).expanduser())
        loaded = load_launchd_agents(written)
        print(f"Synced runtime collector: {runtime_root}")
        print(f"Installed CLI wrapper: {wrapper}")
        for item in loaded:
            print(f"Loaded {item['label']}: rc={item['returncode']} {item['stderr']}")
    else:
        specs = build_agent_specs(repo_root=repo_root)
        out_dir = Path(args.output_dir).expanduser() if args.output_dir else (repo_root / "collector" / "launchd")
        written = write_plists(specs, agents_dir=out_dir)
        for p in written:
            print(f"Generated plist (dry-run): {p}")
        print("Run with --apply to install into ~/Library/LaunchAgents and ~/.local/bin/worklog.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

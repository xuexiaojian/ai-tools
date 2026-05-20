#!/usr/bin/env python3
"""Watch whether the daily Longfor cron job has run today.

If the main job has not run after the configured hour, this script runs the
same wrapper once as a catch-up. It checks local state/logs only; it does not
call the Longfor API unless catch-up is needed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

try:
    from longfor_checkin import send_notification
except ModuleNotFoundError:
    from scripts.longfor_checkin import send_notification


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def state_has_today_run(state: dict[str, Any], today: date) -> bool:
    last_run_at = state.get("last_run_at")
    last_result = state.get("last_result")
    if not isinstance(last_run_at, str) or last_result == "too_early":
        return False
    try:
        return datetime.fromisoformat(last_run_at).date() == today
    except ValueError:
        return False


def log_has_today_run(path: Path, today: date) -> bool:
    if not path.exists():
        return False
    marker = f"[{today.isoformat()} "
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if marker in line and "longfor check-in start" in line:
                return True
    except OSError:
        return False
    return False


def notify(args: argparse.Namespace, title: str, message: str) -> None:
    if args.notify:
        send_notification(title, message)


def run_catchup(args: argparse.Namespace) -> int:
    args.log_file.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["LONGFOR_DAILY_LOG_ACTIVE"] = "1"
    env["LONGFOR_DAILY_LOG_FILE"] = str(args.log_file)
    with args.log_file.open("a", encoding="utf-8") as log:
        completed = subprocess.run(
            ["/bin/sh", str(args.job_script)],
            stdout=log,
            stderr=subprocess.STDOUT,
            check=False,
            env=env,
        )
    return completed.returncode


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Watch Longfor cron execution and run catch-up if missed.")
    parser.add_argument("--state-file", type=Path, required=True)
    parser.add_argument("--log-file", type=Path, required=True)
    parser.add_argument("--job-script", type=Path, required=True)
    parser.add_argument("--after-hour", type=int, default=10)
    parser.add_argument("--notify", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    now = datetime.now().astimezone()
    today = now.date()
    print(f"[{now.strftime('%Y-%m-%d %H:%M:%S %Z')}] watchdog start")

    if now.hour < args.after_hour:
        print(f"before watchdog hour {args.after_hour}; skip")
        return 0

    state = load_state(args.state_file)
    if state_has_today_run(state, today) or log_has_today_run(args.log_file, today):
        print("main check-in job already ran today; no catch-up needed")
        return 0

    message = "未检测到今日签到任务执行，开始补跑"
    print(message)
    notify(args, "龙湖签到补跑", message)
    exit_code = run_catchup(args)
    print(f"catch-up exit={exit_code}")
    if exit_code != 0:
        notify(args, "龙湖签到补跑失败", f"exit={exit_code}，请检查 {args.log_file}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

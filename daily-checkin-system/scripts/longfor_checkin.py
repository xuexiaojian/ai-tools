#!/usr/bin/env python3
"""Run Longfor daily check-in with a status precheck.

Command:
    python3 scripts/longfor_checkin.py \
      --page-info-request proxy_data/longfor-page-info-request.json \
      --clock-request proxy_data/longfor-clock-request.json
"""

from __future__ import annotations

import argparse
import json
import ssl
import subprocess
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.error import URLError

try:
    from analyze_har import redact_text
    from replay_request import load_request, replay
except ModuleNotFoundError:
    from scripts.analyze_har import redact_text
    from scripts.replay_request import load_request, replay


SIGNED_STATUS = 20


@dataclass(frozen=True)
class PageInfoSummary:
    code: str | None
    check_date: date
    sign_status: int | None
    received_reward_count: int


@dataclass(frozen=True)
class ClockSummary:
    code: str | None
    is_popup: int | None
    rewards: list[str]


def parse_json_response(body: str) -> dict[str, Any]:
    try:
        value = json.loads(body)
    except json.JSONDecodeError as error:
        raise ValueError(f"response is not JSON: {redact_text(body[:300])}") from error
    if not isinstance(value, dict):
        raise ValueError("response JSON must be an object")
    return value


def response_date(data: dict[str, Any]) -> date:
    current_date_time = data.get("current_date_time")
    if isinstance(current_date_time, str) and current_date_time.isdigit():
        return datetime.fromtimestamp(int(current_date_time) / 1000).date()
    if isinstance(current_date_time, int):
        return datetime.fromtimestamp(current_date_time / 1000).date()
    return date.today()


def matching_sign_status(data: dict[str, Any], check_date: date) -> int | None:
    signs = data.get("seven_days_signs", [])
    if not isinstance(signs, list):
        return None
    for item in signs:
        if not isinstance(item, dict):
            continue
        if (
            item.get("sign_year") == check_date.year
            and item.get("sign_month") == check_date.month
            and item.get("sign_day") == check_date.day
        ):
            status = item.get("sign_status")
            return status if isinstance(status, int) else None
    return None


def summarize_page_info(body: str) -> PageInfoSummary:
    payload = parse_json_response(body)
    data = payload.get("data", {})
    if not isinstance(data, dict):
        data = {}
    check_date = response_date(data)
    rewards = data.get("day_received_rewards", [])
    return PageInfoSummary(
        code=payload.get("code") if isinstance(payload.get("code"), str) else None,
        check_date=check_date,
        sign_status=matching_sign_status(data, check_date),
        received_reward_count=len(rewards) if isinstance(rewards, list) else 0,
    )


def summarize_clock(body: str) -> ClockSummary:
    payload = parse_json_response(body)
    data = payload.get("data", {})
    if not isinstance(data, dict):
        data = {}
    reward_info = data.get("reward_info", [])
    rewards: list[str] = []
    if isinstance(reward_info, list):
        for reward in reward_info:
            if not isinstance(reward, dict):
                continue
            reward_type = reward.get("reward_type")
            reward_num = reward.get("reward_num")
            sign_type = reward.get("sign_type")
            rewards.append(f"type={reward_type},num={reward_num},sign_type={sign_type}")
    is_popup = data.get("is_popup")
    return ClockSummary(
        code=payload.get("code") if isinstance(payload.get("code"), str) else None,
        is_popup=is_popup if isinstance(is_popup, int) else None,
        rewards=rewards,
    )


def is_signed(summary: PageInfoSummary) -> bool:
    return summary.sign_status == SIGNED_STATUS or summary.received_reward_count > 0


def print_page_info(prefix: str, status: int, summary: PageInfoSummary) -> None:
    print(
        f"{prefix}: HTTP {status} code={summary.code} date={summary.check_date.isoformat()} "
        f"sign_status={summary.sign_status} received_rewards={summary.received_reward_count}"
    )


def print_clock(status: int, summary: ClockSummary) -> None:
    reward_text = ";".join(summary.rewards) if summary.rewards else "none"
    print(f"clock: HTTP {status} code={summary.code} is_popup={summary.is_popup} rewards={reward_text}")


def ssl_context_from_args(args: argparse.Namespace) -> ssl.SSLContext | None:
    if args.insecure:
        return ssl._create_unverified_context()
    if args.ca_file:
        return ssl.create_default_context(cafile=str(args.ca_file))
    return None


def run_request(path: Path, timeout: int, ssl_context: ssl.SSLContext | None) -> tuple[int, str]:
    return replay(load_request(path), timeout=timeout, ssl_context=ssl_context)


def load_state(path: Path | None) -> dict[str, Any]:
    if path is None or not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def save_state(path: Path | None, state: dict[str, Any]) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def applescript_string(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def send_notification(title: str, message: str) -> None:
    script = f"display notification {applescript_string(message)} with title {applescript_string(title)}"
    try:
        subprocess.run(
            ["/usr/bin/osascript", "-e", script],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        print(f"notification failed: {error}", file=sys.stderr)


def notify_once(args: argparse.Namespace, state: dict[str, Any], key: str, title: str, message: str) -> None:
    if not args.notify:
        return
    today_key = date.today().isoformat()
    if state.get(key) == today_key:
        print(f"notification skipped: {key} already sent for {today_key}")
        return
    send_notification(title, message)
    state[key] = today_key
    print(f"notification sent: {title} - {message}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Longfor daily check-in with a page-info precheck.")
    parser.add_argument("--page-info-request", type=Path, required=True)
    parser.add_argument("--clock-request", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--ca-file", type=Path, help="CA bundle path for TLS verification.")
    parser.add_argument("--insecure", action="store_true", help="Disable TLS certificate verification.")
    parser.add_argument("--state-file", type=Path, help="State file used to avoid duplicate daily notifications.")
    parser.add_argument("--notify", action="store_true", help="Send a macOS notification for daily success/failure.")
    parser.add_argument("--start-hour", type=int, default=0, help="Skip check-in attempts before this local hour.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    ssl_context = ssl_context_from_args(args)
    state = load_state(args.state_file)
    now = datetime.now().astimezone()
    state["last_run_at"] = now.isoformat(timespec="seconds")

    if now.hour < args.start_hour:
        print(f"before start hour {args.start_hour}; skip")
        state["last_result"] = "too_early"
        save_state(args.state_file, state)
        return 0

    try:
        pre_status, pre_body = run_request(args.page_info_request, args.timeout, ssl_context)
        pre_summary = summarize_page_info(pre_body)
        print_page_info("precheck", pre_status, pre_summary)
        if is_signed(pre_summary):
            print("already signed; skip clock")
            state["last_result"] = "already_signed"
            state["last_signed_date"] = pre_summary.check_date.isoformat()
            notify_once(
                args,
                state,
                "success_notification_date",
                "龙湖签到已完成",
                f"{pre_summary.check_date.isoformat()} 已签到，奖励记录 {pre_summary.received_reward_count} 条",
            )
            save_state(args.state_file, state)
            return 0

        clock_status, clock_body = run_request(args.clock_request, args.timeout, ssl_context)
        clock_summary = summarize_clock(clock_body)
        print_clock(clock_status, clock_summary)
        if not (200 <= clock_status < 300):
            state["last_result"] = "clock_http_error"
            notify_once(args, state, "failure_notification_date", "龙湖签到未完成", f"clock HTTP {clock_status}")
            save_state(args.state_file, state)
            return 1

        post_status, post_body = run_request(args.page_info_request, args.timeout, ssl_context)
        post_summary = summarize_page_info(post_body)
        print_page_info("postcheck", post_status, post_summary)
        if is_signed(post_summary):
            state["last_result"] = "signed"
            state["last_signed_date"] = post_summary.check_date.isoformat()
            reward_text = "; ".join(clock_summary.rewards) if clock_summary.rewards else "无弹窗奖励明细"
            notify_once(args, state, "success_notification_date", "龙湖签到成功", reward_text)
            save_state(args.state_file, state)
            return 0

        state["last_result"] = "postcheck_unsigned"
        notify_once(args, state, "failure_notification_date", "龙湖签到未完成", "clock 后复查仍未签到")
        save_state(args.state_file, state)
        return 1
    except (URLError, OSError, ValueError) as error:
        print(f"Check-in failed: {error}", file=sys.stderr)
        state["last_result"] = "error"
        state["last_error"] = str(error)
        notify_once(args, state, "failure_notification_date", "龙湖签到检查失败", str(error)[:120])
        save_state(args.state_file, state)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

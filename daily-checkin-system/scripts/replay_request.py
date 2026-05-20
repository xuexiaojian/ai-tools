#!/usr/bin/env python3
"""Replay a captured HTTP request stored as JSON.

Command:
    python3 scripts/replay_request.py proxy_data/longfor-clock-request.json

The JSON can be produced by scripts/extract_har_request.py with
--include-secrets. Keep that JSON outside the repository or under an ignored
local secret directory such as proxy_data/.
"""

from __future__ import annotations

import argparse
import json
import ssl
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

try:
    from analyze_har import redact_text, redact_value
except ModuleNotFoundError:
    from scripts.analyze_har import redact_text, redact_value


BLOCKED_REQUEST_HEADERS = {
    "accept-encoding",
    "connection",
    "content-length",
    "host",
}


def load_request(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict):
        raise ValueError("request JSON must be an object")
    return data


def filtered_headers(headers: dict[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for name, value in headers.items():
        if name.lower() in BLOCKED_REQUEST_HEADERS:
            continue
        result[str(name)] = str(value)
    return result


def sanitized_headers(headers: dict[str, Any]) -> dict[str, str]:
    return {str(name): redact_value(str(name), str(value)) for name, value in headers.items()}


def replay(request_data: dict[str, Any], timeout: int, ssl_context: ssl.SSLContext | None) -> tuple[int, str]:
    method = str(request_data.get("method", "POST")).upper()
    url = str(request_data["url"])
    body = request_data.get("body", "")
    body_bytes = body.encode("utf-8") if isinstance(body, str) and body else None
    headers = filtered_headers(request_data.get("headers", {}))
    request = Request(url=url, data=body_bytes, headers=headers, method=method)
    try:
        with urlopen(request, timeout=timeout, context=ssl_context) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except HTTPError as error:
        return error.code, error.read().decode("utf-8", errors="replace")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Replay a captured request JSON.")
    parser.add_argument("request_json", type=Path)
    parser.add_argument("--timeout", type=int, default=20)
    parser.add_argument("--dry-run", action="store_true", help="Print sanitized request and do not send it.")
    parser.add_argument("--ca-file", type=Path, help="CA bundle path for TLS verification.")
    parser.add_argument("--insecure", action="store_true", help="Disable TLS certificate verification.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    request_data = load_request(args.request_json)
    if args.dry_run:
        print(
            json.dumps(
                {
                    "method": request_data.get("method"),
                    "url": request_data.get("url"),
                    "headers": sanitized_headers(request_data.get("headers", {})),
                    "body": redact_text(str(request_data.get("body", ""))),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    ssl_context = None
    if args.insecure:
        ssl_context = ssl._create_unverified_context()
    elif args.ca_file:
        ssl_context = ssl.create_default_context(cafile=str(args.ca_file))

    try:
        status, body = replay(request_data, timeout=args.timeout, ssl_context=ssl_context)
    except URLError as error:
        print(f"Request failed: {error}", file=sys.stderr)
        return 2

    print(f"HTTP {status}")
    print(redact_text(body))
    return 0 if 200 <= status < 300 else 1


if __name__ == "__main__":
    raise SystemExit(main())

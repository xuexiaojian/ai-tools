#!/usr/bin/env python3
"""Extract one request from a HAR file into a replayable JSON file.

Examples:
    python3 scripts/extract_har_request.py flow.har \
      --path /lmarketing-task-api-mvc-prod/openapi/task/v1/signature/clock

    python3 scripts/extract_har_request.py flow.har \
      --path /lmarketing-task-api-mvc-prod/openapi/task/v1/signature/clock \
      --include-secrets \
      --output proxy_data/longfor-clock-request.json

By default sensitive header values are redacted. Use --include-secrets only when
writing to a private local path outside the repository or an ignored local
secret directory such as proxy_data/.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from analyze_har import body_text, redact_value, response_text


def load_entries(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    entries = data.get("log", {}).get("entries", [])
    if not isinstance(entries, list):
        raise ValueError(f"{path} is not a valid HAR: log.entries must be a list")
    return entries


def headers_dict(headers: Any, include_secrets: bool) -> dict[str, str]:
    if not isinstance(headers, list):
        return {}
    result: dict[str, str] = {}
    for item in headers:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        value = str(item.get("value", ""))
        if not name:
            continue
        result[name] = value if include_secrets else redact_value(name, value)
    return result


def extract_request(
    entries: list[dict[str, Any]],
    path_substring: str,
    method: str,
    include_secrets: bool,
) -> dict[str, Any]:
    matches: list[dict[str, Any]] = []
    for entry in entries:
        request = entry.get("request", {})
        if not isinstance(request, dict):
            continue
        url = str(request.get("url", ""))
        parsed = urlsplit(url)
        request_method = str(request.get("method", "")).upper()
        if method != "ANY" and request_method != method:
            continue
        if path_substring not in parsed.path:
            continue
        matches.append(entry)

    if not matches:
        raise ValueError(f"No request matched method={method} path={path_substring!r}")

    entry = matches[-1]
    request = entry.get("request", {})
    response = entry.get("response", {})
    parsed = urlsplit(str(request.get("url", "")))
    return {
        "method": str(request.get("method", "")).upper(),
        "url": str(request.get("url", "")),
        "host": parsed.netloc,
        "path": parsed.path,
        "headers": headers_dict(request.get("headers", []), include_secrets),
        "body": body_text(request),
        "captured_response_preview": response_text(response)[:1000],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract one request from a HAR file.")
    parser.add_argument("har", type=Path)
    parser.add_argument("--path", required=True, help="Path substring to match.")
    parser.add_argument("--method", default="POST", help="HTTP method to match, or ANY.")
    parser.add_argument("--include-secrets", action="store_true", help="Keep token/cookie header values.")
    parser.add_argument("--output", type=Path, help="Output JSON path. Defaults to stdout.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    request = extract_request(
        load_entries(args.har),
        path_substring=args.path,
        method=args.method.upper(),
        include_secrets=args.include_secrets,
    )
    text = json.dumps(request, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote {args.output}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

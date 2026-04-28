#!/usr/bin/env python3
"""Compare pre/post sign-in HAR files and rank likely execution APIs.

Commands:
    python3 scripts/analyze_har.py before-signin.har after-signin.har
    python3 scripts/analyze_har.py full-signin-flow.har

The script is dependency-free and intentionally conservative: it only prints
sanitized request/response snippets, with known token-like fields redacted.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


SENSITIVE_KEYS = {
    "authorization",
    "cookie",
    "set-cookie",
    "token",
    "x-lf-usertoken",
    "x-lf-dxrisk-token",
    "x-gaia-api-key",
}

SENSITIVE_KEY_RE = re.compile(
    r'("?(?:authorization|cookie|token|x-lf-usertoken|x-lf-dxrisk-token|x-gaia-api-key)"?\s*[:=]\s*)'
    r'("[^"]*"|[^,&}\s]+)',
    re.IGNORECASE,
)

VOLATILE_QUERY_KEYS = {
    "_",
    "cache",
    "callback",
    "nonce",
    "r",
    "random",
    "t",
    "timestamp",
    "ts",
}

POSITIVE_KEYWORDS = {
    "sign": 5,
    "checkin": 5,
    "clock": 6,
    "receive": 5,
    "reward": 4,
    "finish": 4,
    "complete": 4,
    "execute": 4,
    "commit": 4,
    "task": 3,
    "activity": 2,
    "signature": 2,
}

KNOWN_NON_EXECUTION_PATTERNS = {
    "page-info": -6,
    "getpagedata": -3,
    "verify-token": -3,
}


@dataclass(frozen=True)
class Candidate:
    score: int
    reasons: list[str]
    method: str
    url: str
    status: int | None
    request_headers: dict[str, str]
    request_body_preview: str
    response_body_preview: str


def load_har(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    entries = data.get("log", {}).get("entries", [])
    if not isinstance(entries, list):
        raise ValueError(f"{path} is not a valid HAR: log.entries must be a list")
    return entries


def request_of(entry: dict[str, Any]) -> dict[str, Any]:
    request = entry.get("request", {})
    return request if isinstance(request, dict) else {}


def response_of(entry: dict[str, Any]) -> dict[str, Any]:
    response = entry.get("response", {})
    return response if isinstance(response, dict) else {}


def sanitize_key(name: str) -> str:
    return name.strip().lower()


def is_sensitive_key(name: str) -> bool:
    lower_name = sanitize_key(name)
    return lower_name in SENSITIVE_KEYS or lower_name.endswith("token")


def redact_value(name: str, value: str) -> str:
    if is_sensitive_key(name):
        return "<redacted>"
    return redact_text(value)


def redact_text(text: str) -> str:
    return SENSITIVE_KEY_RE.sub(lambda match: f"{match.group(1)}<redacted>", text)


def sanitize_url(url: str) -> str:
    parts = urlsplit(url)
    query_pairs = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        query_pairs.append((key, "<redacted>" if is_sensitive_key(key) else value))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query_pairs), parts.fragment))


def normalize_url_for_signature(url: str) -> str:
    parts = urlsplit(url)
    query_pairs = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        if key.lower() in VOLATILE_QUERY_KEYS:
            continue
        query_pairs.append((key, "<sensitive>" if is_sensitive_key(key) else value))
    query_pairs.sort()
    return urlunsplit(
        (
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path,
            urlencode(query_pairs),
            "",
        )
    )


def body_text(request: dict[str, Any]) -> str:
    post_data = request.get("postData", {})
    if not isinstance(post_data, dict):
        return ""
    text = post_data.get("text", "")
    return text if isinstance(text, str) else ""


def decode_har_text(text: str, encoding: str | None) -> str:
    if encoding != "base64":
        return text
    try:
        return base64.b64decode(text).decode("utf-8", errors="replace")
    except Exception:
        return text


def response_text(response: dict[str, Any]) -> str:
    content = response.get("content", {})
    if not isinstance(content, dict):
        return ""
    text = content.get("text", "")
    if not isinstance(text, str):
        return ""
    encoding = content.get("encoding")
    return decode_har_text(text, encoding if isinstance(encoding, str) else None)


def preview(text: str, limit: int) -> str:
    redacted = redact_text(text)
    if len(redacted) <= limit:
        return redacted
    return redacted[:limit] + "...<truncated>"


def request_signature(entry: dict[str, Any]) -> tuple[str, str, str]:
    request = request_of(entry)
    method = str(request.get("method", "")).upper()
    url = normalize_url_for_signature(str(request.get("url", "")))
    body = redact_text(body_text(request))
    return method, url, body


def headers_dict(request: dict[str, Any]) -> dict[str, str]:
    headers = request.get("headers", [])
    if not isinstance(headers, list):
        return {}
    output: dict[str, str] = {}
    for item in headers:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        value = str(item.get("value", ""))
        if not name:
            continue
        output[name] = redact_value(name, value)
    return output


def matches_filters(entry: dict[str, Any], domains: list[str], method: str) -> bool:
    request = request_of(entry)
    request_method = str(request.get("method", "")).upper()
    url = str(request.get("url", ""))
    host_and_path = urlsplit(url).netloc.lower() + urlsplit(url).path.lower()
    if method != "ANY" and request_method != method:
        return False
    return any(domain.lower() in host_and_path for domain in domains)


def score_entry(entry: dict[str, Any]) -> tuple[int, list[str]]:
    request = request_of(entry)
    haystack = (
        str(request.get("url", ""))
        + "\n"
        + body_text(request)
        + "\n"
        + response_text(response_of(entry))
    ).lower()
    score = 0
    reasons: list[str] = []

    for keyword, value in POSITIVE_KEYWORDS.items():
        if keyword in haystack:
            score += value
            reasons.append(f"+{value} keyword:{keyword}")

    for pattern, value in KNOWN_NON_EXECUTION_PATTERNS.items():
        if pattern in haystack:
            score += value
            reasons.append(f"{value} known_non_execution:{pattern}")

    return score, reasons


def analyze_entries(
    before_entries: list[dict[str, Any]],
    after_entries: list[dict[str, Any]],
    domains: list[str],
    method: str = "POST",
    preview_limit: int = 1200,
) -> list[Candidate]:
    before_signatures = {request_signature(entry) for entry in before_entries}
    candidates: list[Candidate] = []

    for entry in after_entries:
        if request_signature(entry) in before_signatures:
            continue
        if not matches_filters(entry, domains, method):
            continue

        request = request_of(entry)
        response = response_of(entry)
        score, reasons = score_entry(entry)
        status = response.get("status")
        candidates.append(
            Candidate(
                score=score,
                reasons=reasons,
                method=str(request.get("method", "")).upper(),
                url=sanitize_url(str(request.get("url", ""))),
                status=status if isinstance(status, int) else None,
                request_headers=headers_dict(request),
                request_body_preview=preview(body_text(request), preview_limit),
                response_body_preview=preview(response_text(response), preview_limit),
            )
        )

    return sorted(candidates, key=lambda item: item.score, reverse=True)


def render_markdown(candidates: list[Candidate], limit: int) -> str:
    lines = ["# HAR Diff Candidates", ""]
    if not candidates:
        lines.append("No matching new requests found.")
        return "\n".join(lines)

    for index, candidate in enumerate(candidates[:limit], start=1):
        lines.extend(
            [
                f"## {index}. score={candidate.score} status={candidate.status}",
                "",
                f"- Method: `{candidate.method}`",
                f"- URL: `{candidate.url}`",
                f"- Reasons: {', '.join(candidate.reasons) if candidate.reasons else 'none'}",
                "",
                "Request headers:",
                "",
                "```json",
                json.dumps(candidate.request_headers, ensure_ascii=False, indent=2),
                "```",
                "",
                "Request body preview:",
                "",
                "```text",
                candidate.request_body_preview,
                "```",
                "",
                "Response body preview:",
                "",
                "```text",
                candidate.response_body_preview,
                "```",
                "",
            ]
        )
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Diff before/after HAR files, or inspect one full-flow HAR, and rank likely sign-in APIs."
    )
    parser.add_argument(
        "har_files",
        type=Path,
        nargs="+",
        metavar="har",
        help="Pass one full-flow HAR, or two files: before_har after_har.",
    )
    parser.add_argument("--domain", action="append", default=["longfor", "longhu"], help="Domain/path keyword to keep.")
    parser.add_argument("--method", default="POST", help="HTTP method to keep, or ANY.")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--preview-limit", type=int, default=1200)
    parser.add_argument("--json", action="store_true", help="Print JSON instead of Markdown.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if len(args.har_files) not in {1, 2}:
        raise SystemExit("Expected one full-flow HAR, or two files: before_har after_har")
    before_entries = [] if len(args.har_files) == 1 else load_har(args.har_files[0])
    after_entries = load_har(args.har_files[-1])
    candidates = analyze_entries(
        before_entries,
        after_entries,
        domains=args.domain,
        method=args.method.upper(),
        preview_limit=args.preview_limit,
    )

    if args.json:
        print(json.dumps([asdict(candidate) for candidate in candidates[: args.limit]], ensure_ascii=False, indent=2))
    else:
        print(render_markdown(candidates, args.limit))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

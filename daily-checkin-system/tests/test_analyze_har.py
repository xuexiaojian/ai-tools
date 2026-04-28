import base64
import unittest

from scripts.analyze_har import analyze_entries, normalize_url_for_signature, response_text, sanitize_url


def har_entry(
    url,
    method="POST",
    request_body="{}",
    response_body='{"code":"0000"}',
    headers=None,
    status=200,
):
    return {
        "request": {
            "method": method,
            "url": url,
            "headers": headers or [],
            "postData": {"text": request_body},
        },
        "response": {
            "status": status,
            "content": {"text": response_body},
        },
    }


class AnalyzeHarTest(unittest.TestCase):
    def test_keeps_only_new_matching_post_requests(self):
        before = [
            har_entry("https://gw2c-hw-open.longfor.com/lmarketing-task-api-mvc-prod/openapi/task/v1/signature/page-info")
        ]
        after = before + [
            har_entry("https://gw2c-hw-open.longfor.com/lmarketing-task-api-mvc-prod/openapi/task/v1/reward/receive"),
            har_entry("https://example.com/other"),
            har_entry("https://gw2c-hw-open.longfor.com/path", method="GET"),
        ]

        candidates = analyze_entries(before, after, domains=["longfor"], method="POST")

        self.assertEqual(1, len(candidates))
        self.assertIn("/reward/receive", candidates[0].url)

    def test_ranks_likely_execution_above_known_status_requests(self):
        before = []
        after = [
            har_entry("https://gw2c-hw-open.longfor.com/lmarketing-task-api-mvc-prod/openapi/task/v1/signature/page-info"),
            har_entry("https://gw2c-hw-open.longfor.com/lmarketing-task-api-mvc-prod/openapi/task/v1/reward/receive"),
        ]

        candidates = analyze_entries(before, after, domains=["longfor"], method="POST")

        self.assertIn("/reward/receive", candidates[0].url)
        self.assertGreater(candidates[0].score, candidates[1].score)

    def test_redacts_sensitive_headers_query_and_body(self):
        after = [
            har_entry(
                "https://gw2c-hw-open.longfor.com/path?token=abc&activity_no=123",
                request_body='{"token":"secret","activity_no":"123"}',
                headers=[
                    {"name": "Cookie", "value": "a=b"},
                    {"name": "X-LF-UserToken", "value": "secret"},
                    {"name": "Origin", "value": "https://servicewechat.com"},
                ],
            )
        ]

        candidate = analyze_entries([], after, domains=["longfor"], method="POST")[0]

        self.assertIn("token=%3Credacted%3E", candidate.url)
        self.assertEqual("<redacted>", candidate.request_headers["Cookie"])
        self.assertEqual("<redacted>", candidate.request_headers["X-LF-UserToken"])
        self.assertIn("<redacted>", candidate.request_body_preview)
        self.assertNotIn("secret", candidate.request_body_preview)

    def test_normalizes_volatile_query_keys_for_diff_signature(self):
        first = normalize_url_for_signature("https://x.longfor.com/api?t=1&activity_no=123")
        second = normalize_url_for_signature("https://x.longfor.com/api?t=2&activity_no=123")

        self.assertEqual(first, second)

    def test_sanitizes_sensitive_query_only(self):
        sanitized = sanitize_url("https://x.longfor.com/api?token=abc&activity_no=123")

        self.assertIn("token=%3Credacted%3E", sanitized)
        self.assertIn("activity_no=123", sanitized)

    def test_decodes_base64_response_text(self):
        encoded = base64.b64encode('{"code":"0000"}'.encode()).decode()
        response = {"content": {"text": encoded, "encoding": "base64"}}

        self.assertEqual('{"code":"0000"}', response_text(response))


if __name__ == "__main__":
    unittest.main()

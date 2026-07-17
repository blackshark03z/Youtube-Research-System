from __future__ import annotations

import io
import json
import logging
import unittest

from research_system.shared.logging import build_logger
from research_system.shared.pagination import iter_pages
from research_system.shared.retry import ApiError, RetryPolicy, classify_http_error
from research_system.shared.youtube_api import HttpTransportError, YouTubeApiClient


class ApiRetryPaginationTests(unittest.TestCase):
    def test_01_request_url_and_log_redaction(self):
        stream = io.StringIO()
        logger = build_logger("youtube", stream=stream, level=logging.DEBUG)
        seen: list[str] = []
        client = YouTubeApiClient("real-secret", transport=lambda url, timeout: seen.append(url) or '{"items":[]}', logger=logger)
        client.get("videos", part="snippet", id="abc")
        self.assertIn("key=real-secret", seen[0])
        self.assertNotIn("real-secret", stream.getvalue())

    def test_02_http_error_normalization(self):
        client = YouTubeApiClient("key", retry_policy=RetryPolicy(max_attempts=1), transport=lambda url, timeout: (_ for _ in ()).throw(HttpTransportError(400, "bad request")))
        with self.assertRaises(ApiError) as captured:
            client.get("videos")
        self.assertEqual("malformed_request", captured.exception.category)

    def test_03_api_error_normalization(self):
        body = json.dumps({"error": {"code": 403, "message": "quotaExceeded"}})
        client = YouTubeApiClient("key", retry_policy=RetryPolicy(max_attempts=1), transport=lambda url, timeout: body)
        with self.assertRaises(ApiError) as captured:
            client.get("videos")
        self.assertEqual("quota", captured.exception.category)

    def test_04_retryable_error(self):
        calls = 0
        def transport(url: str, timeout: int) -> str:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise HttpTransportError(429, "rate limited")
            return '{"items":[]}'
        sleeps: list[float] = []
        client = YouTubeApiClient("key", retry_policy=RetryPolicy(max_attempts=2, backoff_seconds=0.5), transport=transport, sleeper=sleeps.append)
        client.get("videos")
        self.assertEqual(2, calls)
        self.assertEqual([0.5], sleeps)

    def test_05_non_retryable_error(self):
        calls = 0
        def transport(url: str, timeout: int) -> str:
            nonlocal calls
            calls += 1
            raise HttpTransportError(400, "bad")
        client = YouTubeApiClient("key", retry_policy=RetryPolicy(max_attempts=4), transport=transport, sleeper=lambda _: None)
        with self.assertRaises(ApiError):
            client.get("videos")
        self.assertEqual(1, calls)

    def test_06_retry_exhaustion_preserves_last_error(self):
        client = YouTubeApiClient("key", retry_policy=RetryPolicy(max_attempts=3, backoff_seconds=0), transport=lambda url, timeout: (_ for _ in ()).throw(HttpTransportError(503, "offline")), sleeper=lambda _: None)
        with self.assertRaises(ApiError) as captured:
            client.get("videos")
        self.assertEqual(3, captured.exception.attempt)
        self.assertEqual("server", captured.exception.category)

    def test_07_injected_sleeper_backoff(self):
        sleeps: list[float] = []
        attempts = 0
        def operation(attempt: int):
            nonlocal attempts
            attempts = attempt
            if attempt < 3:
                raise ApiError("network", "retry", True)
            return "ok"
        result = RetryPolicy(max_attempts=3, backoff_seconds=2).run(operation, sleeper=sleeps.append)
        self.assertEqual("ok", result)
        self.assertEqual([2, 4], sleeps)
        self.assertEqual(3, attempts)

    def test_08_error_classification(self):
        self.assertTrue(classify_http_error(429, "rate").retryable)
        self.assertFalse(classify_http_error(403, "quota exceeded").retryable)
        self.assertFalse(classify_http_error(403, "forbidden").retryable)

    def test_09_pagination_multiple_pages(self):
        pages = {None: {"items": [{"id": "a"}], "nextPageToken": "p2"}, "p2": {"items": [{"id": "b"}]}}
        items, diag = iter_pages(lambda token: pages[token], item_key=lambda item: item["id"])
        self.assertEqual(["a", "b"], [item["id"] for item in items])
        self.assertEqual(2, diag.pages)

    def test_10_pagination_empty_result(self):
        items, diag = iter_pages(lambda token: {"items": []}, item_key=lambda item: item["id"])
        self.assertEqual([], items)
        self.assertEqual(1, diag.pages)

    def test_11_duplicate_pagination_protection(self):
        pages = {None: {"items": [{"id": "a"}], "nextPageToken": "p2"}, "p2": {"items": [{"id": "a"}, {"id": "b"}]}}
        items, diag = iter_pages(lambda token: pages[token], item_key=lambda item: item["id"])
        self.assertEqual(2, len(items))
        self.assertEqual(1, diag.duplicates)

    def test_12_pagination_limits(self):
        items, diag = iter_pages(lambda token: {"items": [{"id": "a"}, {"id": "b"}], "nextPageToken": "again"}, item_key=lambda item: item["id"], max_items=1)
        self.assertEqual(1, len(items))
        self.assertTrue(diag.stopped_by_limit)
        items, diag = iter_pages(lambda token: {"items": [], "nextPageToken": "again"}, item_key=lambda item: item["id"], max_pages=1)
        self.assertTrue(diag.stopped_by_page_limit)


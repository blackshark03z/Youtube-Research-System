from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
import time
from collections.abc import Callable, Mapping
from typing import Any

from ..retry.policy import ApiError, RetryPolicy, classify_http_error
from ..secrets.safety import redact_url


class HttpTransportError(RuntimeError):
    def __init__(self, status_code: int, body: str):
        super().__init__(body)
        self.status_code = status_code
        self.body = body


Transport = Callable[[str, int], str]


class YouTubeApiClient:
    API_BASE = "https://www.googleapis.com/youtube/v3"

    def __init__(self, api_key: str, *, timeout_seconds: int = 30, retry_policy: RetryPolicy | None = None, transport: Transport | None = None, logger: logging.Logger | None = None, user_agent: str = "research-system/0.1.0", sleeper: Callable[[float], None] = time.sleep):
        if not api_key or not api_key.strip():
            raise ValueError("api_key must not be empty")
        self._api_key = api_key.strip()
        self.timeout_seconds = timeout_seconds
        self.retry_policy = retry_policy or RetryPolicy()
        self.transport = transport or self._default_transport
        self.logger = logger or logging.getLogger("research_system.youtube_api")
        self.user_agent = user_agent
        self.sleeper = sleeper
        self.request_count = 0

    def build_url(self, resource: str, params: Mapping[str, Any] | None = None) -> str:
        if not resource or "/" in resource or resource.startswith("."):
            raise ValueError("resource must be a single YouTube API resource name")
        query = dict(params or {})
        query["key"] = self._api_key
        return f"{self.API_BASE}/{resource}?{urllib.parse.urlencode({k: v for k, v in query.items() if v is not None}, doseq=True)}"

    def get(self, resource: str, **params: Any) -> dict[str, Any]:
        url = self.build_url(resource, params)
        self.logger.debug("youtube request url=%s", redact_url(url))

        def operation(attempt: int) -> dict[str, Any]:
            self.request_count += 1
            try:
                body = self.transport(url, self.timeout_seconds)
            except HttpTransportError as exc:
                raise self._classify(exc.status_code, exc.body) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                raise ApiError("network", "YouTube API request failed", True) from exc
            try:
                payload = json.loads(body)
            except json.JSONDecodeError as exc:
                raise ApiError("decode", "YouTube API returned invalid JSON", False) from exc
            if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
                error = payload["error"]
                code = int(error.get("code", 0) or 0)
                message = str(error.get("message", "YouTube API error"))
                raise self._classify(code, message)
            if not isinstance(payload, dict):
                raise ApiError("decode", "YouTube API response must be an object", False)
            return payload

        return self.retry_policy.run(operation, sleeper=self.sleeper)  # type: ignore[return-value]

    @staticmethod
    def _classify(status_code: int, message: str) -> ApiError:
        return classify_http_error(status_code, message)

    def _default_transport(self, url: str, timeout_seconds: int) -> str:
        request = urllib.request.Request(url, headers={"User-Agent": self.user_agent})
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raise HttpTransportError(exc.code, exc.read().decode("utf-8", errors="replace")) from exc

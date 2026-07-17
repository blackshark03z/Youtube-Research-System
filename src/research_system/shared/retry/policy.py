from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable


@dataclass
class ApiError(RuntimeError):
    category: str
    message: str
    retryable: bool = False
    status_code: int | None = None
    attempt: int | None = None

    def __str__(self) -> str:
        suffix = f" (status={self.status_code})" if self.status_code else ""
        return f"{self.category}{suffix}: {self.message}"


def classify_http_error(status_code: int, message: str) -> ApiError:
    lower = message.lower()
    if "quota" in lower or "daily limit" in lower:
        return ApiError("quota", message, False, status_code)
    if "api key not valid" in lower or "keyinvalid" in lower:
        return ApiError("invalid_key", message, False, status_code)
    if status_code == 429:
        return ApiError("rate_limit", message, True, status_code)
    if status_code in {500, 502, 503, 504}:
        return ApiError("server", message, True, status_code)
    if status_code == 400:
        return ApiError("malformed_request", message, False, status_code)
    if status_code == 403:
        return ApiError("forbidden", message, False, status_code)
    return ApiError("http", message, False, status_code)


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 4
    backoff_seconds: float = 2.0
    max_backoff_seconds: float = 16.0

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if self.backoff_seconds < 0:
            raise ValueError("backoff_seconds cannot be negative")

    def backoff_for(self, attempt: int) -> float:
        return min(self.backoff_seconds * (2 ** max(0, attempt - 1)), self.max_backoff_seconds)

    def run(self, operation: Callable[[int], object], *, sleeper: Callable[[float], None] = time.sleep) -> object:
        last_error: ApiError | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                return operation(attempt)
            except ApiError as error:
                error.attempt = attempt
                last_error = error
                if not error.retryable or attempt >= self.max_attempts:
                    raise
                sleeper(self.backoff_for(attempt))
        raise last_error or RuntimeError("retry operation failed without an error")


from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable


def parse_utc(value: str) -> datetime:
    normalized = value.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def to_utc_iso(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class UtcClock:
    def __init__(self, now_fn: Callable[[], datetime] | None = None):
        self._now_fn = now_fn or (lambda: datetime.now(timezone.utc))

    def now(self) -> datetime:
        value = self._now_fn()
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("clock provider must return timezone-aware datetime")
        return value.astimezone(timezone.utc)

    def now_iso(self) -> str:
        return to_utc_iso(self.now())


def age_days(published_at: datetime, anchor_at: datetime) -> float:
    delta: timedelta = anchor_at.astimezone(timezone.utc) - published_at.astimezone(timezone.utc)
    return max(0.0, delta.total_seconds() / 86400.0)


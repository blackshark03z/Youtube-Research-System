from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from ..serialization.json_codec import deterministic_dumps
from ..storage.atomic import atomic_write_json
from ..time.utc import UtcClock, parse_utc


def build_cache_key(namespace: str, context: dict[str, Any]) -> str:
    material = f"{namespace}\n{deterministic_dumps(context, newline=False)}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CacheLookup:
    hit: bool
    value: Any = None
    reason: str = "MISS"


class FileCache:
    def __init__(self, root: Path | str, *, namespace: str, enabled: bool = True, ttl_seconds: int | None = None, clock: UtcClock | None = None):
        self.root = Path(root)
        self.namespace = namespace
        self.enabled = enabled
        self.ttl_seconds = ttl_seconds
        self.clock = clock or UtcClock()
        self.hits = 0
        self.misses = 0
        self.corruptions = 0

    def _path(self, key: str) -> Path:
        return self.root / self.namespace / f"{key}.json"

    def get(self, key: str) -> CacheLookup:
        if not self.enabled:
            self.misses += 1
            return CacheLookup(False, reason="DISABLED")
        path = self._path(key)
        if not path.exists():
            self.misses += 1
            return CacheLookup(False)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload.get("key") != key or "value" not in payload:
                raise ValueError("cache metadata mismatch")
            if self.ttl_seconds is not None:
                created = parse_utc(payload["created_at"])
                if self.clock.now() - created > timedelta(seconds=self.ttl_seconds):
                    self.misses += 1
                    return CacheLookup(False, reason="EXPIRED")
        except (OSError, ValueError, KeyError, json.JSONDecodeError):
            self.corruptions += 1
            self.misses += 1
            return CacheLookup(False, reason="CORRUPT")
        self.hits += 1
        return CacheLookup(True, payload["value"], "HIT")

    def set(self, key: str, value: Any, *, schema_version: str, tool_version: str) -> None:
        if not self.enabled:
            return
        atomic_write_json(self._path(key), {"key": key, "namespace": self.namespace, "created_at": self.clock.now_iso(), "schema_version": schema_version, "tool_version": tool_version, "value": value})

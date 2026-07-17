from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..retry.policy import ApiError
from .client import YouTubeApiClient


class KeyPoolExhausted(RuntimeError):
    pass


def _split_keys(value: str | None) -> list[str]:
    if not value:
        return []
    normalized = value.replace("\r", "\n").replace(",", "\n").replace(";", "\n")
    return [item.strip() for item in normalized.splitlines() if item.strip()]


def resolve_api_keys(
    *,
    explicit: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    config_path: Path | str | None = None,
    legacy_key_file: Path | str | None = "youtube_api_key.txt",
    allow_legacy_file: bool = True,
) -> list[str]:
    env = env or os.environ
    candidates: list[str] = []
    candidates.extend(key.strip() for key in (explicit or []) if key and key.strip())
    candidates.extend(_split_keys(env.get("YOUTUBE_API_KEYS")))
    candidates.extend(_split_keys(env.get("YOUTUBE_API_KEY")))

    configured_path = config_path or env.get("RESEARCH_SYSTEM_CONFIG_FILE")
    if configured_path:
        data = json.loads(Path(configured_path).read_text(encoding="utf-8"))
        value = data.get("youtube_api_keys", data.get("youtube_api_key", []))
        if isinstance(value, str):
            candidates.extend(_split_keys(value))
        elif isinstance(value, list):
            candidates.extend(str(key).strip() for key in value if str(key).strip())

    if allow_legacy_file and legacy_key_file:
        path = Path(legacy_key_file)
        if path.exists():
            for raw in path.read_text(encoding="utf-8-sig").splitlines():
                line = raw.strip()
                if line and not line.startswith("#"):
                    candidates.append(line)

    keys = list(dict.fromkeys(candidates))
    if not keys:
        raise KeyPoolExhausted("YouTube API key pool is not configured")
    return keys


@dataclass(frozen=True)
class RotationEvent:
    from_index: int
    to_index: int
    reason: str


class PooledYouTubeClient:
    ROTATABLE_CATEGORIES = frozenset({"quota", "invalid_key", "rate_limit", "forbidden"})

    def __init__(
        self,
        keys: Sequence[str],
        *,
        start_index: int = 0,
        client_factory: Callable[[str], YouTubeApiClient] = YouTubeApiClient,
    ):
        clean = list(dict.fromkeys(key.strip() for key in keys if key and key.strip()))
        if not clean:
            raise ValueError("key pool must contain at least one key")
        self._keys = clean
        self._index = start_index % len(clean)
        self._factory = client_factory
        self._clients: dict[int, YouTubeApiClient] = {}
        self.rotation_events: list[RotationEvent] = []

    @property
    def size(self) -> int:
        return len(self._keys)

    @property
    def active_index(self) -> int:
        return self._index

    def _client(self, index: int) -> YouTubeApiClient:
        if index not in self._clients:
            self._clients[index] = self._factory(self._keys[index])
        return self._clients[index]

    def get(self, resource: str, **params: Any) -> dict[str, Any]:
        attempted: list[int] = []
        for offset in range(len(self._keys)):
            index = (self._index + offset) % len(self._keys)
            attempted.append(index)
            try:
                payload = self._client(index).get(resource, **params)
                self._index = index
                return payload
            except ApiError as exc:
                if exc.category not in self.ROTATABLE_CATEGORIES:
                    raise
                next_index = (index + 1) % len(self._keys)
                if offset + 1 < len(self._keys):
                    self.rotation_events.append(RotationEvent(index, next_index, exc.category))
        raise KeyPoolExhausted(
            f"YouTube API key pool exhausted after {len(attempted)} bounded attempts"
        )

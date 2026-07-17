from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from research_system.shared.retry.policy import ApiError
from research_system.shared.youtube_api import KeyPoolExhausted, PooledYouTubeClient, resolve_api_keys


class StubClient:
    def __init__(self, key: str, behavior: dict[str, object]):
        self.key = key
        self.behavior = behavior

    def get(self, resource: str, **params):
        value = self.behavior[self.key]
        if isinstance(value, Exception):
            raise value
        return value


class KeyPoolTests(unittest.TestCase):
    def test_source_precedence_and_deduplication(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            config = Path(temp_dir) / "config.json"
            config.write_text(json.dumps({"youtube_api_keys": ["config-a", "shared"]}), encoding="utf-8")
            legacy = Path(temp_dir) / "keys.txt"
            legacy.write_text("legacy-a\n", encoding="utf-8")
            keys = resolve_api_keys(explicit=["explicit-a", "shared"], env={"YOUTUBE_API_KEYS": "env-a,shared", "YOUTUBE_API_KEY": "env-single"}, config_path=config, legacy_key_file=legacy)
            self.assertEqual(["explicit-a", "shared", "env-a", "env-single", "config-a", "legacy-a"], keys)

    def test_bounded_rotation_records_reason(self):
        behavior = {"key-a": ApiError("quota", "quota exhausted"), "key-b": {"items": []}}
        pool = PooledYouTubeClient(["key-a", "key-b"], client_factory=lambda key: StubClient(key, behavior))
        self.assertEqual({"items": []}, pool.get("videos", id="x"))
        self.assertEqual("quota", pool.rotation_events[0].reason)
        self.assertEqual(1, pool.active_index)

    def test_pool_exhaustion_is_explicit(self):
        behavior = {"key-a": ApiError("invalid_key", "bad"), "key-b": ApiError("quota", "spent")}
        pool = PooledYouTubeClient(["key-a", "key-b"], client_factory=lambda key: StubClient(key, behavior))
        with self.assertRaisesRegex(KeyPoolExhausted, "bounded attempts"):
            pool.get("videos", id="x")

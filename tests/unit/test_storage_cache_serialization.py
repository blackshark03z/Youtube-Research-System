from __future__ import annotations

import csv
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from research_system.shared.cache import FileCache, build_cache_key
from research_system.shared.serialization import deterministic_dumps, deterministic_json_bytes, round_trip
from research_system.shared.storage import atomic_write_csv, atomic_write_json, atomic_write_text, read_json, recover_atomic_temps, sha256_bytes, sha256_file
from research_system.shared.time import UtcClock


class StorageCacheSerializationTests(unittest.TestCase):
    def test_01_deterministic_json(self):
        self.assertEqual('{"a":1,"b":2}\n', deterministic_dumps({"b": 2, "a": 1}))

    def test_02_json_round_trip(self):
        value = {"nested": [1, True, None], "text": "xin chao"}
        self.assertEqual(value, round_trip(value))

    def test_03_utf8_serialization(self):
        value = {"text": "lich su Viet Nam"}
        self.assertEqual(value, json.loads(deterministic_json_bytes(value).decode("utf-8")))

    def test_04_atomic_json_write(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "nested" / "data.json"
            atomic_write_json(path, {"b": 2, "a": 1})
            self.assertEqual({"a": 1, "b": 2}, read_json(path))
            self.assertTrue(path.read_text(encoding="utf-8").endswith("\n"))

    def test_05_atomic_csv_write(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "rows.csv"
            atomic_write_csv(path, ["id", "title"], [{"id": "1", "title": "Harbor"}])
            with path.open(encoding="utf-8", newline="") as handle:
                self.assertEqual([{"id": "1", "title": "Harbor"}], list(csv.DictReader(handle)))

    def test_06_atomic_text_write(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "text.md"
            atomic_write_text(path, "hello\n")
            self.assertEqual("hello\n", path.read_text(encoding="utf-8"))

    def test_07_atomic_recovery_removes_only_target_temps(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "data.json"
            stale = Path(temp_dir) / "data.json.dead.tmp"
            unrelated = Path(temp_dir) / "other.json.dead.tmp"
            stale.write_text("partial", encoding="utf-8")
            unrelated.write_text("keep", encoding="utf-8")
            removed = recover_atomic_temps(target)
            self.assertEqual([stale], removed)
            self.assertTrue(unrelated.exists())

    def test_08_checksum(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "data.bin"
            path.write_bytes(b"abc")
            expected = hashlib.sha256(b"abc").hexdigest().upper()
            self.assertEqual(expected, sha256_bytes(b"abc"))
            self.assertEqual(expected, sha256_file(path))

    def test_09_cache_key_is_deterministic(self):
        self.assertEqual(build_cache_key("youtube", {"b": 2, "a": 1}), build_cache_key("youtube", {"a": 1, "b": 2}))

    def test_10_cache_hit_and_miss(self):
        fixed = datetime(2026, 7, 17, 12, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = FileCache(temp_dir, namespace="youtube", clock=UtcClock(lambda: fixed))
            self.assertFalse(cache.get("key").hit)
            cache.set("key", {"value": 1}, schema_version="1.0.0", tool_version="0.1.0")
            self.assertEqual({"value": 1}, cache.get("key").value)
            self.assertEqual(1, cache.hits)

    def test_11_cache_corruption(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = FileCache(temp_dir, namespace="youtube")
            path = Path(temp_dir) / "youtube" / "key.json"
            path.parent.mkdir(parents=True)
            path.write_text("not-json", encoding="utf-8")
            result = cache.get("key")
            self.assertFalse(result.hit)
            self.assertEqual("CORRUPT", result.reason)

    def test_12_cache_disabled(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = FileCache(temp_dir, namespace="youtube", enabled=False)
            cache.set("key", 1, schema_version="1.0.0", tool_version="0.1.0")
            self.assertEqual("DISABLED", cache.get("key").reason)
            self.assertFalse(Path(temp_dir, "youtube", "key.json").exists())

    def test_13_cache_expiration(self):
        current = [datetime(2026, 7, 17, 12, 0, tzinfo=timezone.utc)]
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = FileCache(temp_dir, namespace="youtube", ttl_seconds=10, clock=UtcClock(lambda: current[0]))
            cache.set("key", 1, schema_version="1.0.0", tool_version="0.1.0")
            current[0] += timedelta(seconds=11)
            self.assertEqual("EXPIRED", cache.get("key").reason)


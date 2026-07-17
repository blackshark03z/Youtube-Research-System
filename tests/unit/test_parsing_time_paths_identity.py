from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from research_system.shared.identity import deterministic_id, generated_project_id, generated_run_id, validate_stable_id
from research_system.shared.parsing import duration_to_seconds, extract_video_id, format_duration, parse_datetime, safe_int
from research_system.shared.paths import normalize_relative_path, resolve_within
from research_system.shared.time import UtcClock, age_days, parse_utc, to_utc_iso


class ParsingTimePathIdentityTests(unittest.TestCase):
    def test_01_duration_parser(self):
        self.assertEqual(3723, duration_to_seconds("PT1H2M3S"))
        self.assertEqual(90, duration_to_seconds("PT1M30S"))
        self.assertEqual(86400, duration_to_seconds("P1D"))

    def test_02_malformed_duration(self):
        for value in ("", "1:30", "PT", "P-1D"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    duration_to_seconds(value)

    def test_03_duration_formatter(self):
        self.assertEqual("01:30", format_duration(90))
        self.assertEqual("01:01:01", format_duration(3661))

    def test_04_utc_datetime_parsing(self):
        self.assertEqual("2026-07-17T12:00:00Z", to_utc_iso(parse_datetime("2026-07-17T19:00:00+07:00")))
        self.assertEqual(timezone.utc, parse_utc("2026-07-17T12:00:00Z").tzinfo)

    def test_05_naive_datetime_rejected(self):
        with self.assertRaises(ValueError):
            parse_datetime("2026-07-17T12:00:00")
        with self.assertRaises(ValueError):
            to_utc_iso(datetime(2026, 7, 17, 12, 0, 0))

    def test_06_deterministic_time_provider(self):
        fixed = datetime(2026, 7, 17, 12, 0, tzinfo=timezone.utc)
        clock = UtcClock(lambda: fixed)
        self.assertEqual(fixed, clock.now())
        self.assertEqual("2026-07-17T12:00:00Z", clock.now_iso())

    def test_07_age_calculation(self):
        published = datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc)
        anchor = datetime(2026, 7, 17, 12, 0, tzinfo=timezone.utc)
        self.assertEqual(2.0, age_days(published, anchor))

    def test_08_video_id_extraction(self):
        self.assertEqual("ABC123xyz", extract_video_id("ABC123xyz"))
        self.assertEqual("ABC123xyz", extract_video_id("https://youtu.be/ABC123xyz"))
        self.assertEqual("ABC123xyz", extract_video_id("https://www.youtube.com/watch?v=ABC123xyz&t=1"))

    def test_09_invalid_video_id(self):
        with self.assertRaises(ValueError):
            extract_video_id("https://example.com/not-youtube")

    def test_10_safe_integer_parser(self):
        self.assertEqual(1234, safe_int("1,234"))
        self.assertEqual(7, safe_int("bad", default=7))

    def test_11_stable_id_validation(self):
        self.assertEqual("channel_alpha:1", validate_stable_id("channel_alpha:1"))
        for invalid in ("", "bad/id", "C:\\path", " space"):
            with self.assertRaises(ValueError):
                validate_stable_id(invalid)

    def test_12_deterministic_id_helper(self):
        first = deterministic_id("video", "UC123", "VID123")
        second = deterministic_id("video", "UC123", "VID123")
        self.assertEqual(first, second)
        self.assertNotEqual(first, deterministic_id("video", "UC123", "VID999"))

    def test_13_generated_run_and_project_ids(self):
        anchor = datetime(2026, 7, 17, 12, 0, tzinfo=timezone.utc)
        self.assertEqual("run_market_scan_20260717_120000_fixed", generated_run_id("MARKET_SCAN", anchor, "fixed"))
        self.assertEqual("project_20260717_harbor_machine_fixed", generated_project_id("channel_alpha", "Harbor Machine", anchor, "fixed"))

    def test_14_windows_and_posix_paths(self):
        self.assertEqual("channels/a/content.md", normalize_relative_path("channels\\a\\content.md"))
        self.assertEqual("channels/a/content.md", normalize_relative_path("channels/a/content.md"))
        with tempfile.TemporaryDirectory() as temp_dir:
            self.assertEqual(Path(temp_dir).resolve() / "channels" / "a", resolve_within(temp_dir, "channels/a"))

    def test_15_path_traversal_and_absolute_rejection(self):
        for value in ("../secret", "channels/../../secret", "C:\\secret", "/secret", "\\\\server\\share"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    normalize_relative_path(value)


from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from research_system.competitor_research.video_probe import VideoProbeOptions, run_video_probe
from research_system.discovery.topic_scan import TopicScanOptions, run_topic_scan
from tests.fixtures.youtube_api_fixture import FixtureClient, TARGET_ID


ROOT = Path(__file__).resolve().parents[2]
CANONICAL = ROOT.parent / "canonical_audit_20260717_1918" / "research_system_sources" / "standalone_scripts"
ANCHOR = datetime(2026, 7, 17, 12, 0, 0, tzinfo=timezone.utc)


class FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return ANCHOR if tz else ANCHOR.replace(tzinfo=None)


def load_script(name: str):
    path = CANONICAL / name
    if not path.exists():
        raise unittest.SkipTest(f"external canonical parity source unavailable: {path}")
    spec = importlib.util.spec_from_file_location(f"canonical_{name.replace('.', '_')}", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def file_map(path: Path) -> dict[str, bytes]:
    return {item.name: item.read_bytes() for item in path.iterdir() if item.is_file()}


class Phase4OutputParityTests(unittest.TestCase):
    def test_topic_scan_legacy_outputs_match_canonical_script_exactly(self):
        canonical = load_script("youtube_topic_opportunity_scan.py")
        fixture = FixtureClient()
        canonical.api_get = lambda resource, key, **params: fixture.get(resource, **params)
        canonical.datetime = FrozenDateTime
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "topic"
            argv = ["youtube_topic_opportunity_scan.py", "--query", "fixture topic", "--api-key", "test-key", "--output-dir", str(output)]
            canonical_stdout = io.StringIO()
            with patch.object(sys, "argv", argv), contextlib.redirect_stdout(canonical_stdout), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(0, canonical.main())
            expected = file_map(output)
            for path in output.iterdir():
                path.unlink()
            migrated_stdout = io.StringIO()
            with contextlib.redirect_stdout(migrated_stdout):
                run_topic_scan(fixture, TopicScanOptions(("fixture topic",)), output, anchor=ANCHOR, legacy_output=True)
            self.assertEqual(expected, file_map(output))
            self.assertEqual(canonical_stdout.getvalue(), migrated_stdout.getvalue())

    def test_video_probe_legacy_outputs_match_canonical_script_exactly(self):
        canonical = load_script("youtube_competitor_probe.py")
        fixture = FixtureClient()
        canonical.api_get = lambda resource, key, **params: fixture.get(resource, **params)
        canonical.datetime = FrozenDateTime
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "probe"
            argv = ["youtube_competitor_probe.py", "--video-id", TARGET_ID, "--api-key", "test-key", "--output-dir", str(output)]
            canonical_stdout = io.StringIO()
            with patch.object(sys, "argv", argv), contextlib.redirect_stdout(canonical_stdout), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(0, canonical.main())
            expected = file_map(output)
            for path in output.iterdir():
                path.unlink()
            migrated_stdout = io.StringIO()
            with contextlib.redirect_stdout(migrated_stdout):
                run_video_probe(fixture, VideoProbeOptions(video_id=TARGET_ID), output, anchor=ANCHOR, legacy_output=True)
            self.assertEqual(expected, file_map(output))
            self.assertEqual(canonical_stdout.getvalue(), migrated_stdout.getvalue())

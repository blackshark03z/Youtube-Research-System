from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from research_system.competitor_research.video_probe import VideoProbeOptions, run_video_probe
from research_system.discovery.topic_scan import TopicScanOptions, run_topic_scan
from research_system.shared.schemas import SchemaRegistry
from tests.fixtures.youtube_api_fixture import FixtureClient, TARGET_ID


ROOT = Path(__file__).resolve().parents[2]
ANCHOR = datetime(2026, 7, 17, 12, 0, 0, tzinfo=timezone.utc)


class Phase4CanonicalOutputTests(unittest.TestCase):
    def setUp(self):
        self.registry = SchemaRegistry(ROOT)

    def test_topic_scan_writes_valid_records_and_manifest(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            run_topic_scan(FixtureClient(), TopicScanOptions(("fixture topic",)), output, anchor=ANCHOR)
            manifest = json.loads((output / "research_run_manifest.json").read_text(encoding="utf-8"))
            videos = json.loads((output / "video_candidates.json").read_text(encoding="utf-8"))
            topics = json.loads((output / "topic_candidates.json").read_text(encoding="utf-8"))
            self.assertEqual([], self.registry.validate("research_run_manifest", manifest))
            self.assertEqual([], self.registry.validate("video_candidate", videos[0]))
            self.assertEqual([], self.registry.validate("topic_candidate", topics[0]))
            self.assertEqual("multi_channel", manifest["channel_id"])

    def test_video_probe_writes_valid_records_and_manifest(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            run_video_probe(FixtureClient(), VideoProbeOptions(video_id=TARGET_ID), output, anchor=ANCHOR)
            manifest = json.loads((output / "research_run_manifest.json").read_text(encoding="utf-8"))
            baseline = json.loads((output / "channel_baseline.json").read_text(encoding="utf-8"))
            probe = json.loads((output / "video_probe.json").read_text(encoding="utf-8"))
            self.assertEqual([], self.registry.validate("research_run_manifest", manifest))
            self.assertEqual([], self.registry.validate("channel_baseline", baseline))
            self.assertEqual([], self.registry.validate("video_probe", probe))
            self.assertTrue((output / "competitor_reference.md").exists())

    def test_deterministic_anchor_produces_identical_topic_outputs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            first = Path(temp_dir) / "first"
            second = Path(temp_dir) / "second"
            options = TopicScanOptions(("fixture topic",))
            run_topic_scan(FixtureClient(), options, first, anchor=ANCHOR)
            run_topic_scan(FixtureClient(), options, second, anchor=ANCHOR)
            for name in ("research_run_manifest.json", "video_candidates.json", "topic_candidates.json"):
                self.assertEqual((first / name).read_bytes(), (second / name).read_bytes())

    def test_failed_collection_leaves_failed_manifest(self):
        class FailClient:
            def get(self, resource, **params):
                raise RuntimeError("offline fixture failure")

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            with self.assertRaisesRegex(RuntimeError, "offline fixture failure"):
                run_topic_scan(FailClient(), TopicScanOptions(("fixture topic",)), output, anchor=ANCHOR)
            manifest = json.loads((output / "research_run_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual("FAILED", manifest["run_status"])
            self.assertEqual([], self.registry.validate("research_run_manifest", manifest))

    def test_missing_probe_baseline_is_partial_and_explicit(self):
        class NoBaselineClient(FixtureClient):
            def get(self, resource, **params):
                payload = super().get(resource, **params)
                if resource == "playlistItems":
                    return {"items": [{"contentDetails": {"videoId": TARGET_ID}}]}
                return payload

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            run_video_probe(NoBaselineClient(), VideoProbeOptions(video_id=TARGET_ID), output, anchor=ANCHOR)
            manifest = json.loads((output / "research_run_manifest.json").read_text(encoding="utf-8"))
            probe = json.loads((output / "video_probe.json").read_text(encoding="utf-8"))
            baseline = json.loads((output / "channel_baseline.json").read_text(encoding="utf-8"))
            self.assertEqual("PARTIAL", manifest["run_status"])
            self.assertEqual("INSUFFICIENT_BASELINE", probe["probe_status"])
            self.assertIsNone(baseline)

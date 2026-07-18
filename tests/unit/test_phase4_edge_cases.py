from __future__ import annotations

import copy
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from research_system.competitor_research.video_probe import VideoProbeOptions, run_video_probe
from research_system.competitor_research.video_probe.service import extract_video_id
from research_system.discovery.topic_scan import TopicScanOptions, run_topic_scan
from tests.fixtures.youtube_api_fixture import CHANNEL, CHANNEL_ID, FixtureClient, TARGET_ID, VIDEOS


ANCHOR = datetime(2026, 7, 17, 12, 0, 0, tzinfo=timezone.utc)


class EmptySearchClient(FixtureClient):
    def get(self, resource, **params):
        return {"items": []} if resource == "search" else super().get(resource, **params)


class HiddenSubscriberClient(FixtureClient):
    def get(self, resource, **params):
        if resource == "channels":
            channel = copy.deepcopy(CHANNEL)
            channel["statistics"]["hiddenSubscriberCount"] = True
            channel["statistics"].pop("subscriberCount", None)
            return {"items": [channel]}
        return super().get(resource, **params)


class LeadingDashVideoIdClient(FixtureClient):
    video_id = "-SZI9tVtYLg"

    def get(self, resource, **params):
        if resource == "search":
            return {
                "items": [
                    {"id": {"videoId": self.video_id}, "snippet": VIDEOS[TARGET_ID]["snippet"]},
                    {"id": {"videoId": TARGET_ID}, "snippet": VIDEOS[TARGET_ID]["snippet"]},
                ]
            }
        payload = super().get(resource, **params)
        if resource == "videos" and self.video_id in str(params.get("id", "")).split(","):
            video = copy.deepcopy(VIDEOS[TARGET_ID])
            video["id"] = self.video_id
            payload["items"].append(video)
        return payload


class Phase4EdgeCaseTests(unittest.TestCase):
    def test_multi_query_deduplicates_video_and_preserves_lineage(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            run_topic_scan(FixtureClient(), TopicScanOptions(("alpha", "đề tài beta")), output, anchor=ANCHOR)
            videos = json.loads((output / "video_candidates.json").read_text(encoding="utf-8"))
            self.assertEqual(1, len(videos))
            self.assertEqual(["alpha", "đề tài beta"], videos[0]["query_lineage"])

    def test_empty_search_is_completed_empty_collection(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            run_topic_scan(EmptySearchClient(), TopicScanOptions(("none",)), output, anchor=ANCHOR)
            self.assertEqual([], json.loads((output / "video_candidates.json").read_text(encoding="utf-8")))
            manifest = json.loads((output / "research_run_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual("COMPLETED", manifest["run_status"])

    def test_hidden_subscriber_does_not_invent_ratio(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            run_topic_scan(HiddenSubscriberClient(), TopicScanOptions(("hidden",)), output, anchor=ANCHOR)
            video = json.loads((output / "video_candidates.json").read_text(encoding="utf-8"))[0]
            self.assertIsNone(video["observed_metrics"]["subscriber_count"])
            self.assertIsNone(video["derived_metrics"]["views_per_subscriber"])

    def test_partial_channel_data_keeps_candidate_with_warning_semantics(self):
        class MissingChannelClient(FixtureClient):
            def get(self, resource, **params):
                return {"items": []} if resource == "channels" else super().get(resource, **params)

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            run_topic_scan(MissingChannelClient(), TopicScanOptions(("partial",)), output, anchor=ANCHOR)
            video = json.loads((output / "video_candidates.json").read_text(encoding="utf-8"))[0]
            self.assertEqual("NONE", video["baseline_confidence"])
            self.assertIsNone(video["derived_metrics"]["outlier_score"])

    def test_schema_incompatible_live_video_id_is_explicit_partial(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            run_topic_scan(LeadingDashVideoIdClient(), TopicScanOptions(("live-id",)), output, anchor=ANCHOR)
            videos = json.loads((output / "video_candidates.json").read_text(encoding="utf-8"))
            manifest = json.loads((output / "research_run_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual([TARGET_ID], [video["video_id"] for video in videos])
            self.assertEqual("PARTIAL", manifest["run_status"])
            self.assertEqual([f"VIDEO_ID_OUTSIDE_SCHEMA_1_0_0:{LeadingDashVideoIdClient.video_id}"], manifest["warnings"])

    def test_probe_accepts_full_short_and_raw_video_id(self):
        self.assertEqual(TARGET_ID, extract_video_id(TARGET_ID))
        self.assertEqual(TARGET_ID, extract_video_id(f"https://www.youtube.com/watch?v={TARGET_ID}"))
        self.assertEqual(TARGET_ID, extract_video_id(f"https://youtu.be/{TARGET_ID}"))

    def test_probe_rejects_invalid_url(self):
        with self.assertRaises(ValueError):
            extract_video_id("https://example.com/not-youtube")

    def test_deleted_target_records_failed_manifest(self):
        class DeletedClient(FixtureClient):
            def get(self, resource, **params):
                if resource == "videos" and params.get("id") == TARGET_ID:
                    return {"items": []}
                return super().get(resource, **params)

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            with self.assertRaises(RuntimeError):
                run_video_probe(DeletedClient(), VideoProbeOptions(video_id=TARGET_ID), output, anchor=ANCHOR)
            manifest = json.loads((output / "research_run_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual("FAILED", manifest["run_status"])

    def test_missing_engagement_counts_become_zero_like_legacy(self):
        class MissingCountsClient(FixtureClient):
            def get(self, resource, **params):
                payload = copy.deepcopy(super().get(resource, **params))
                if resource == "videos":
                    for item in payload["items"]:
                        item["statistics"].pop("likeCount", None)
                        item["statistics"].pop("commentCount", None)
                return payload

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir)
            run_video_probe(MissingCountsClient(), VideoProbeOptions(video_id=TARGET_ID), output, anchor=ANCHOR)
            probe = json.loads((output / "video_probe.json").read_text(encoding="utf-8"))
            self.assertEqual(0, probe["observed_metrics"]["likes"])
            self.assertEqual(0, probe["observed_metrics"]["comments"])

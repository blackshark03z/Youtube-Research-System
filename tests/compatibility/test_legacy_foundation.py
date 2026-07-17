from __future__ import annotations

import json
import unittest
from pathlib import Path

from research_system.shared.compatibility import (
    LegacyMappingRegistry,
    deprecation_message,
    import_competitor_dataset_manifest,
    import_legacy_project,
    import_topic_opportunity,
    import_video_probe,
)
from research_system.shared.schemas import SchemaRegistry
from research_system.shared.validation import validate_instance


ROOT = Path(__file__).resolve().parents[2]
TS = "2026-07-17T12:00:00Z"
DOMAIN = json.loads((ROOT / "examples" / "valid" / "channel_profile.json").read_text(encoding="utf-8"))["domain_profile"]


class LegacyFoundationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = SchemaRegistry(ROOT)

    def test_01_topic_opportunity_import(self):
        source = {"topic_group_id": "topic_legacy", "topic": "Legacy Topic", "status": "SHORTLIST", "video_ids": [], "channel_ids": [], "extra_score": 9.2}
        result = import_topic_opportunity(source, channel_id="channel_alpha", domain_profile=DOMAIN, created_at=TS)
        validate_instance(self.registry, result.target_schema, result.payload)
        self.assertEqual(9.2, result.legacy_extra_fields["extra_score"])

    def test_02_legacy_probe_import(self):
        source = {"video_id": "VIDEO12345", "youtube_channel_id": "UC123", "title": "Legacy Video", "views": 1000, "views_per_day": 100, "baseline_id": "baseline_001", "outlier_score": 2.0, "confidence": "HIGH", "old_field": "keep"}
        result = import_video_probe(source, created_at=TS)
        validate_instance(self.registry, result.target_schema, result.payload)
        self.assertEqual("keep", result.legacy_extra_fields["old_field"])

    def test_03_competitor_dataset_manifest_import(self):
        source = {"dataset_id": "dataset_legacy", "collected_at": TS, "dataset_version": "1.0.0", "channels": [], "videos": [], "old_manifest_flag": True}
        result = import_competitor_dataset_manifest(source, channel_id="channel_alpha", research_run_id="run_001", created_at=TS)
        validate_instance(self.registry, result.target_schema, result.payload)
        self.assertTrue(result.legacy_extra_fields["old_manifest_flag"])

    def test_04_yt_input_collector_project_import(self):
        source = {"project_slug": "project_legacy", "channel_slug": "channel_alpha", "youtube_channel_id": "UCALPHA", "status": "READY_FOR_WORKFLOW", "created_at": TS, "workflow_version": "1.0.0", "artifact_index": [], "manual_note": "preserve"}
        result = import_legacy_project(source, domain_profile=DOMAIN, topic_candidate_id="topic_001", created_at=TS)
        validate_instance(self.registry, result.target_schema, result.payload)
        self.assertEqual("preserve", result.legacy_extra_fields["manual_note"])

    def test_05_unknown_status_is_preserved_not_dropped(self):
        source = {"topic_group_id": "topic_legacy", "topic": "Legacy", "status": "OLD_STATUS", "video_ids": [], "channel_ids": []}
        result = import_topic_opportunity(source, channel_id="channel_alpha", domain_profile=DOMAIN, created_at=TS)
        self.assertEqual("OLD_STATUS", result.legacy_extra_fields["original_status"])
        self.assertTrue(result.warnings)

    def test_06_no_silent_data_loss(self):
        source = {"project_slug": "project_legacy", "channel_slug": "channel_alpha", "workflow_version": "1.0.0", "nested_unknown": {"a": [1, 2, 3]}}
        result = import_legacy_project(source, domain_profile=DOMAIN, topic_candidate_id="topic_001", created_at=TS)
        self.assertEqual(source["nested_unknown"], result.legacy_extra_fields["nested_unknown"])

    def test_07_command_mapping_registry(self):
        registry = LegacyMappingRegistry()
        registry.register("youtube_topic_opportunity_scan.py", "Market Discovery")
        registry.register("youtube_competitor_probe.py", "Competitor Research")
        self.assertEqual(("Market Discovery", "PLANNED"), registry.lookup("youtube_topic_opportunity_scan.py"))

    def test_08_deprecation_warning_disabled_until_phase4(self):
        self.assertIsNone(deprecation_message("old", "new"))
        self.assertIn("deprecated", deprecation_message("old", "new", enabled=True) or "")


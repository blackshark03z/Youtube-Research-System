from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from research_system.shared.manifests import artifact_entry, build_research_run_manifest
from research_system.shared.schemas import SchemaRegistry
from research_system.shared.validation.policies import (
    PolicyValidationError,
    enforce_approved_package_identity,
    preserve_operator_verdict,
    validate_instance,
    validate_production_handoff_files,
)


ROOT = Path(__file__).resolve().parents[2]
VALID = ROOT / "examples" / "valid"
INVALID = ROOT / "examples" / "invalid"


def fixture(name: str) -> dict:
    return json.loads((VALID / f"{name}.json").read_text(encoding="utf-8"))


def locked_package() -> dict:
    return {
        "schema_name": "locked_package_reference",
        "schema_version": "1.0.0",
        "created_at": "2026-07-17T12:00:00Z",
        "package_id": "package_001",
        "content_project_id": "project_001",
        "package_version": "1.0.0",
        "primary_title": "Harbor Machine",
        "primary_thumbnail_reference": "thumbnail_001",
        "package_promise": "Promise",
        "first_15_second_proof": "Proof",
        "demand_anchor": "harbor engineering",
        "locked_at": "2026-07-17T12:00:00Z",
        "approval_status": "APPROVED",
    }


class SchemaPolicyManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = SchemaRegistry(ROOT)

    def test_01_schema_registry_lists_23(self):
        self.assertEqual(23, len(self.registry.list_schemas()))
        self.assertEqual("READY", self.registry.readiness())

    def test_02_schema_catalog_integrity(self):
        self.assertEqual([], self.registry.validate_catalog_integrity())

    def test_03_schema_checksum(self):
        record = self.registry.get_record("production_handoff")
        self.assertEqual(record.sha256, self.registry.checksum("production_handoff"))

    def test_04_valid_schema_examples(self):
        paths = sorted(VALID.glob("*.json"))
        self.assertEqual(9, len(paths))
        for path in paths:
            payload = json.loads(path.read_text(encoding="utf-8"))
            validate_instance(self.registry, payload["schema_name"], payload)

    def test_05_invalid_schema_examples(self):
        paths = sorted(INVALID.glob("*.json"))
        self.assertEqual(10, len(paths))
        for path in paths:
            payload = json.loads(path.read_text(encoding="utf-8"))
            with self.subTest(path=path.name):
                with self.assertRaises(PolicyValidationError):
                    validate_instance(self.registry, payload["schema_name"], payload)

    def test_06_empty_baseline_policy(self):
        payload = json.loads((INVALID / "channel_baseline_empty.json").read_text(encoding="utf-8"))
        with self.assertRaisesRegex(PolicyValidationError, "baseline"):
            validate_instance(self.registry, "channel_baseline", payload)

    def test_07_outlier_requires_baseline(self):
        payload = fixture("video_candidate")
        payload["derived_metrics"]["baseline_reference"] = None
        payload["baseline_confidence"] = "NONE"
        with self.assertRaisesRegex(PolicyValidationError, "outlier_score"):
            validate_instance(self.registry, "video_candidate", payload)

    def test_08_operator_verdict_immutable(self):
        existing = fixture("topic_decision_record")
        incoming = deepcopy(existing)
        incoming["operator_verdict"] = "REJECT"
        with self.assertRaisesRegex(PolicyValidationError, "operator_verdict"):
            preserve_operator_verdict(self.registry, existing, incoming)

    def test_09_new_decision_record_can_change_verdict(self):
        existing = fixture("topic_decision_record")
        incoming = deepcopy(existing)
        incoming["decision_record_id"] = "decision_002"
        incoming["operator_verdict"] = "REJECT"
        preserve_operator_verdict(self.registry, existing, incoming)

    def test_10_approved_package_identity_immutable(self):
        existing = locked_package()
        incoming = deepcopy(existing)
        incoming["primary_title"] = "Changed"
        with self.assertRaisesRegex(PolicyValidationError, "new version"):
            enforce_approved_package_identity(self.registry, existing, incoming)

    def test_11_new_package_version_can_change_identity(self):
        existing = locked_package()
        incoming = deepcopy(existing)
        incoming["package_version"] = "1.1.0"
        incoming["primary_title"] = "Changed"
        enforce_approved_package_identity(self.registry, existing, incoming)

    def test_12_handoff_files_and_checksums(self):
        payload = fixture("production_handoff")
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            for field, data in (("content_file", b"content"), ("publishing_package_file", b"package")):
                path = root / payload[field]["storage_location"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                payload[field]["checksum"] = hashlib.sha256(data).hexdigest().upper()
            validate_production_handoff_files(self.registry, payload, root)

    def test_13_handoff_missing_file_rejected(self):
        payload = fixture("production_handoff")
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(PolicyValidationError, "required file is missing"):
                validate_production_handoff_files(self.registry, payload, temp_dir)

    def test_14_research_run_manifest_helper(self):
        values = fixture("research_run_manifest")
        values.pop("schema_name")
        values.pop("schema_version")
        manifest = build_research_run_manifest(**values)
        validate_instance(self.registry, "research_run_manifest", manifest)

    def test_15_manifest_helper_rejects_secret(self):
        with self.assertRaises(ValueError):
            build_research_run_manifest(created_at="2026-07-17T12:00:00Z", api_key="secret")

    def test_16_artifact_index_helper(self):
        entry = artifact_entry(artifact_id="artifact_001", artifact_type="content", storage_location="projects/a/content.md", checksum="A" * 64, created_at="2026-07-17T12:00:00Z", producer="test")
        self.assertEqual("artifact_001", entry["artifact_id"])


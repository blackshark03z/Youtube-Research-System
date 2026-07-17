from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from research_system.offline_flow import run_offline_flow
from research_system.shared.schemas.registry import SchemaRegistry
from research_system.shared.storage.atomic import sha256_file


def test_full_offline_produce_flow(tmp_path: Path) -> None:
    result = run_offline_flow(tmp_path / "produce")
    assert result["status"] == "OFFLINE_PASS"
    handoff_dir = tmp_path / "produce" / result["handoff_location"]
    assert {path.name for path in handoff_dir.iterdir()} == {
        "content.md", "publishing_package.md", "production_handoff.json"
    }


@pytest.mark.parametrize("verdict", ["HOLD", "REJECT"])
def test_non_produce_flow_stops_before_project_and_handoff(tmp_path: Path, verdict: str) -> None:
    result = run_offline_flow(tmp_path / verdict.lower(), operator_verdict=verdict)
    assert result["content_project_created"] is False
    assert result["handoff_exported"] is False
    assert not (tmp_path / verdict.lower() / "channels").exists()


def test_final_outputs_share_project_and_package_identity(tmp_path: Path) -> None:
    result = run_offline_flow(tmp_path / "flow")
    handoff = result["handoff"]
    assert handoff["content_project_id"] == handoff["content_file"]["content_project_id"]
    assert handoff["content_project_id"] == handoff["publishing_package_file"]["content_project_id"]
    assert handoff["package_id"] == handoff["publishing_package_file"]["package_id"]


def test_all_canonical_json_artifacts_validate(tmp_path: Path) -> None:
    result = run_offline_flow(tmp_path / "flow")
    root = tmp_path / "flow"
    registry = SchemaRegistry.from_repository()
    schema_by_file = {
        "approved_topic_candidate.json": "topic_candidate",
        "decision_record.json": "topic_decision_record",
        "content_project_manifest.json": "content_project_manifest",
        "content_artifact_manifest.json": "content_artifact_manifest",
        "locked_package_reference.json": "locked_package_reference",
        "research_pack_reference.json": "research_pack_reference",
        "production_handoff.json": "production_handoff",
    }
    for filename, schema in schema_by_file.items():
        for path in root.rglob(filename):
            assert registry.validate(schema, json.loads(path.read_text(encoding="utf-8"))) == [], path
    for path in root.rglob("evidence_ledger.json"):
        for entry in json.loads(path.read_text(encoding="utf-8")):
            assert registry.validate("evidence_ledger_entry", entry) == []


def test_all_final_checksums_validate(tmp_path: Path) -> None:
    result = run_offline_flow(tmp_path / "flow")
    handoff = result["handoff"]
    root = tmp_path / "flow"
    assert sha256_file(root / handoff["content_file"]["storage_location"]) == handoff["content_file"]["checksum"]
    assert sha256_file(root / handoff["publishing_package_file"]["storage_location"]) == handoff["publishing_package_file"]["checksum"]


def test_portable_json_has_no_absolute_workspace_paths(tmp_path: Path) -> None:
    result = run_offline_flow(tmp_path / "flow")
    root = tmp_path / "flow"
    absolute = str(root).replace("\\", "/")
    for path in root.rglob("*.json"):
        if "workflows" in path.relative_to(root).parts:
            continue
        text = path.read_text(encoding="utf-8").replace("\\", "/")
        assert absolute not in text, path
        assert not re.search(r'"[A-Za-z]:[\\/]', text), path


def test_deterministic_fixture_final_outputs(tmp_path: Path) -> None:
    first = run_offline_flow(tmp_path / "first")
    second = run_offline_flow(tmp_path / "second")
    first_dir = tmp_path / "first" / first["handoff_location"]
    second_dir = tmp_path / "second" / second["handoff_location"]
    for filename in ("content.md", "publishing_package.md", "production_handoff.json"):
        assert (first_dir / filename).read_bytes() == (second_dir / filename).read_bytes()


def test_same_competitor_fixture_reused_across_channels_safely(tmp_path: Path) -> None:
    first = run_offline_flow(
        tmp_path / "first", channel_slug="channel_alpha", channel_id="channel_alpha", youtube_channel_id="UCALPHA001"
    )
    second = run_offline_flow(
        tmp_path / "second", channel_slug="channel_beta", channel_id="channel_beta", youtube_channel_id="UCBETA002"
    )
    assert first["handoff"]["channel_id"] == "channel_alpha"
    assert second["handoff"]["channel_id"] == "channel_beta"
    assert first["handoff"]["content_project_id"] == second["handoff"]["content_project_id"]
    assert first["handoff_location"] != second["handoff_location"]


def test_generated_outputs_contain_no_secret_shapes(tmp_path: Path) -> None:
    run_offline_flow(tmp_path / "flow")
    patterns = [re.compile(r"AIza[0-9A-Za-z_-]{20,}"), re.compile(r"sk-[0-9A-Za-z]{20,}")]
    for path in (tmp_path / "flow").rglob("*"):
        if path.is_file():
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            assert not any(pattern.search(text) for pattern in patterns), path

from __future__ import annotations

import json
from pathlib import Path

import pytest

from research_system.content_development.exporters import load_artifact_manifest
from research_system.content_development.narration.service import write_narration
from research_system.content_development.package.service import create_package
from research_system.content_development.projects.manifest import load_manifest
from research_system.content_development.projects.service import transition_project
from research_system.content_development.red_team.service import run_red_team
from research_system.content_development.research.evidence_ledger import write_evidence_ledger
from research_system.content_development.research.research_pack import write_research_pack
from research_system.production_handoff.service import export_handoff
from research_system.shared.schemas.registry import SchemaRegistry
from research_system.shared.storage.atomic import atomic_write_json, read_json
from research_system.shared.validation.policies import validate_instance
from tests.fixtures.phase6_fixture import (
    FIXED_CLOCK,
    build_ready_project,
    create_fixture_project,
    evidence_entry,
)


def _researching_project(tmp_path: Path):
    project_dir, manifest = create_fixture_project(tmp_path)
    transition_project(project_dir, "RESEARCHING", clock=FIXED_CLOCK)
    write_research_pack(project_dir, "# Research Pack\n\nSources.", source_references=["source_001"], clock=FIXED_CLOCK)
    return project_dir, manifest


def _package_ready_project(tmp_path: Path, approval: str = "APPROVED"):
    project_dir, manifest = _researching_project(tmp_path)
    write_evidence_ledger(project_dir, [evidence_entry(manifest["content_project_id"])], clock=FIXED_CLOCK)
    transition_project(project_dir, "PACKAGE_REVIEW", clock=FIXED_CLOCK)
    package = create_package(
        project_dir,
        package_version="1.0.0",
        primary_title="Primary title",
        thumbnail_concept="A readable conflict",
        package_promise="A concrete promise",
        first_15_second_proof="Visible proof",
        demand_anchor="harbor logistics",
        approval_status=approval,
        operator_id="operator" if approval == "APPROVED" else None,
        clock=FIXED_CLOCK,
    )
    return project_dir, manifest, package


def test_research_pack_and_artifact_manifest_validate(tmp_path: Path) -> None:
    project_dir, _ = _researching_project(tmp_path)
    reference = read_json(project_dir / "workflow/research_pack_reference.json")
    validate_instance(SchemaRegistry.from_repository(), "research_pack_reference", reference)
    artifact_ids = {item["artifact_id"] for item in load_artifact_manifest(project_dir)["artifact_index"]}
    assert "research_pack" in artifact_ids


@pytest.mark.parametrize("status", ["VERIFIED", "ATTRIBUTED", "DISPUTED", "UNSUPPORTED", "FALSE"])
def test_domain_claim_vocabulary_is_not_hardcoded(status: str, tmp_path: Path) -> None:
    project_dir, manifest = _researching_project(tmp_path)
    entries = write_evidence_ledger(
        project_dir, [evidence_entry(manifest["content_project_id"], status)], clock=FIXED_CLOCK
    )
    assert entries[0]["claim_status"] == status


def test_missing_evidence_source_is_visible_and_rejected_by_frozen_schema(tmp_path: Path) -> None:
    project_dir, manifest = _researching_project(tmp_path)
    with pytest.raises(Exception, match="non-empty"):
        write_evidence_ledger(
            project_dir, [evidence_entry(manifest["content_project_id"], sources=False)], clock=FIXED_CLOCK
        )


def test_unsupported_claim_is_retained(tmp_path: Path) -> None:
    project_dir, manifest = _researching_project(tmp_path)
    entries = write_evidence_ledger(
        project_dir, [evidence_entry(manifest["content_project_id"], "UNSUPPORTED")], clock=FIXED_CLOCK
    )
    assert read_json(project_dir / "workflow/evidence_ledger.json")[0]["claim_status"] == "UNSUPPORTED"
    assert entries[0]["claim_status"] == "UNSUPPORTED"


def test_package_draft_and_approval(tmp_path: Path) -> None:
    project_dir, _, draft = _package_ready_project(tmp_path, "DRAFT")
    assert draft["approval_status"] == "DRAFT"
    approved = create_package(
        project_dir,
        package_version="1.0.0",
        primary_title="Primary title",
        thumbnail_concept="A readable conflict",
        package_promise="A concrete promise",
        first_15_second_proof="Visible proof",
        demand_anchor="harbor logistics",
        approval_status="APPROVED",
        operator_id="operator",
        clock=FIXED_CLOCK,
    )
    assert approved["approval_status"] == "APPROVED"


def test_approved_package_is_immutable_at_same_version(tmp_path: Path) -> None:
    project_dir, _, _ = _package_ready_project(tmp_path)
    with pytest.raises(Exception, match="approved package identity changed"):
        create_package(
            project_dir,
            package_version="1.0.0",
            primary_title="Changed title",
            thumbnail_concept="A readable conflict",
            package_promise="A concrete promise",
            first_15_second_proof="Visible proof",
            demand_anchor="harbor logistics",
            approval_status="APPROVED",
            operator_id="operator",
            clock=FIXED_CLOCK,
        )


def test_new_package_version_can_change_title(tmp_path: Path) -> None:
    project_dir, _, first = _package_ready_project(tmp_path)
    second = create_package(
        project_dir,
        package_version="2.0.0",
        primary_title="Changed title",
        thumbnail_concept="New concept",
        package_promise="New promise",
        first_15_second_proof="New proof",
        demand_anchor="harbor logistics",
        approval_status="APPROVED",
        operator_id="operator",
        clock=FIXED_CLOCK,
    )
    assert second["package_id"] != first["package_id"]


def test_narration_requires_approved_same_project_package(tmp_path: Path) -> None:
    project_dir, _, draft = _package_ready_project(tmp_path, "DRAFT")
    transition_project(project_dir, "WRITING", clock=FIXED_CLOCK)
    with pytest.raises(ValueError, match="approved package"):
        write_narration(project_dir, "Narration", package=draft)


def test_red_team_blocks_forbidden_claim(tmp_path: Path) -> None:
    project_dir, manifest = _researching_project(tmp_path)
    write_evidence_ledger(
        project_dir, [evidence_entry(manifest["content_project_id"], "FALSE")], clock=FIXED_CLOCK
    )
    transition_project(project_dir, "PACKAGE_REVIEW", clock=FIXED_CLOCK)
    package = create_package(
        project_dir, package_version="1.0.0", primary_title="Title", thumbnail_concept="Concept",
        package_promise="Promise", first_15_second_proof="Proof", demand_anchor="harbor logistics",
        approval_status="APPROVED", operator_id="operator", clock=FIXED_CLOCK,
    )
    transition_project(project_dir, "WRITING", clock=FIXED_CLOCK)
    write_narration(project_dir, "Harbor logistics and the claim.", package=package)
    result = run_red_team(project_dir, forbidden_claim_statuses={"FALSE"}, operator_warning_override=True)
    assert result["status"] == "BLOCKED"
    assert load_manifest(project_dir)["project_status"] == "BLOCKED"


def test_red_team_blocks_placeholder_text(tmp_path: Path) -> None:
    project_dir, _, package = _package_ready_project(tmp_path)
    transition_project(project_dir, "WRITING", clock=FIXED_CLOCK)
    write_narration(project_dir, "TODO harbor logistics", package=package)
    result = run_red_team(project_dir, operator_warning_override=True)
    assert any(item["code"] == "PLACEHOLDER_TEXT" for item in result["blocking_findings"])


def test_valid_handoff_has_exactly_three_files_and_valid_schema(tmp_path: Path) -> None:
    project_dir, manifest, _ = build_ready_project(tmp_path)
    handoff = export_handoff(
        project_dir,
        workspace_root=tmp_path,
        portfolio_id="portfolio_main",
        export_relative_root=f"{manifest['workspace_location']}/production_handoff",
        clock=FIXED_CLOCK,
    )
    export_dir = project_dir / "production_handoff/v1"
    assert handoff["handoff_status"] == "EXPORTED"
    assert sorted(path.name for path in export_dir.iterdir()) == [
        "content.md", "production_handoff.json", "publishing_package.md"
    ]
    validate_instance(SchemaRegistry.from_repository(), "production_handoff", handoff)


@pytest.mark.parametrize("missing_name", ["content.md", "publishing_package.md"])
def test_missing_final_file_blocks_handoff(tmp_path: Path, missing_name: str) -> None:
    project_dir, manifest, _ = build_ready_project(tmp_path)
    (project_dir / missing_name).unlink()
    handoff = export_handoff(
        project_dir, workspace_root=tmp_path, portfolio_id="portfolio_main",
        export_relative_root=f"{manifest['workspace_location']}/production_handoff", clock=FIXED_CLOCK,
    )
    assert handoff["handoff_status"] == "BLOCKED"
    assert not (project_dir / "production_handoff/v1").exists()


def test_unapproved_package_blocks_handoff(tmp_path: Path) -> None:
    project_dir, manifest, _ = build_ready_project(tmp_path)
    package_path = project_dir / "workflow/locked_package_reference.json"
    package = read_json(package_path)
    package["approval_status"] = "DRAFT"
    package.pop("operator_approval", None)
    atomic_write_json(package_path, package)
    handoff = export_handoff(
        project_dir, workspace_root=tmp_path, portfolio_id="portfolio_main",
        export_relative_root=f"{manifest['workspace_location']}/production_handoff", clock=FIXED_CLOCK,
    )
    assert handoff["handoff_status"] == "BLOCKED"
    assert not handoff["integrity_checks"]["package_approved"]


@pytest.mark.parametrize("field", ["package_id", "package_version"])
def test_package_identity_mismatch_blocks_handoff(tmp_path: Path, field: str) -> None:
    project_dir, manifest, _ = build_ready_project(tmp_path)
    identity_path = project_dir / "final_output_identity.json"
    identity = read_json(identity_path)
    identity[field] = "mismatch"
    atomic_write_json(identity_path, identity)
    handoff = export_handoff(
        project_dir, workspace_root=tmp_path, portfolio_id="portfolio_main",
        export_relative_root=f"{manifest['workspace_location']}/production_handoff", clock=FIXED_CLOCK,
    )
    assert handoff["handoff_status"] == "BLOCKED"
    assert not handoff["integrity_checks"]["package_identity_matches"]


def test_channel_identity_mismatch_blocks_handoff(tmp_path: Path) -> None:
    project_dir, manifest, _ = build_ready_project(tmp_path)
    channel_path = project_dir / "input/channel_profile.json"
    channel = read_json(channel_path)
    channel["channel_id"] = "channel_beta"
    atomic_write_json(channel_path, channel)
    handoff = export_handoff(
        project_dir, workspace_root=tmp_path, portfolio_id="portfolio_main",
        export_relative_root=f"{manifest['workspace_location']}/production_handoff", clock=FIXED_CLOCK,
    )
    assert not handoff["integrity_checks"]["artifacts_same_project"]


def test_changed_artifact_requires_new_handoff_version(tmp_path: Path) -> None:
    project_dir, manifest, _ = build_ready_project(tmp_path)
    kwargs = dict(
        workspace_root=tmp_path, portfolio_id="portfolio_main",
        export_relative_root=f"{manifest['workspace_location']}/production_handoff", clock=FIXED_CLOCK,
    )
    export_handoff(project_dir, **kwargs)
    second = export_handoff(project_dir, **kwargs)
    assert second["legacy_extra_fields"]["handoff_version"] == 2
    assert (project_dir / "production_handoff/v2").is_dir()


def test_absolute_export_path_rejected(tmp_path: Path) -> None:
    project_dir, _, _ = build_ready_project(tmp_path)
    with pytest.raises(ValueError, match="absolute"):
        export_handoff(
            project_dir, workspace_root=tmp_path, portfolio_id="portfolio_main",
            export_relative_root="C:\\exports", clock=FIXED_CLOCK,
        )


def test_no_youtube_auto_reference_in_handoff_implementation() -> None:
    root = Path(__file__).resolve().parents[2] / "src/research_system/production_handoff"
    text = "\n".join(path.read_text(encoding="utf-8") for path in root.glob("*.py"))
    assert "youtube_auto" not in text.lower()

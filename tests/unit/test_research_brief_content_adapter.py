from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from research_system.content_development.legacy import (
    bounded_research_brief,
    owner_research_brief_flow,
    research_brief_content_adapter,
    ui_server,
)


ROOT = Path(__file__).resolve().parents[2]
FIXED_AT = "2026-07-25T12:00:00+00:00"
WORKFLOW_SOURCE = ROOT / "channel_workspaces" / "mist_of_ages" / "workflows"


def _observation() -> dict:
    return json.loads(
        (ROOT / "docs/templates/research_brief_input.example.json").read_text(
            encoding="utf-8"
        )
    )


def _payload() -> dict:
    return {
        "project_name": "Roman Soldiers Followed Generals - Operational Use",
        "research_question": "Why did Roman soldiers follow generals against Rome?",
        "target_market": "US",
        "output_language": "English",
        "observation_input": _observation(),
    }


def _root(tmp_path: Path) -> Path:
    root = tmp_path / "mist_of_ages"
    root.mkdir()
    shutil.copytree(WORKFLOW_SOURCE, root / "workflows")
    return root


def _project_dir(root: Path, public_id: str) -> Path:
    record = json.loads(
        (
            root
            / owner_research_brief_flow.FLOW_ROOT
            / f"{public_id}.json"
        ).read_text(encoding="utf-8")
    )
    return (
        root
        / "channels"
        / record["internal"]["channel_id"]
        / "projects"
        / record["internal"]["project_id"]
    )


def _create_brief(root: Path) -> tuple[str, Path]:
    result = owner_research_brief_flow.create_owner_research_brief(
        root,
        _payload(),
        now_iso=FIXED_AT,
    )
    return result["public_id"], _project_dir(root, result["public_id"])


def test_valid_brief_creates_one_binding_and_repeat_is_byte_idempotent(
    tmp_path: Path,
) -> None:
    root = _root(tmp_path)
    public_id, project_dir = _create_brief(root)
    plan_path = project_dir / "research_execution_plan.json"
    before_brief = (project_dir / bounded_research_brief.ARTIFACT_RELATIVE_PATH).read_bytes()
    before_brief_sha = hashlib.sha256(before_brief).hexdigest()

    first = research_brief_content_adapter.continue_owner_research_brief_to_content_workflow(
        root,
        public_id,
    )
    first_bytes = plan_path.read_bytes()
    first_timestamp = json.loads(first_bytes)["updated_at"]

    second = research_brief_content_adapter.continue_owner_research_brief_to_content_workflow(
        root,
        public_id,
    )
    second_bytes = plan_path.read_bytes()
    second_timestamp = json.loads(second_bytes)["updated_at"]

    assert first["status"] == "CREATED"
    assert second["status"] == "REUSED"
    assert first["binding_status"] == "PROPOSED_BINDING"
    assert first["binding"] == {
        "workflow_profile_id": "mist_of_ages_assisted_content",
        "workflow_version": "1",
        "workflow_definition_sha256": "BF0845A079F4083BB1AC8101AA8846D00577C738EAA2DCDAB582FDB4A4E9935E",
    }
    assert first["selected_topic"] == "Why did Roman soldiers follow generals against Rome?"
    assert first["working_title"] == first["selected_topic"]
    assert first["topic_approval"]["auto_approved"] is False
    assert first["current_gate"]["code"] == "EVIDENCE_LIMITED_NOT_SCRIPT_READY"
    assert first["content_project"]["created"] is False
    assert first["downstream"] == {
        "provider_calls": 0,
        "topic_approval_records_created": 0,
        "evidence_ledgers_created": 0,
        "narration_created": 0,
        "production_packages_created": 0,
    }
    assert first_bytes == second_bytes
    assert first_timestamp == second_timestamp
    assert hashlib.sha256(
        (project_dir / bounded_research_brief.ARTIFACT_RELATIVE_PATH).read_bytes()
    ).hexdigest() == before_brief_sha
    assert not (project_dir / "project.json").exists()


def test_adapter_uses_existing_lineage_field_without_promoting_unsupported_sections(
    tmp_path: Path,
) -> None:
    root = _root(tmp_path)
    public_id, project_dir = _create_brief(root)

    result = research_brief_content_adapter.continue_owner_research_brief_to_content_workflow(
        root,
        public_id,
    )
    plan = json.loads((project_dir / "research_execution_plan.json").read_text(encoding="utf-8"))

    assert plan["planning_request"]["request_reference"] == result["lineage"]["planning_request_reference"]
    assert result["lineage"]["source_artifact_fingerprint"] == result["source_brief"]["artifact_fingerprint"]
    assert result["lineage"]["source_artifact_sha256"] == result["source_brief"]["artifact_sha256"]
    assert result["evidence_boundary"]["unsupported_sections_not_mapped"] == [
        "DERIVED_ANALYSIS",
        "NOT_PROVEN",
        "PLANNING_QUESTIONS",
    ]
    assert result["mapped_content_inputs"]["topic_candidate_id"].endswith(":primary")
    assert result["topic_approval"]["status"] == "REQUIRED"


@pytest.mark.parametrize(
    ("tamper", "expected_code"),
    [
        ("schema_name", "RESEARCH_BRIEF_SCHEMA_INVALID"),
        ("record_fingerprint", "RESEARCH_BRIEF_LINEAGE_INVALID"),
    ],
)
def test_invalid_or_mismatched_brief_lineage_is_rejected(
    tmp_path: Path,
    tamper: str,
    expected_code: str,
) -> None:
    root = _root(tmp_path)
    public_id, project_dir = _create_brief(root)
    artifact_path = project_dir / bounded_research_brief.ARTIFACT_RELATIVE_PATH
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    if tamper == "schema_name":
        artifact["schema_name"] = "unsupported-brief"
        artifact_path.write_text(json.dumps(artifact) + "\n", encoding="utf-8")
    else:
        record_path = root / owner_research_brief_flow.FLOW_ROOT / f"{public_id}.json"
        record = json.loads(record_path.read_text(encoding="utf-8"))
        record["canonical"]["artifact_fingerprint"] = "0" * 64
        record_path.write_text(json.dumps(record) + "\n", encoding="utf-8")

    with pytest.raises(research_brief_content_adapter.ResearchBriefContentAdapterError) as exc_info:
        research_brief_content_adapter.continue_owner_research_brief_to_content_workflow(
            root,
            public_id,
        )
    assert exc_info.value.code == expected_code
    assert not (project_dir / "project.json").exists()


def test_public_ui_route_returns_owner_gate_and_preserves_existing_brief_behavior(
    tmp_path: Path,
) -> None:
    root = _root(tmp_path)
    public_id, project_dir = _create_brief(root)
    context = {"root": root}

    status, payload = ui_server.dispatch_v2_request(
        "POST",
        f"/api/v2/research-briefs/{public_id}/continue-content-workflow",
        payload={},
        context=context,
    )
    assert status == 200
    assert payload["navigation_url"] == "/?workspace=workflow"
    assert payload["current_gate"]["status"] == "BLOCKED"
    assert payload["current_gate"]["code"] == "EVIDENCE_LIMITED_NOT_SCRIPT_READY"
    assert payload["topic_approval"]["auto_approved"] is False
    assert (project_dir / "research_execution_plan.json").is_file()

    brief_status, brief = ui_server.dispatch_v2_request(
        "GET",
        f"/api/v2/research-briefs/{public_id}",
        context=context,
    )
    assert brief_status == 200
    assert brief["selected_topic"] == "Why did Roman soldiers follow generals against Rome?"
    assert brief["script_readiness"] == "NOT_SCRIPT_READY"

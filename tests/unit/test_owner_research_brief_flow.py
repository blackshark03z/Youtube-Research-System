from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from research_system.content_development.legacy import (
    bounded_provider_evidence,
    bounded_research_brief,
    owner_research_brief_flow,
    ui_server,
)


ROOT = Path(__file__).resolve().parents[2]
FIXED_AT = "2026-07-25T12:00:00+00:00"


def _observation() -> dict:
    return json.loads(
        (
            ROOT / "docs/templates/research_brief_input.example.json"
        ).read_text(encoding="utf-8")
    )


def _payload(
    *,
    project_name: str = "Urban Heat Research",
    question: str = "How do cities reduce neighborhood heat?",
) -> dict:
    return {
        "project_name": project_name,
        "research_question": question,
        "target_market": "US",
        "output_language": "English",
        "observation_input": _observation(),
    }


def _flow_record(root: Path, public_id: str) -> dict:
    return json.loads(
        (
            root
            / owner_research_brief_flow.FLOW_ROOT
            / f"{public_id}.json"
        ).read_text(encoding="utf-8")
    )


def _project_dir(root: Path, public_id: str) -> Path:
    record = _flow_record(root, public_id)
    return (
        root
        / "channels"
        / record["internal"]["channel_id"]
        / "projects"
        / record["internal"]["project_id"]
    )


def test_valid_owner_input_creates_one_project_and_only_two_research_stages(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden_provider(*args: object, **kwargs: object) -> None:
        raise AssertionError("provider adapter must not run")

    monkeypatch.setattr(
        bounded_provider_evidence,
        "execute_bounded_provider_evidence",
        forbidden_provider,
    )
    result = owner_research_brief_flow.create_owner_research_brief(
        tmp_path,
        _payload(),
        now_iso=FIXED_AT,
    )
    project = _project_dir(tmp_path, result["public_id"])
    research = project / "research"

    assert result["status"] == "COMPLETED"
    assert result["project_name"] == "Urban Heat Research"
    assert result["selected_topic"] == "How do cities reduce neighborhood heat?"
    assert "channel_id" not in result
    assert "project_id" not in result
    assert [item["label"] for item in result["progress"]] == (
        owner_research_brief_flow.PROGRESS
    )
    assert {
        path.name for path in research.iterdir() if path.is_dir()
    } == {"research_foundation_v1", "research_brief_v1"}
    assert (
        research / "research_foundation_v1/execution.json"
    ).is_file()
    assert (research / "research_brief_v1/research_brief.json").is_file()
    assert (research / "research_brief_v1/research_brief.md").is_file()
    assert not (research / "provider_evidence_v1").exists()
    assert not list(project.rglob("*script*"))
    assert not list(project.rglob("*job*"))
    assert not list(project.rglob("*production_package*"))


def test_json_and_markdown_are_one_traceable_projection_with_same_boundaries(
    tmp_path: Path,
) -> None:
    result = owner_research_brief_flow.create_owner_research_brief(
        tmp_path,
        _payload(),
        now_iso=FIXED_AT,
    )
    project = _project_dir(tmp_path, result["public_id"])
    artifact_path = (
        project / bounded_research_brief.ARTIFACT_RELATIVE_PATH
    )
    markdown_path = (
        project / bounded_research_brief.MARKDOWN_RELATIVE_PATH
    )
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    markdown = markdown_path.read_text(encoding="utf-8")

    assert markdown == bounded_research_brief.render_markdown_projection(
        artifact
    )
    assert artifact["selected_topic"]["topic_label"] in markdown
    assert artifact["selected_topic"]["working_title"] in markdown
    assert artifact["evidence_status"] in markdown
    assert artifact["script_readiness"] in markdown
    assert artifact["artifact_fingerprint"] in markdown
    assert set(artifact["sections"]) == {
        "OBSERVED_EVIDENCE",
        "DERIVED_ANALYSIS",
        "NOT_PROVEN",
        "PLANNING_QUESTIONS",
    }
    assert artifact["sections"]["NOT_PROVEN"][
        "factual_claim_evidence"
    ] == "NOT_PROVEN"
    assert all(
        item["evidence_status"] == "NOT_EVIDENCE"
        for item in artifact["sections"]["PLANNING_QUESTIONS"]["questions"]
    )
    assert artifact["counts"]["provider_calls"] == 0
    assert artifact["counts"]["external_network_calls"] == 0


def test_duplicate_names_are_safe_and_identical_input_is_idempotent(
    tmp_path: Path,
) -> None:
    first = owner_research_brief_flow.create_owner_research_brief(
        tmp_path,
        _payload(),
        now_iso=FIXED_AT,
    )
    retry = owner_research_brief_flow.create_owner_research_brief(
        tmp_path,
        _payload(),
        now_iso="2099-01-01T00:00:00+00:00",
    )
    second = owner_research_brief_flow.create_owner_research_brief(
        tmp_path,
        _payload(question="Which city cooling observations deserve verification?"),
        now_iso="2026-07-25T13:00:00+00:00",
    )

    assert retry == first
    assert second["project_name"] == first["project_name"]
    assert second["public_id"] != first["public_id"]
    assert len(owner_research_brief_flow.list_owner_research_briefs(tmp_path)) == 2
    assert _project_dir(tmp_path, first["public_id"]) != _project_dir(
        tmp_path,
        second["public_id"],
    )


@pytest.mark.parametrize(
    ("mutation", "expected_text"),
    [
        (
            lambda payload: payload.update({"project_name": "../escape"}),
            "Project name cannot contain path characters",
        ),
        (
            lambda payload: payload["observation_input"].update(
                {"source_path": "C:/secrets"}
            ),
            "unsupported fields",
        ),
        (
            lambda payload: payload["observation_input"]["observed_videos"][0].update(
                {"url": "file:///C:/secret.txt"}
            ),
            "public HTTPS URL",
        ),
    ],
)
def test_invalid_and_path_inputs_fail_with_sanitized_actionable_errors(
    tmp_path: Path,
    mutation,
    expected_text: str,
) -> None:
    payload = _payload()
    mutation(payload)
    with pytest.raises(
        owner_research_brief_flow.OwnerResearchBriefFlowError
    ) as excinfo:
        owner_research_brief_flow.create_owner_research_brief(
            tmp_path,
            payload,
        )

    assert excinfo.value.code == "RESEARCH_BRIEF_INPUT_INVALID"
    assert expected_text in excinfo.value.message
    assert "Traceback" not in excinfo.value.message
    assert str(tmp_path) not in excinfo.value.message
    assert not (tmp_path / "channels").exists()


def test_history_and_download_api_return_the_canonical_outputs(
    tmp_path: Path,
) -> None:
    context = ui_server.build_app_context(root=tmp_path)
    status, created = ui_server.dispatch_v2_request(
        "POST",
        "/api/v2/research-briefs",
        _payload(),
        context=context,
    )
    public_id = created["public_id"]
    history_status, history = ui_server.dispatch_v2_request(
        "GET",
        "/api/v2/research-briefs",
        context=context,
    )
    detail_status, detail = ui_server.dispatch_v2_request(
        "GET",
        f"/api/v2/research-briefs/{public_id}",
        context=context,
    )
    json_status, json_download = ui_server.dispatch_v2_request(
        "GET",
        f"/api/v2/research-briefs/{public_id}/download/json",
        context=context,
    )
    markdown_status, markdown_download = ui_server.dispatch_v2_request(
        "GET",
        f"/api/v2/research-briefs/{public_id}/download/markdown",
        context=context,
    )

    assert status == 201
    assert history_status == detail_status == json_status == markdown_status == 200
    assert history["projects"][0]["project_name"] == "Urban Heat Research"
    assert history["projects"][0]["selected_topic"] == detail["brief"][
        "selected_topic"
    ]
    artifact = json.loads(json_download["__binary__"].decode("utf-8"))
    markdown = markdown_download["__binary__"].decode("utf-8")
    assert artifact["selected_topic"]["topic_label"] == detail["brief"][
        "selected_topic"
    ]
    assert artifact["artifact_fingerprint"] in markdown
    assert json_download["filename"].endswith(".json")
    assert markdown_download["filename"].endswith(".md")


def test_template_and_ui_expose_one_owner_flow_without_internal_identity_fields(
    tmp_path: Path,
) -> None:
    context = ui_server.build_app_context(root=tmp_path)
    status, download = ui_server.dispatch_v2_request(
        "GET",
        "/api/v2/research-briefs/template",
        context=context,
    )
    template = json.loads(download["__binary__"].decode("utf-8"))

    assert status == 200
    assert set(template) == {
        "opportunity_evidence",
        "demand_reference",
        "observed_videos",
        "observed_channels",
        "notes",
    }
    assert "Create Research Brief" in ui_server.HTML_PAGE
    assert "Download Input Template" in ui_server.HTML_PAGE
    assert "View Brief" in ui_server.HTML_PAGE
    assert "Download Markdown" in ui_server.HTML_PAGE
    assert "Download JSON" in ui_server.HTML_PAGE
    assert 'id="researchBriefProjectName"' in ui_server.HTML_PAGE
    assert 'id="researchBriefQuestion"' in ui_server.HTML_PAGE
    assert 'id="researchBriefObservationFile"' in ui_server.HTML_PAGE
    form_slice = ui_server.HTML_PAGE[
        ui_server.HTML_PAGE.index('id="researchWorkspace"'):
        ui_server.HTML_PAGE.index('id="profilesWorkspace"')
    ]
    assert "channel_id" not in form_slice
    assert "project_id" not in form_slice
    assert "workflow_definition_sha256" not in form_slice


def test_outputs_and_templates_are_secret_free(tmp_path: Path) -> None:
    result = owner_research_brief_flow.create_owner_research_brief(
        tmp_path,
        _payload(),
        now_iso=FIXED_AT,
    )
    project = _project_dir(tmp_path, result["public_id"])
    raw = "\n".join(
        path.read_text(encoding="utf-8")
        for path in project.rglob("*")
        if path.is_file()
    )
    raw += (
        ROOT / "docs/templates/research_brief_input.template.json"
    ).read_text(encoding="utf-8")
    raw += (
        ROOT / "docs/templates/research_brief_input.example.json"
    ).read_text(encoding="utf-8")

    assert "RESEARCH_GEMINI_API_KEY" not in raw
    assert "Bearer " not in raw
    assert "AIza" not in raw


def test_existing_validation_brief_remains_legacy_read_compatible() -> None:
    runtime = ROOT / "channel_workspaces/mist_of_ages"
    artifact_path = (
        runtime
        / "channels/validation_soldiers_following_generals/projects"
        / "soldiers_following_generals_validation_001"
        / bounded_research_brief.ARTIFACT_RELATIVE_PATH
    )
    if not artifact_path.is_file():
        pytest.skip("canonical validation brief is not available")
    before = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
    result = bounded_research_brief.get_bounded_research_brief(
        runtime,
        "validation_soldiers_following_generals",
        "soldiers_following_generals_validation_001",
    )
    after = hashlib.sha256(artifact_path.read_bytes()).hexdigest()

    assert result is not None
    assert result["markdown_path"] is None
    assert before == after == (
        "6d2997885b2b715cde9132fbcfbff7e3367959908b8ebc4cc8a7f1faf7312a47"
    )

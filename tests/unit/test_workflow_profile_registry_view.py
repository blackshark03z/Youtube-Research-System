from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from research_system.content_development.legacy import channel_workflow, ui_server


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ASSETS = ROOT / "src/research_system/content_development/prompts/assets/workflows"
MIST_V3_DIGEST = "EB2B63EED2BD9C169CEC1132CADB4268CF754DD9423BF7F2E9DB55E84F917052"


def _copy_workflows(tmp_path: Path) -> Path:
    root = tmp_path / "runtime"
    shutil.copytree(WORKFLOW_ASSETS, root / "workflows")
    return root


def _mist_v3_profile(root: Path) -> dict:
    payload = channel_workflow.build_workflow_profile_registry_view(root)
    return next(
        profile
        for profile in payload["profiles"]
        if profile["workflow_profile_id"] == "mist_of_ages_assisted_content"
        and profile["workflow_version"] == "3"
    )


def _file_hashes(root: Path) -> dict[str, str]:
    hashes = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            hashes[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def test_existing_mist_v3_profile_is_loaded_with_identity_digest_and_stages(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)

    payload = channel_workflow.build_workflow_profile_registry_view(root)
    profile = _mist_v3_profile(root)

    assert payload["read_only"] is True
    assert payload["write_actions"] == []
    assert profile["status"] == "AVAILABLE"
    assert profile["workflow_profile_id"] == "mist_of_ages_assisted_content"
    assert profile["workflow_version"] == "3"
    assert profile["display_name"] == "Mist of Ages Assisted Content Workflow"
    assert profile["workflow_digest"] == MIST_V3_DIGEST
    assert profile["registry_location"] == "workflows/registry.json"
    assert profile["stage_count"] == 8
    assert [step["order"] for step in profile["stages"]] == list(range(1, 9))
    assert profile["stages"][0]["step_id"] == "stage_00_premise_gate"
    assert profile["stages"][-1]["output_artifact_ids"] == ["content", "publishing_package"]


def test_execution_and_prompt_metadata_use_existing_fields_without_inventing_provider(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)
    profile = _mist_v3_profile(root)

    first_stage = profile["stages"][0]
    assert first_stage["execution"]["model"] == "GPT-5.5 Thinking"
    assert first_stage["execution"]["provider"] == "NOT_CONFIGURED"
    assert first_stage["approval_indicator"] == "NOT_CONFIGURED"
    assert profile["prompt_set"]["version"] == "3"
    assert profile["prompt_set"]["manifest_sha256"]


def test_invalid_profile_returns_invalid_status_and_safe_diagnostic(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)
    registry_path = root / "workflows/registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    registry["workflows"]["mist_of_ages_assisted_content"]["versions"]["3"]["definition_sha256"] = "0" * 64
    registry_path.write_text(json.dumps(registry, indent=2) + "\n", encoding="utf-8")

    payload = channel_workflow.build_workflow_profile_registry_view(root)
    profile = _mist_v3_profile(root)

    assert payload["status"] == "INVALID"
    assert profile["status"] == "INVALID"
    assert profile["diagnostic"] == {
        "code": "WORKFLOW_DEFINITION_DIGEST_MISMATCH",
        "message": "Workflow definition digest does not match the registry.",
    }
    assert str(root) not in profile["diagnostic"]["message"]


def test_unknown_profile_route_does_not_crash(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)

    status, payload = ui_server.dispatch_v2_request(
        "GET",
        "/api/v2/workflow-profiles/unknown_profile",
        context=ui_server.build_app_context(root=root),
    )

    assert status == 200
    assert payload["status"] == "UNAVAILABLE"
    assert payload["profiles"] == []
    assert payload["diagnostic"]["code"] == "WORKFLOW_PROFILE_NOT_FOUND"


def test_workflow_profile_endpoint_is_read_only_and_does_not_write_files(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)
    before = _file_hashes(root)

    for _ in range(2):
        status, payload = ui_server.dispatch_v2_request(
            "GET",
            "/api/v2/workflow-profiles",
            context=ui_server.build_app_context(root=root),
        )
        assert status == 200
        assert payload["write_actions"] == []
        assert "create" not in payload
        assert "edit" not in payload
        assert "delete" not in payload

    assert _file_hashes(root) == before


def test_workflow_profiles_ui_contract_is_read_only() -> None:
    assert "navProfilesBtn" in ui_server.HTML_PAGE
    assert "Workflow Profiles" in ui_server.HTML_PAGE
    assert "Read-only registry view" in ui_server.HTML_PAGE
    assert "Write Actions" in ui_server.HTML_PAGE


def test_post_to_workflow_profiles_is_not_supported(tmp_path: Path) -> None:
    root = _copy_workflows(tmp_path)

    with pytest.raises(ui_server.V2Error) as excinfo:
        ui_server.dispatch_v2_request(
            "POST",
            "/api/v2/workflow-profiles",
            payload={},
            context=ui_server.build_app_context(root=root),
        )

    assert excinfo.value.code == "INVALID_REQUEST"

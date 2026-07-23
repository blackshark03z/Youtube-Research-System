from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from research_system.content_development.legacy import channel_profile_registry, channel_workspace, ui_server


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ASSETS = ROOT / "src/research_system/content_development/prompts/assets/workflows"
MIST_DEFAULT_WORKFLOW_DIGEST = "BF0845A079F4083BB1AC8101AA8846D00577C738EAA2DCDAB582FDB4A4E9935E"


def _runtime_with_mist(tmp_path: Path) -> Path:
    root = tmp_path / "runtime"
    shutil.copytree(WORKFLOW_ASSETS, root / "workflows")
    channel_workspace.create_channel_workspace(
        root,
        "mist_of_ages",
        "Mist of Ages",
        "UCYVuamt3HabLFAicDxcsMdg",
        "@mistofages",
    )
    return root


def _file_hashes(root: Path) -> dict[str, str]:
    hashes = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            hashes[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def _mist_profile(root: Path) -> dict:
    payload = channel_profile_registry.build_channel_profile_registry_view(root)
    return next(profile for profile in payload["profiles"] if profile["channel_id"] == "mist_of_ages")


def test_mist_channel_profile_loads_with_channel_id_and_workflow_binding(tmp_path: Path) -> None:
    root = _runtime_with_mist(tmp_path)

    payload = channel_profile_registry.build_channel_profile_registry_view(root)
    profile = _mist_profile(root)

    assert payload["read_only"] is True
    assert payload["write_actions"] == []
    assert payload["registry_location"] == "channels/*/channel.json"
    assert profile["profile_status"] == "AVAILABLE"
    assert profile["channel_id"] == "mist_of_ages"
    assert profile["display_name"] == "Mist of Ages"
    assert profile["youtube_channel_id"] == "UCYVuamt3HabLFAicDxcsMdg"
    assert profile["workflow_binding"]["workflow_profile_id"] == "mist_of_ages_assisted_content"
    assert profile["workflow_binding"]["workflow_version"] == "1"
    assert profile["workflow_binding"]["workflow_definition_sha256"] == MIST_DEFAULT_WORKFLOW_DIGEST


def test_missing_optional_metadata_is_not_configured_without_failure(tmp_path: Path) -> None:
    root = tmp_path / "runtime"
    channel_workspace.create_channel_workspace(
        root,
        "plain_channel",
        "Plain Channel",
        "UCPLAIN123",
        "@plain",
    )

    profile = channel_profile_registry.build_channel_profile_registry_view(root)["profiles"][0]

    assert profile["profile_status"] == "INCOMPLETE"
    assert profile["workflow_binding"]["workflow_profile_id"] == "NOT_CONFIGURED"
    assert profile["audience_market"]["value"] == "NOT_CONFIGURED"
    assert profile["content_format"]["value"] == "NOT_CONFIGURED"
    assert profile["niche_cluster"]["value"] == "NOT_CONFIGURED"


def test_invalid_channel_metadata_returns_safe_registry_diagnostic(tmp_path: Path) -> None:
    root = _runtime_with_mist(tmp_path)
    channel_json = root / "channels/mist_of_ages/channel.json"
    data = json.loads(channel_json.read_text(encoding="utf-8"))
    del data["display_name"]
    channel_json.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    payload = channel_profile_registry.build_channel_profile_registry_view(root)

    assert payload["status"] == "INVALID"
    assert payload["profiles"] == []
    assert payload["diagnostic"]["code"] == "CHANNEL_REGISTRY_INVALID"
    assert str(root) not in payload["diagnostic"]["message"]


def test_unknown_channel_profile_route_does_not_crash(tmp_path: Path) -> None:
    root = _runtime_with_mist(tmp_path)

    status, payload = ui_server.dispatch_v2_request(
        "GET",
        "/api/v2/channel-profiles/unknown_channel",
        context=ui_server.build_app_context(root=root),
    )

    assert status == 200
    assert payload["status"] == "UNAVAILABLE"
    assert payload["profiles"] == []
    assert payload["diagnostic"]["code"] == "CHANNEL_PROFILE_NOT_FOUND"


def test_channel_profile_endpoint_is_read_only_and_does_not_write_files(tmp_path: Path) -> None:
    root = _runtime_with_mist(tmp_path)
    before = _file_hashes(root)

    for _ in range(2):
        status, payload = ui_server.dispatch_v2_request(
            "GET",
            "/api/v2/channel-profiles",
            context=ui_server.build_app_context(root=root),
        )
        assert status == 200
        assert payload["write_actions"] == []
        assert "add" not in payload
        assert "edit" not in payload
        assert "delete" not in payload

    assert _file_hashes(root) == before


def test_mist_specific_policy_is_not_generic_core(tmp_path: Path) -> None:
    root = _runtime_with_mist(tmp_path)
    profile = _mist_profile(root)

    assert "channel identity" in profile["generic_core"]
    assert "Production Package export" in profile["generic_core"]
    assert "history niche" in profile["channel_policy"]
    assert "stick-figure production fit" in profile["channel_policy"]
    assert "history niche" not in profile["generic_core"]
    assert profile["discovery_policy_summary"]["metadata_class"] == "CHANNEL_POLICY"


def test_channel_profiles_ui_separates_provisional_creation_and_binding() -> None:
    assert "channel-profiles" in ui_server.HTML_PAGE
    assert "Channel Registry Source" in ui_server.HTML_PAGE
    assert "Generic Core vs Channel Policy" in ui_server.HTML_PAGE
    assert "Create Provisional Channel Profile" in ui_server.HTML_PAGE
    assert "Bind YouTube Identity" in ui_server.HTML_PAGE
    assert "APPROVE_PROVISIONAL_CHANNEL_LIFECYCLE" in ui_server.HTML_PAGE
    assert "Evidence hints only" in ui_server.HTML_PAGE
    assert "oauth_token" not in ui_server.HTML_PAGE


def test_post_to_channel_profiles_rejects_incomplete_commands(tmp_path: Path) -> None:
    root = _runtime_with_mist(tmp_path)

    with pytest.raises(ui_server.V2Error) as excinfo:
        ui_server.dispatch_v2_request(
            "POST",
            "/api/v2/channel-profiles",
            payload={},
            context=ui_server.build_app_context(root=root),
        )

    assert excinfo.value.code == "INVALID_PROFILE_COMMAND"

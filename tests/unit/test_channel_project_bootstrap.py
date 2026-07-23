from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from research_system.content_development.legacy import (
    channel_profile_lifecycle,
    channel_profile_registry,
    channel_project_bootstrap,
    channel_projects,
    channel_workspace,
    ui_server,
)


CREATED_AT = "2026-07-23T02:00:00+00:00"


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _profile(root: Path, *, bound: bool = False, channel_id: str = "validation_channel") -> dict:
    external = {
        "youtube_channel_id": None,
        "youtube_handle": None,
        "oauth_reference": None,
        "publishing_authorization": None,
        "bound_at": None,
        "bind_decision": None,
    }
    lifecycle_state = "DRAFT_UNBOUND"
    if bound:
        lifecycle_state = "BOUND"
        external.update(
            {
                "youtube_channel_id": "UC_VALIDATION",
                "youtube_handle": "@validation",
                "bound_at": CREATED_AT,
                "bind_decision": {
                    "decision": channel_profile_lifecycle.BIND_APPROVAL,
                    "reference": "test-owner-decision",
                    "decided_at": CREATED_AT,
                },
            }
        )
    profile = {
        "schema_name": channel_profile_lifecycle.SCHEMA_NAME,
        "schema_version": channel_profile_lifecycle.SCHEMA_VERSION,
        "channel_id": channel_id,
        "channel_slug": channel_id,
        "display_name": "Validation Channel",
        "workspace_path": f"channels/{channel_id}",
        "lifecycle_state": lifecycle_state,
        "external_youtube_identity": external,
        "workflow": {"status": "DEFERRED", "binding": None},
        "production_style": {
            "status": "DEFERRED",
            "applicability": "NOT_APPLICABLE_TO_CURRENT_PROFILE_CONTRACT",
            "value": None,
        },
        "approved_policy": {
            "target_language": {"status": "NOT_APPROVED", "value": None},
            "geography": {"status": "NOT_APPROVED", "value": None},
        },
        "source_lineage": {
            "opportunity_id": "market_candidate:validation",
            "source_ref": "operator_outputs/validation/market_candidates.json",
            "source_fingerprint": "a" * 64,
            "review_event_id": "opportunity_review_event:validation",
            "draft_fingerprint": "b" * 64,
        },
        "creation_decision": {
            "decision": channel_profile_lifecycle.CREATE_APPROVAL,
            "decided_at": CREATED_AT,
        },
        "created_at": CREATED_AT,
        "updated_at": CREATED_AT,
    }
    channel_profile_lifecycle.validate_lifecycle_profile(profile, expected_slug=channel_id)
    _write_json(
        root / "channels" / channel_id / channel_profile_lifecycle.PROFILE_FILENAME,
        profile,
    )
    return profile


def _create(root: Path, *, title: str = "Validation Project") -> dict:
    return channel_project_bootstrap.create_project_bootstrap(
        root,
        "validation_channel",
        {"project_id": "validation_project", "display_title": title},
        now_iso="2026-07-23T03:00:00+00:00",
    )


def _hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_bootstrap_from_draft_unbound_profile_creates_minimum_not_started_workspace(
    tmp_path: Path,
) -> None:
    root = tmp_path / "runtime"
    _profile(root)

    project = _create(root)
    project_dir = root / project["workspace_path"]

    assert project["bootstrap_state"] == "BOOTSTRAPPED"
    assert project["external_youtube_identity"] == {"status": "ABSENT"}
    assert project["workflow"] == {
        "status": "NOT_BOUND",
        "channel_profile_state": "DEFERRED",
        "binding": None,
    }
    assert project["research"] == {"status": "NOT_STARTED", "started_at": None}
    assert [path.name for path in project_dir.iterdir()] == [
        channel_project_bootstrap.MANIFEST_FILENAME
    ]
    assert not (project_dir / "research").exists()
    assert not (project_dir / "workflow").exists()
    assert not (root / "jobs").exists()
    assert not (root / "secrets").exists()


def test_bootstrap_from_bound_profile_records_state_without_identity_or_credentials(
    tmp_path: Path,
) -> None:
    root = tmp_path / "runtime"
    _profile(root, bound=True)

    project = _create(root)
    serialized = json.dumps(project)

    assert project["external_youtube_identity"] == {"status": "BOUND"}
    assert "UC_VALIDATION" not in serialized
    assert "@validation" not in serialized
    assert "oauth" not in serialized.lower()
    assert project["channel_profile_lineage"]["lifecycle_state"] == "BOUND"


def test_channel_profile_lineage_is_immutable_and_read_model_is_deterministic(
    tmp_path: Path,
) -> None:
    root = tmp_path / "runtime"
    _profile(root)
    created = _create(root)
    before = _hashes(root)

    first = channel_project_bootstrap.list_project_bootstraps(root, "validation_channel")
    second = channel_project_bootstrap.list_project_bootstraps(root, "validation_channel")

    assert first == second == [created]
    assert first[0]["channel_profile_lineage"]["profile_source_sha256"] == hashlib.sha256(
        (root / "channels/validation_channel/channel_profile_lifecycle.json").read_bytes()
    ).hexdigest()
    assert _hashes(root) == before


@pytest.mark.parametrize(
    "project_id",
    ["", "Invalid Project", "../escape", "project-name", "project__name", "C:\\project"],
)
def test_invalid_project_identity_is_rejected(tmp_path: Path, project_id: str) -> None:
    root = tmp_path / "runtime"
    _profile(root)

    with pytest.raises(channel_project_bootstrap.ChannelProjectBootstrapError) as excinfo:
        channel_project_bootstrap.create_project_bootstrap(
            root,
            "validation_channel",
            {"project_id": project_id, "display_title": "Title"},
        )

    assert excinfo.value.code == "INVALID_PROJECT_BOOTSTRAP_COMMAND"
    assert not (root / "channels/validation_channel/projects").exists()


def test_identical_retry_returns_same_project_without_rewrite(tmp_path: Path) -> None:
    root = tmp_path / "runtime"
    _profile(root)
    first = _create(root)
    before = _hashes(root)

    second = channel_project_bootstrap.create_project_bootstrap(
        root,
        "validation_channel",
        {"project_id": "validation_project", "display_title": "Validation Project"},
        now_iso="2026-07-23T04:00:00+00:00",
    )

    assert second == first
    assert _hashes(root) == before


def test_conflicting_retry_and_existing_project_identity_are_rejected(tmp_path: Path) -> None:
    root = tmp_path / "runtime"
    _profile(root)
    _create(root)

    with pytest.raises(channel_project_bootstrap.ChannelProjectBootstrapError) as excinfo:
        _create(root, title="Different Title")
    assert excinfo.value.code == "PROJECT_BOOTSTRAP_CONFLICT"

    collision = root / "channels/validation_channel/projects/existing_project"
    collision.mkdir()
    (collision / "keep.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(channel_project_bootstrap.ChannelProjectBootstrapError) as excinfo:
        channel_project_bootstrap.create_project_bootstrap(
            root,
            "validation_channel",
            {"project_id": "existing_project", "display_title": "Existing"},
        )
    assert excinfo.value.code == "PROJECT_IDENTITY_COLLISION"
    assert (collision / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_missing_and_stale_channel_profiles_are_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    missing_root = tmp_path / "missing"
    with pytest.raises(channel_project_bootstrap.ChannelProjectBootstrapError) as excinfo:
        channel_project_bootstrap.create_project_bootstrap(
            missing_root,
            "missing_channel",
            {"project_id": "project_one", "display_title": "Project One"},
        )
    assert excinfo.value.code == "CHANNEL_PROFILE_NOT_FOUND"

    root = tmp_path / "stale"
    _profile(root)
    original_write = channel_project_bootstrap._write_staged_manifest

    def write_then_change(path: Path, manifest: dict) -> None:
        original_write(path, manifest)
        profile_path = root / "channels/validation_channel/channel_profile_lifecycle.json"
        profile_path.write_text(profile_path.read_text(encoding="utf-8") + " ", encoding="utf-8")

    monkeypatch.setattr(channel_project_bootstrap, "_write_staged_manifest", write_then_change)
    with pytest.raises(channel_project_bootstrap.ChannelProjectBootstrapError) as excinfo:
        _create(root)
    assert excinfo.value.code == "CHANNEL_PROFILE_STALE"
    assert not (root / "channels/validation_channel/projects").exists()
    assert not list((root / "channels/validation_channel").glob(".validation_project.*"))


def test_atomic_publish_failure_leaves_no_orphan_or_registry_record(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "runtime"
    _profile(root)

    def fail_publish(staged_dir: Path, project_dir: Path) -> None:
        raise OSError("simulated publish failure")

    monkeypatch.setattr(channel_project_bootstrap, "_publish_project", fail_publish)
    with pytest.raises(channel_project_bootstrap.ChannelProjectBootstrapError) as excinfo:
        _create(root)

    assert excinfo.value.code == "PROJECT_BOOTSTRAP_WRITE_FAILED"
    assert channel_project_bootstrap.list_project_bootstraps(root, "validation_channel") == []
    assert not (root / "channels/validation_channel/projects").exists()
    assert not list((root / "channels/validation_channel").glob(".validation_project.*"))


def test_api_validates_input_and_does_not_call_provider_or_project_execution(
    tmp_path: Path,
) -> None:
    root = tmp_path / "runtime"
    _profile(root)

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("provider or execution path must not run")

    context = ui_server.build_app_context(
        root=root,
        competitor_video_fetcher=forbidden,
        thumbnail_fetcher=forbidden,
        metrics_syncer=forbidden,
    )
    status, created = ui_server.dispatch_v2_request(
        "POST",
        "/api/v2/channel-profiles/validation_channel/projects",
        {"project_id": "api_project", "display_title": "API Project"},
        context=context,
    )
    get_status, listed = ui_server.dispatch_v2_request(
        "GET",
        "/api/v2/channel-profiles/validation_channel/projects",
        context=context,
    )

    assert status == 201
    assert get_status == 200
    assert listed["projects"] == [created]
    assert created["research"]["status"] == "NOT_STARTED"

    with pytest.raises(ui_server.V2Error) as excinfo:
        ui_server.dispatch_v2_request(
            "POST",
            "/api/v2/channel-profiles/validation_channel/projects",
            {
                "project_id": "second_project",
                "display_title": "Second",
                "workspace_path": "client-selected",
            },
            context=context,
        )
    assert excinfo.value.code == "INVALID_PROJECT_BOOTSTRAP_COMMAND"


def test_profile_registry_projects_bootstrap_without_rewriting_profile(tmp_path: Path) -> None:
    root = tmp_path / "runtime"
    _profile(root)
    created = _create(root)
    profile_path = root / "channels/validation_channel/channel_profile_lifecycle.json"
    profile_before = profile_path.read_bytes()

    view = channel_profile_registry.build_channel_profile_registry_view(root)

    assert view["profiles"][0]["project_bootstraps"] == [created]
    assert view["profiles"][0]["active_project_count"] == 1
    assert profile_path.read_bytes() == profile_before


def test_existing_mist_project_registry_remains_readable(tmp_path: Path) -> None:
    root = tmp_path / "runtime"
    channel_workspace.create_channel_workspace(
        root,
        "mist_of_ages",
        "Mist of Ages",
        "UC_MIST",
        "@mistofages",
    )
    project = root / "channels/mist_of_ages/projects/20260720_high_depth"
    project.mkdir()
    _write_json(
        project / "content_project_manifest.json",
        {
            "channel_id": "mist_of_ages",
            "youtube_channel_id": "UC_MIST",
            "topic_candidate_id": "topic:test",
            "workflow_version": "1.1.0",
            "project_status": "PRODUCTION_READY",
            "created_at": "2026-07-20T00:00:00Z",
            "updated_at": "2026-07-20T01:00:00Z",
        },
    )
    _write_json(
        project / "project_status.json",
        {
            "project_slug": "20260720_high_depth",
            "channel_id": "mist_of_ages",
            "youtube_channel_id": "UC_MIST",
            "selected_topic_id": "topic:test",
            "workflow_version": "1.1.0",
            "status": "PRODUCTION_READY",
            "content_profile": "LONG_FORM_HIGH_DEPTH_V1",
            "package_id": "package:test",
            "package_version": "1.0.0",
            "operator_export_authorized": True,
            "next_operator_action": "Import approved package.",
        },
    )

    before = _hashes(root)
    projects = channel_projects.list_channel_projects(root, "mist_of_ages")

    assert [item["project_slug"] for item in projects] == ["20260720_high_depth"]
    assert projects[0]["status"] == "PRODUCTION_READY"
    assert _hashes(root) == before


def test_profiles_ui_marks_bootstrap_as_not_started() -> None:
    assert "Create Project Bootstrap" in ui_server.HTML_PAGE
    assert "Project identity" in ui_server.HTML_PAGE
    assert "Display title" in ui_server.HTML_PAGE
    assert "Research remains not started." in ui_server.HTML_PAGE
    assert "Research not started." in ui_server.HTML_PAGE
    assert "data-create-project-bootstrap" in ui_server.HTML_PAGE

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from research_system.content_development.legacy import (
    channel_draft_readiness,
    channel_profile_lifecycle,
    channel_profile_registry,
    channel_workspace,
    opportunity_review_ledger,
    ui_server,
)


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ASSETS = ROOT / "src/research_system/content_development/prompts/assets/workflows"


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _market(index: int, **overrides: object) -> dict[str, object]:
    candidate: dict[str, object] = {
        "market_candidate_id": f"market_candidate:niche_{index}",
        "market_id": f"market:niche_{index}",
        "channel_id": "mist_of_ages",
        "research_run_id": "run:profile-lifecycle",
        "label": f"Niche {index}",
        "target_language": "en",
        "target_country": "US",
        "seed_queries": [f"history niche {index}"],
        "public_demand_evidence": [{"kind": "youtube_search", "query": f"history niche {index}"}],
        "observed_metrics": {"video_count": 10 + index, "channel_count": index},
        "derived_metrics": {"median_views_per_day": 100 * index},
        "opportunity_score": 70 + index,
        "status": "SHORTLIST",
        "created_at": f"2026-07-22T0{index}:00:00Z",
    }
    candidate.update(overrides)
    return candidate


def _runtime(tmp_path: Path, markets: list[dict[str, object]] | None = None) -> Path:
    root = tmp_path / "runtime"
    run_dir = root / "operator_outputs" / "market_run"
    _write_json(run_dir / "research_run_manifest.json", {"channel_id": "mist_of_ages", "run_status": "COMPLETED"})
    _write_json(run_dir / "market_candidates.json", markets or [_market(1), _market(2)])
    _write_json(run_dir / "topic_candidates.json", [])
    return root


def _command(root: Path, index: int = 1, *, slug: str | None = None) -> dict[str, object]:
    key = f"market_candidate:niche_{index}"
    review = opportunity_review_ledger.record_review_event(
        root,
        key,
        {
            "new_state": "SHORTLISTED",
            "reason": "Approved for provisional lifecycle validation",
            "reviewer": "Owner",
            "expected_previous_state": "PENDING_REVIEW",
        },
        now_iso=f"2026-07-22T1{index}:00:00Z",
    )
    draft = channel_draft_readiness.build_channel_draft_readiness_view(root, key)
    channel_slug = slug or f"validation_channel_{index}"
    return {
        "channel_id": channel_slug,
        "channel_slug": channel_slug,
        "display_name": f"Validation Channel {index}",
        "opportunity_id": key,
        "source_fingerprint": draft["source_opportunity"]["source_fingerprint"],
        "review_event_id": review["latest_event"]["event_id"],
        "draft_fingerprint": draft["draft_fingerprint"],
        "owner_approval_decision": channel_profile_lifecycle.CREATE_APPROVAL,
    }


def _create(root: Path, command: dict[str, object], *, at: str = "2026-07-22T12:00:00+00:00") -> dict:
    return channel_profile_lifecycle.create_provisional_channel_profile(root, command, now_iso=at)


def _hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_create_provisional_profile_without_external_identity_workflow_or_policy(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)

    profile = _create(root, command)

    assert profile["lifecycle_state"] == "DRAFT_UNBOUND"
    assert set(profile["external_youtube_identity"].values()) == {None}
    assert profile["workflow"] == {"status": "DEFERRED", "binding": None}
    assert profile["production_style"] == {
        "status": "DEFERRED",
        "applicability": "NOT_APPLICABLE_TO_CURRENT_PROFILE_CONTRACT",
        "value": None,
    }
    assert profile["approved_policy"]["target_language"] == {"status": "NOT_APPROVED", "value": None}
    assert profile["approved_policy"]["geography"] == {"status": "NOT_APPROVED", "value": None}
    assert profile["workspace_path"] == "channels/validation_channel_1"
    assert not (root / "secrets").exists()
    assert not (root / "channels/validation_channel_1/projects").exists()


@pytest.mark.parametrize("field", ["channel_id", "channel_slug", "display_name", "owner_approval_decision"])
def test_required_internal_identity_and_approval_fields_are_enforced(tmp_path: Path, field: str) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    command.pop(field)

    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        _create(root, command)

    assert excinfo.value.code in {"INVALID_PROFILE_COMMAND", "OWNER_APPROVAL_REQUIRED"}
    assert not (root / "channels").exists()


def test_invalid_slug_is_rejected(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    command["channel_slug"] = "Invalid Slug"

    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        _create(root, command)

    assert excinfo.value.code == "INVALID_PROFILE_COMMAND"


def test_non_shortlisted_opportunity_is_rejected(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    key = "market_candidate:niche_1"
    draft = channel_draft_readiness.build_channel_draft_readiness_view(root, key)
    command = {
        "channel_id": "validation_channel_1",
        "channel_slug": "validation_channel_1",
        "display_name": "Validation",
        "opportunity_id": key,
        "source_fingerprint": draft["source_opportunity"]["source_fingerprint"],
        "review_event_id": "opportunity_review_event:missing",
        "draft_fingerprint": "0" * 64,
        "owner_approval_decision": channel_profile_lifecycle.CREATE_APPROVAL,
    }

    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        _create(root, command)

    assert excinfo.value.code == "OPPORTUNITY_NOT_SHORTLISTED"


def test_incomplete_draft_is_rejected(tmp_path: Path) -> None:
    root = _runtime(tmp_path, [_market(1, public_demand_evidence=[])])
    command = _command(root)

    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        _create(root, command)

    assert excinfo.value.code == "DRAFT_NOT_READY"


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("source_fingerprint", "0" * 64, "STALE_SOURCE_FINGERPRINT"),
        ("review_event_id", "opportunity_review_event:stale", "STALE_REVIEW_EVENT"),
        ("draft_fingerprint", "0" * 64, "STALE_DRAFT_FINGERPRINT"),
    ],
)
def test_stale_lineage_is_rejected(tmp_path: Path, field: str, value: str, code: str) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    command[field] = value

    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        _create(root, command)

    assert excinfo.value.code == code


def test_lineage_is_persisted_and_reads_are_byte_stable(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    profile = _create(root, command)
    before = _hashes(root)

    first = channel_profile_lifecycle.get_lifecycle_profile(root, str(command["channel_id"]))
    second = channel_profile_lifecycle.get_lifecycle_profile(root, str(command["channel_id"]))

    assert first == second == profile
    assert profile["source_lineage"] == {
        "opportunity_id": command["opportunity_id"],
        "source_ref": "operator_outputs/market_run/market_candidates.json",
        "source_fingerprint": command["source_fingerprint"],
        "review_event_id": command["review_event_id"],
        "draft_fingerprint": command["draft_fingerprint"],
    }
    assert _hashes(root) == before


def test_creation_does_not_modify_source_evidence_or_review_ledger(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    source_path = root / "operator_outputs/market_run/market_candidates.json"
    ledger_path = opportunity_review_ledger.ledger_path(root)
    before = {source_path: source_path.read_bytes(), ledger_path: ledger_path.read_bytes()}

    _create(root, command)

    assert {path: path.read_bytes() for path in before} == before


def test_identical_create_retry_returns_one_existing_profile(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)

    first = _create(root, command)
    second = _create(root, command, at="2026-07-22T13:00:00+00:00")

    assert second == first
    assert len(list((root / "channels").glob(f"*/{channel_profile_lifecycle.PROFILE_FILENAME}"))) == 1


def test_conflicting_create_retry_fails(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    _create(root, command)
    command["display_name"] = "Conflicting name"

    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        _create(root, command)

    assert excinfo.value.code == "PROFILE_CREATION_CONFLICT"


def test_duplicate_channel_id_is_rejected_across_lifecycle_profiles(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    first = _command(root, 1)
    _create(root, first)
    second = _command(root, 2, slug="validation_channel_2")
    second["channel_id"] = first["channel_id"]

    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        _create(root, second)

    assert excinfo.value.code == "PROFILE_IDENTITY_COLLISION"


def test_existing_workspace_blocks_creation_without_modification(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    target = root / "channels/validation_channel_1"
    target.mkdir(parents=True)
    marker = target / "keep.txt"
    marker.write_text("keep", encoding="utf-8")

    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        _create(root, command)

    assert excinfo.value.code == "PROFILE_IDENTITY_COLLISION"
    assert marker.read_text(encoding="utf-8") == "keep"


def test_simulated_profile_write_failure_leaves_no_partial_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _runtime(tmp_path)
    command = _command(root)

    def fail_write(path: Path, profile: dict) -> None:
        raise OSError("simulated")

    monkeypatch.setattr(channel_profile_lifecycle, "_write_profile_file", fail_write)
    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        _create(root, command)

    assert excinfo.value.code == "PROFILE_WRITE_FAILED"
    assert not (root / "channels/validation_channel_1").exists()
    assert not list((root / "channels").glob(".validation_channel_1.*"))


def test_simulated_workspace_publish_failure_leaves_no_registry_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _runtime(tmp_path)
    command = _command(root)

    def fail_publish(staged_dir: Path, channel_dir: Path) -> None:
        raise OSError("simulated")

    monkeypatch.setattr(channel_profile_lifecycle, "_publish_workspace", fail_publish)
    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError):
        _create(root, command)

    assert channel_profile_lifecycle.list_lifecycle_profiles(root) == []
    assert not (root / "channels/validation_channel_1").exists()


def test_invalid_explicit_workflow_binding_is_rejected_without_selecting_a_default(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    command["workflow_binding"] = {
        "workflow_profile_id": "unregistered",
        "workflow_version": "1",
        "workflow_definition_sha256": "A" * 64,
    }

    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        _create(root, command)

    assert excinfo.value.code == "WORKFLOW_BINDING_INVALID"
    assert not (root / "channels/validation_channel_1").exists()


def _bind_command(**overrides: str) -> dict[str, str]:
    command = {
        "expected_lifecycle_state": "DRAFT_UNBOUND",
        "youtube_channel_id": "UC_VALIDATION_1",
        "youtube_handle": "@ValidationOne",
        "owner_approval_decision": channel_profile_lifecycle.BIND_APPROVAL,
        "bind_decision_reference": "owner-decision:1",
    }
    command.update(overrides)
    return command


def test_separate_bind_succeeds_and_preserves_internal_identity_and_lineage(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    created = _create(root, command)

    bound = channel_profile_lifecycle.bind_youtube_identity(
        root, str(command["channel_id"]), _bind_command(), now_iso="2026-07-22T13:00:00+00:00"
    )

    assert bound["lifecycle_state"] == "BOUND"
    assert bound["channel_id"] == created["channel_id"]
    assert bound["channel_slug"] == created["channel_slug"]
    assert bound["source_lineage"] == created["source_lineage"]
    assert bound["external_youtube_identity"]["youtube_channel_id"] == "UC_VALIDATION_1"
    assert bound["external_youtube_identity"]["oauth_reference"] is None
    assert bound["external_youtube_identity"]["publishing_authorization"] is None


def test_identical_bind_retry_is_idempotent(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    _create(root, command)
    bind = _bind_command()

    first = channel_profile_lifecycle.bind_youtube_identity(root, str(command["channel_id"]), bind)
    second = channel_profile_lifecycle.bind_youtube_identity(root, str(command["channel_id"]), bind)

    assert second == first


def test_different_identity_replacement_is_rejected(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    _create(root, command)
    channel_profile_lifecycle.bind_youtube_identity(root, str(command["channel_id"]), _bind_command())

    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        channel_profile_lifecycle.bind_youtube_identity(
            root,
            str(command["channel_id"]),
            _bind_command(youtube_channel_id="UC_DIFFERENT"),
        )

    assert excinfo.value.code == "YOUTUBE_IDENTITY_REPLACEMENT_NOT_ALLOWED"


def test_simulated_bind_write_failure_preserves_unbound_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    created = _create(root, command)

    def fail_write(path: Path, profile: dict) -> None:
        raise OSError("simulated")

    monkeypatch.setattr(channel_profile_lifecycle, "_write_json_atomic", fail_write)
    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        channel_profile_lifecycle.bind_youtube_identity(root, str(command["channel_id"]), _bind_command())

    assert excinfo.value.code == "PROFILE_WRITE_FAILED"
    assert channel_profile_lifecycle.get_lifecycle_profile(root, str(command["channel_id"])) == created


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("youtube_channel_id", "UC_EXISTING", "YOUTUBE_IDENTITY_COLLISION"),
        ("youtube_handle", " @existing ", "YOUTUBE_HANDLE_COLLISION"),
    ],
)
def test_bind_rejects_duplicate_legacy_youtube_identity(
    tmp_path: Path, field: str, value: str, code: str
) -> None:
    root = _runtime(tmp_path)
    channel_workspace.create_channel_workspace(root, "existing", "Existing", "UC_EXISTING", "@Existing")
    command = _command(root)
    _create(root, command)
    bind = _bind_command()
    bind[field] = value

    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        channel_profile_lifecycle.bind_youtube_identity(root, str(command["channel_id"]), bind)

    assert excinfo.value.code == code


def test_provisional_creation_never_invokes_bind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _runtime(tmp_path)
    command = _command(root)

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("bind must be separate")

    monkeypatch.setattr(channel_profile_lifecycle, "bind_youtube_identity", forbidden)
    profile = _create(root, command)

    assert profile["lifecycle_state"] == "DRAFT_UNBOUND"


def test_registry_projects_legacy_mist_and_new_lifecycle_without_rewrites(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    shutil.copytree(WORKFLOW_ASSETS, root / "workflows")
    channel_workspace.create_channel_workspace(root, "mist_of_ages", "Mist of Ages", "UC_MIST", "@mistofages")
    command = _command(root)
    _create(root, command)
    before = _hashes(root)

    payload = channel_profile_registry.build_channel_profile_registry_view(root)
    second = channel_profile_registry.build_channel_profile_registry_view(root)
    profiles = {item["channel_id"]: item for item in payload["profiles"]}

    assert payload == second
    assert set(profiles) == {"mist_of_ages", "validation_channel_1"}
    assert profiles["mist_of_ages"]["lifecycle_state"] == "BOUND"
    assert profiles["mist_of_ages"]["youtube_channel_id"] == "UC_MIST"
    assert profiles["mist_of_ages"]["workflow_binding"]["workflow_profile_id"] == "mist_of_ages_assisted_content"
    assert profiles["validation_channel_1"]["lifecycle_state"] == "DRAFT_UNBOUND"
    assert profiles["validation_channel_1"]["youtube_channel_id"] is None
    assert _hashes(root) == before


def test_api_create_and_get_accept_absent_youtube_fields(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    context = ui_server.build_app_context(root=root)

    status, created = ui_server.dispatch_v2_request("POST", "/api/v2/channel-profiles", command, context=context)
    get_status, payload = ui_server.dispatch_v2_request(
        "GET", "/api/v2/channel-profiles/validation_channel_1", context=context
    )

    assert status == 201
    assert created["external_youtube_identity"]["youtube_channel_id"] is None
    assert get_status == 200
    assert payload["profiles"][0]["lifecycle_state"] == "DRAFT_UNBOUND"


@pytest.mark.parametrize("field", ["workspace_path", "created_at", "youtube_channel_id", "unknown"])
def test_api_create_rejects_paths_timestamps_external_identity_and_unknown_fields(tmp_path: Path, field: str) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    command[field] = "client-selected"

    with pytest.raises(ui_server.V2Error) as excinfo:
        ui_server.dispatch_v2_request(
            "POST", "/api/v2/channel-profiles", command, context=ui_server.build_app_context(root=root)
        )

    assert excinfo.value.code == "INVALID_PROFILE_COMMAND"


def test_api_bind_is_separate_and_owner_authorized(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    context = ui_server.build_app_context(root=root)
    ui_server.dispatch_v2_request("POST", "/api/v2/channel-profiles", command, context=context)

    status, bound = ui_server.dispatch_v2_request(
        "POST",
        "/api/v2/channel-profiles/validation_channel_1/youtube-identity",
        _bind_command(),
        context=context,
    )

    assert status == 200
    assert bound["lifecycle_state"] == "BOUND"


def test_bind_rejects_unknown_and_credential_fields(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    command = _command(root)
    _create(root, command)
    bind = _bind_command()
    bind["oauth_token"] = "secret"

    with pytest.raises(channel_profile_lifecycle.ChannelProfileLifecycleError) as excinfo:
        channel_profile_lifecycle.bind_youtube_identity(root, str(command["channel_id"]), bind)

    assert excinfo.value.code == "INVALID_PROFILE_COMMAND"
    assert "secret" not in json.dumps(channel_profile_lifecycle.get_lifecycle_profile(root, str(command["channel_id"])))


def test_ui_keeps_creation_binding_and_policy_approval_separate() -> None:
    html = ui_server.HTML_PAGE

    assert "Create Provisional Channel Profile" in html
    assert "Bind YouTube Identity" in html
    assert "YouTube identity</strong><div class=\"meta\">Not bound" in html
    assert "Workflow</strong><div class=\"meta\">Deferred" in html
    assert "Production style</strong><div class=\"meta\">Deferred / Not applicable" in html
    assert "Language / geography</strong><div class=\"meta\">Evidence hints only" in html
    assert "workflow_binding:" not in html
    assert "approved_policy_fields:" not in html

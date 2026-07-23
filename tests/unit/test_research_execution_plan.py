from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from research_system.content_development.legacy import (
    channel_profile_lifecycle,
    channel_profile_registry,
    channel_project_bootstrap,
    channel_projects,
    channel_workflow,
    channel_workspace,
    research_execution_plan,
    ui_server,
)


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ASSETS = (
    ROOT / "src/research_system/content_development/prompts/assets/workflows"
)
CHANNEL_ID = "validation_channel"
PROJECT_ID = "validation_project"
FIXED_AT = "2026-07-23T06:00:00+00:00"


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _profile(root: Path) -> dict:
    profile = {
        "schema_name": channel_profile_lifecycle.SCHEMA_NAME,
        "schema_version": channel_profile_lifecycle.SCHEMA_VERSION,
        "channel_id": CHANNEL_ID,
        "channel_slug": CHANNEL_ID,
        "display_name": "Validation Channel",
        "workspace_path": f"channels/{CHANNEL_ID}",
        "lifecycle_state": "DRAFT_UNBOUND",
        "external_youtube_identity": {
            "youtube_channel_id": None,
            "youtube_handle": None,
            "oauth_reference": None,
            "publishing_authorization": None,
            "bound_at": None,
            "bind_decision": None,
        },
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
            "decided_at": FIXED_AT,
        },
        "created_at": FIXED_AT,
        "updated_at": FIXED_AT,
    }
    channel_profile_lifecycle.validate_lifecycle_profile(
        profile,
        expected_slug=CHANNEL_ID,
    )
    _write_json(
        root
        / "channels"
        / CHANNEL_ID
        / channel_profile_lifecycle.PROFILE_FILENAME,
        profile,
    )
    return profile


def _runtime(tmp_path: Path) -> tuple[Path, dict]:
    root = tmp_path / "runtime"
    _profile(root)
    bootstrap = channel_project_bootstrap.create_project_bootstrap(
        root,
        CHANNEL_ID,
        {
            "project_id": PROJECT_ID,
            "display_title": "Validation Project",
        },
        now_iso=FIXED_AT,
    )
    return root, bootstrap


def _bootstrap_path(root: Path) -> Path:
    return (
        root
        / "channels"
        / CHANNEL_ID
        / "projects"
        / PROJECT_ID
        / channel_project_bootstrap.MANIFEST_FILENAME
    )


def _plan_path(root: Path) -> Path:
    return _bootstrap_path(root).parent / research_execution_plan.PLAN_FILENAME


def _bootstrap_sha(root: Path) -> str:
    return hashlib.sha256(_bootstrap_path(root).read_bytes()).hexdigest()


def _command(
    root: Path,
    *,
    objective: str | None = "Validate plan-only historical research readiness.",
    workflow_binding: dict | None = None,
) -> dict:
    command = {
        "planning_request": {
            "decision": research_execution_plan.PLANNING_DECISION,
            "requested_by": "Owner",
            "request_reference": "test:validation-plan",
        },
        "research_objective": objective,
        "expected_bootstrap_sha256": _bootstrap_sha(root),
    }
    if workflow_binding is not None:
        command["workflow_binding"] = workflow_binding
    return command


def _create(
    root: Path,
    *,
    objective: str | None = "Validate plan-only historical research readiness.",
    workflow_binding: dict | None = None,
    at: str = "2026-07-23T07:00:00+00:00",
) -> dict:
    return research_execution_plan.create_research_execution_plan(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        _command(
            root,
            objective=objective,
            workflow_binding=workflow_binding,
        ),
        now_iso=at,
    )


def _file_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_plan_creation_from_bootstrap_is_plan_only(tmp_path: Path) -> None:
    root, bootstrap = _runtime(tmp_path)
    bootstrap_before = _bootstrap_path(root).read_bytes()

    plan = _create(root)

    assert plan["schema_name"] == "research-execution-plan"
    assert plan["schema_version"] == "1.0.0"
    assert plan["plan_state"] == "PLAN_CREATED"
    assert plan["research"] == {"status": "NOT_STARTED", "started_at": None}
    assert plan["execution_authorization"] == {
        "status": "NOT_AUTHORIZED",
        "authorized_at": None,
        "authorization_reference": None,
    }
    assert [stage["stage_id"] for stage in plan["proposed_execution_stages"]] == [
        "INPUTS_READY",
        "RESEARCHING",
        "PACKAGE_REVIEW",
    ]
    assert plan["lineage"]["channel_profile"] == bootstrap["channel_profile_lineage"]
    assert plan["lineage"]["project_bootstrap"]["manifest_sha256"] == _bootstrap_sha(root)
    assert _bootstrap_path(root).read_bytes() == bootstrap_before
    assert sorted(path.name for path in _plan_path(root).parent.iterdir()) == [
        channel_project_bootstrap.MANIFEST_FILENAME,
        research_execution_plan.PLAN_FILENAME,
    ]


def test_absent_youtube_identity_and_deferred_workflow_do_not_block_planning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, _ = _runtime(tmp_path)

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("implicit workflow selection must not run")

    monkeypatch.setattr(channel_workflow, "get_channel_default_workflow", forbidden)
    monkeypatch.setattr(
        channel_workflow,
        "resolve_requested_channel_workflow_binding",
        forbidden,
    )
    monkeypatch.setattr(
        channel_workflow,
        "resolve_explicit_channel_workflow_binding",
        forbidden,
    )

    plan = _create(root)
    blocker_codes = {item["code"] for item in plan["readiness"]["blockers"]}

    assert plan["external_youtube_identity"] == {"status": "ABSENT"}
    assert plan["workflow"] == {
        "status": "NOT_BOUND",
        "source": "PROJECT_BOOTSTRAP",
        "binding": None,
        "project_state_unchanged": True,
    }
    assert plan["readiness"]["status"] == "NOT_READY"
    assert plan["readiness"]["execution_ready"] is False
    assert "WORKFLOW_BINDING_REQUIRED" in blocker_codes


def test_optional_objective_creates_plan_with_readiness_blocker(tmp_path: Path) -> None:
    root, _ = _runtime(tmp_path)

    plan = _create(root, objective=None)

    assert plan["research_objective"] is None
    assert "RESEARCH_OBJECTIVE_REQUIRED" in {
        item["code"] for item in plan["readiness"]["blockers"]
    }


def test_explicit_workflow_is_proposed_without_binding_project(tmp_path: Path) -> None:
    root, _ = _runtime(tmp_path)
    shutil.copytree(WORKFLOW_ASSETS, root / "workflows")
    registry = channel_workflow.load_workflow_registry(root)
    workflow_id = "mist_of_ages_assisted_content"
    workflow_version = next(
        version
        for version, item in registry["workflows"][workflow_id]["versions"].items()
        if item["status"] in channel_workflow.SUPPORTED_VERSION_STATUSES
    )
    version = registry["workflows"][workflow_id]["versions"][workflow_version]
    binding = {
        "workflow_profile_id": workflow_id,
        "workflow_version": workflow_version,
        "workflow_definition_sha256": version["definition_sha256"],
    }
    bootstrap_before = _bootstrap_path(root).read_bytes()

    plan = _create(root, workflow_binding=binding)

    assert plan["workflow"]["status"] == "PROPOSED_BINDING"
    assert plan["workflow"]["binding"] == binding
    assert plan["workflow"]["project_state_unchanged"] is True
    assert "WORKFLOW_BINDING_NOT_APPLIED" in {
        item["code"] for item in plan["readiness"]["blockers"]
    }
    assert _bootstrap_path(root).read_bytes() == bootstrap_before


def test_identical_retry_is_byte_and_timestamp_stable(tmp_path: Path) -> None:
    root, _ = _runtime(tmp_path)
    first = _create(root)
    before_bytes = _plan_path(root).read_bytes()
    before_mtime = _plan_path(root).stat().st_mtime_ns

    second = _create(root, at="2026-07-23T08:00:00+00:00")

    assert second == first
    assert _plan_path(root).read_bytes() == before_bytes
    assert _plan_path(root).stat().st_mtime_ns == before_mtime
    assert second["created_at"] == second["updated_at"] == first["created_at"]


def test_conflicting_retry_is_rejected_without_rewrite(tmp_path: Path) -> None:
    root, _ = _runtime(tmp_path)
    _create(root)
    before = _plan_path(root).read_bytes()

    with pytest.raises(research_execution_plan.ResearchExecutionPlanError) as excinfo:
        _create(root, objective="A different objective")

    assert excinfo.value.code == "RESEARCH_PLAN_CONFLICT"
    assert _plan_path(root).read_bytes() == before


def test_stale_bootstrap_fingerprint_is_rejected(tmp_path: Path) -> None:
    root, _ = _runtime(tmp_path)
    command = _command(root)
    command["expected_bootstrap_sha256"] = "0" * 64

    with pytest.raises(research_execution_plan.ResearchExecutionPlanError) as excinfo:
        research_execution_plan.create_research_execution_plan(
            root,
            CHANNEL_ID,
            PROJECT_ID,
            command,
        )

    assert excinfo.value.code == "STALE_PROJECT_BOOTSTRAP"
    assert not _plan_path(root).exists()


def test_missing_and_invalid_projects_are_rejected(tmp_path: Path) -> None:
    root, _ = _runtime(tmp_path)

    with pytest.raises(research_execution_plan.ResearchExecutionPlanError) as excinfo:
        research_execution_plan.create_research_execution_plan(
            root,
            CHANNEL_ID,
            "missing_project",
            _command(root),
        )
    assert excinfo.value.code == "BOOTSTRAPPED_PROJECT_NOT_FOUND"

    bootstrap = json.loads(_bootstrap_path(root).read_text(encoding="utf-8"))
    bootstrap["research"]["status"] = "RESEARCHING"
    _write_json(_bootstrap_path(root), bootstrap)
    command = _command(root)
    with pytest.raises(research_execution_plan.ResearchExecutionPlanError) as excinfo:
        research_execution_plan.create_research_execution_plan(
            root,
            CHANNEL_ID,
            PROJECT_ID,
            command,
        )
    assert excinfo.value.code == "PROJECT_LIFECYCLE_INVALID"


def test_atomic_publish_failure_leaves_no_partial_plan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, _ = _runtime(tmp_path)

    def fail_publish(staged_path: Path, plan_path: Path) -> None:
        raise OSError("simulated publish failure")

    monkeypatch.setattr(research_execution_plan, "_publish_plan", fail_publish)
    with pytest.raises(research_execution_plan.ResearchExecutionPlanError) as excinfo:
        _create(root)

    assert excinfo.value.code == "RESEARCH_PLAN_WRITE_FAILED"
    assert not _plan_path(root).exists()
    assert not list(_plan_path(root).parent.glob(".*research_execution_plan.json.*"))


def test_deterministic_read_and_fingerprint_do_not_rewrite(tmp_path: Path) -> None:
    root, _ = _runtime(tmp_path)
    created = _create(root)
    before = _file_hashes(root)

    first = research_execution_plan.get_research_execution_plan(
        root,
        CHANNEL_ID,
        PROJECT_ID,
    )
    second = research_execution_plan.get_research_execution_plan(
        root,
        CHANNEL_ID,
        PROJECT_ID,
    )

    assert first == second == created
    assert research_execution_plan.validate_research_execution_plan(first) == first
    assert len(first["plan_fingerprint"]) == 64
    assert _file_hashes(root) == before


def test_plan_fingerprint_excludes_authoritative_timestamps(tmp_path: Path) -> None:
    first_root, _ = _runtime(tmp_path / "first")
    second_root, _ = _runtime(tmp_path / "second")

    first = _create(first_root, at="2026-07-23T07:00:00+00:00")
    second = _create(second_root, at="2026-07-23T09:00:00+00:00")

    assert first["created_at"] != second["created_at"]
    assert first["plan_fingerprint"] == second["plan_fingerprint"]


def test_no_scans_topics_jobs_providers_or_packages_are_created(tmp_path: Path) -> None:
    root, _ = _runtime(tmp_path)

    _create(root)

    project_dir = _plan_path(root).parent
    assert sorted(path.name for path in project_dir.iterdir()) == [
        channel_project_bootstrap.MANIFEST_FILENAME,
        research_execution_plan.PLAN_FILENAME,
    ]
    serialized = _plan_path(root).read_text(encoding="utf-8").lower()
    for forbidden in (
        "access_token",
        "refresh_token",
        "client_secret",
        "oauth_reference",
        "production_package",
        "provider_key",
    ):
        assert forbidden not in serialized
    assert not (root / "jobs").exists()
    assert not (root / "topics").exists()


def test_api_validates_request_and_exposes_read_route(tmp_path: Path) -> None:
    root, _ = _runtime(tmp_path)

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("provider path must not run")

    context = ui_server.build_app_context(
        root=root,
        competitor_video_fetcher=forbidden,
        thumbnail_fetcher=forbidden,
        metrics_syncer=forbidden,
    )
    route = (
        f"/api/v2/channel-profiles/{CHANNEL_ID}/projects/"
        f"{PROJECT_ID}/research-plan"
    )
    status, plan = ui_server.dispatch_v2_request(
        "POST",
        route,
        _command(root),
        context=context,
    )
    read_status, payload = ui_server.dispatch_v2_request(
        "GET",
        route,
        context=context,
    )

    assert status == 201
    assert read_status == 200
    assert payload["plan"] == plan
    assert payload["bootstrap_manifest_sha256"] == _bootstrap_sha(root)

    invalid = _command(root)
    invalid["created_at"] = FIXED_AT
    with pytest.raises(ui_server.V2Error) as excinfo:
        ui_server.dispatch_v2_request(
            "POST",
            route,
            invalid,
            context=context,
        )
    assert excinfo.value.code == "INVALID_RESEARCH_PLAN_COMMAND"


def test_registry_projects_plan_summary_without_rewriting(tmp_path: Path) -> None:
    root, _ = _runtime(tmp_path)
    plan = _create(root)
    before = _file_hashes(root)

    view = channel_profile_registry.build_channel_profile_registry_view(root)
    summary = view["profiles"][0]["research_execution_plans"][0]

    assert summary["project_id"] == PROJECT_ID
    assert summary["bootstrap_manifest_sha256"] == _bootstrap_sha(root)
    assert summary["plan"] == plan
    assert _file_hashes(root) == before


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
    before = _file_hashes(root)

    projects = channel_projects.list_channel_projects(root, "mist_of_ages")

    assert [item["project_slug"] for item in projects] == [
        "20260720_high_depth"
    ]
    assert projects[0]["status"] == "PRODUCTION_READY"
    assert _file_hashes(root) == before


def test_profiles_ui_separates_planning_from_execution() -> None:
    assert "Create Research Execution Plan" in ui_server.HTML_PAGE
    assert "Research objective" in ui_server.HTML_PAGE
    assert "Plan created. Execution not authorized." in ui_server.HTML_PAGE
    assert "Research state" in ui_server.HTML_PAGE
    assert "Still NOT_STARTED" in ui_server.HTML_PAGE
    assert "Missing readiness requirements" in ui_server.HTML_PAGE
    assert "data-create-research-plan" in ui_server.HTML_PAGE

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from research_system.content_development.legacy import (
    bounded_research_foundation,
    channel_profile_lifecycle,
    channel_profile_registry,
    channel_project_bootstrap,
    channel_workflow,
    niche_opportunity_registry,
    opportunity_review_ledger,
    research_execution_plan,
    ui_server,
)
from research_system.content_development.workspace.legacy_adapter import (
    ensure_workflow_assets,
)


CHANNEL_ID = "validation_soldiers_following_generals"
PROJECT_ID = "soldiers_following_generals_validation_001"
OPPORTUNITY_ID = "market_candidate:validation_foundation"
REVIEW_EVENT_ID = "opportunity_review_event:validation_foundation"
FIXED_AT = "2026-07-23T08:00:00+00:00"


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _file_state(path: Path) -> tuple[bytes, int]:
    return path.read_bytes(), path.stat().st_mtime_ns


def _runtime(tmp_path: Path) -> tuple[Path, dict[str, object]]:
    root = tmp_path / "runtime"
    market_path = root / "pilot_01/discovery/market_scan/market_candidates.json"
    _write_json(
        market_path,
        [
            {
                "schema_name": "market_candidate",
                "schema_version": "1.0.0",
                "market_candidate_id": OPPORTUNITY_ID,
                "market_id": "market:validation",
                "research_run_id": "run_market_scan:validation",
                "label": "soldiers_following_generals",
                "status": "SHORTLIST",
                "seed_queries": ["why Roman soldiers followed generals"],
                "target_country": "US",
                "target_language": "en",
                "public_demand_evidence": [
                    {
                        "reference_id": "evidence:validation_foundation",
                        "reference_type": "youtube_market_scan",
                    }
                ],
                "observed_metrics": {"channel_count": 6, "video_count": 6},
                "derived_metrics": {"median_views_per_day": 24.466},
                "operator_verdict": None,
                "analyst_notes": "Research candidate only; no production decision.",
                "created_at": "2026-07-18T04:45:00Z",
            }
        ],
    )
    opportunity = next(
        item
        for item in niche_opportunity_registry.build_niche_opportunity_registry_view(
            root
        )["records"]
        if item["opportunity_id"] == OPPORTUNITY_ID
    )
    source_fingerprint = opportunity_review_ledger.source_fingerprint(opportunity)
    _write_json(
        root / "operator_reviews/opportunity_review_ledger.v1.json",
        {
            "schema_name": "research-opportunity-review-ledger",
            "schema_version": "1.0.0",
            "events": [
                {
                    "event_id": REVIEW_EVENT_ID,
                    "opportunity_id": OPPORTUNITY_ID,
                    "opportunity_source_type": "MARKET_CANDIDATE",
                    "previous_state": "PENDING_REVIEW",
                    "new_state": "SHORTLISTED",
                    "reviewer": "owner",
                    "reason": "Persisted demand, competition, trend, and audience evidence are available.",
                    "notes": "",
                    "source_ref": "pilot_01/discovery/market_scan/market_candidates.json",
                    "source_snapshot_fingerprint": source_fingerprint,
                    "recorded_at": "2026-07-22T17:27:53Z",
                    "reviewed_at": "2026-07-22T17:27:53Z",
                }
            ],
        },
    )
    profile = {
        "schema_name": channel_profile_lifecycle.SCHEMA_NAME,
        "schema_version": channel_profile_lifecycle.SCHEMA_VERSION,
        "channel_id": CHANNEL_ID,
        "channel_slug": CHANNEL_ID,
        "display_name": "Soldiers Following Generals (Validation)",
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
            "opportunity_id": OPPORTUNITY_ID,
            "source_ref": "pilot_01/discovery/market_scan/market_candidates.json",
            "source_fingerprint": source_fingerprint,
            "review_event_id": REVIEW_EVENT_ID,
            "draft_fingerprint": "b" * 64,
        },
        "creation_decision": {
            "decision": channel_profile_lifecycle.CREATE_APPROVAL,
            "decided_at": "2026-07-23T04:39:15+00:00",
        },
        "created_at": "2026-07-23T04:39:15+00:00",
        "updated_at": "2026-07-23T04:39:15+00:00",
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
    bootstrap = channel_project_bootstrap.create_project_bootstrap(
        root,
        CHANNEL_ID,
        {
            "project_id": PROJECT_ID,
            "display_title": "Soldiers Following Generals Validation Project",
        },
        now_iso="2026-07-23T05:18:56+00:00",
    )
    bootstrap_path = (
        root
        / bootstrap["workspace_path"]
        / channel_project_bootstrap.MANIFEST_FILENAME
    )
    plan = research_execution_plan.create_research_execution_plan(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        {
            "planning_request": {
                "decision": research_execution_plan.PLANNING_DECISION,
                "requested_by": "Owner",
                "request_reference": "test:research-foundation",
            },
            "research_objective": (
                "Build a deterministic research foundation from persisted evidence."
            ),
            "expected_bootstrap_sha256": hashlib.sha256(
                bootstrap_path.read_bytes()
            ).hexdigest(),
        },
        now_iso="2026-07-23T07:06:18+00:00",
    )
    return root, plan


def _binding() -> dict[str, str]:
    return {
        "workflow_profile_id": bounded_research_foundation.WORKFLOW_PROFILE_ID,
        "workflow_version": bounded_research_foundation.WORKFLOW_VERSION,
        "workflow_definition_sha256": (
            bounded_research_foundation.WORKFLOW_DEFINITION_SHA256
        ),
    }


def _command(plan: dict[str, object]) -> dict[str, object]:
    return {
        "expected_plan_fingerprint": plan["plan_fingerprint"],
        "workflow_binding": _binding(),
        "stage_id": bounded_research_foundation.STAGE_ID,
        "authorization": {
            "decision": bounded_research_foundation.AUTHORIZATION_DECISION,
            "authorized_by": "Owner",
            "authorization_reference": "test:bounded-research-foundation",
        },
        "provider_budget": 0,
        "stop_after_stage": True,
    }


def _project_dir(root: Path) -> Path:
    return root / "channels" / CHANNEL_ID / "projects" / PROJECT_ID


def test_generic_workflow_is_visible_without_changing_mist_defaults(
    tmp_path: Path,
) -> None:
    root = tmp_path / "runtime"
    ensure_workflow_assets(root)
    registry = channel_workflow.load_workflow_registry(root)
    profile = channel_workflow.build_workflow_profile_registry_view(
        root,
        workflow_id=bounded_research_foundation.WORKFLOW_PROFILE_ID,
        workflow_version=bounded_research_foundation.WORKFLOW_VERSION,
    )["profiles"][0]

    assert registry["channel_defaults"] == {
        "mist_of_ages": {"workflow_id": "mist_of_ages_assisted_content"}
    }
    assert profile["status"] == "AVAILABLE"
    assert profile["workflow_digest"] == (
        bounded_research_foundation.WORKFLOW_DEFINITION_SHA256
    )
    assert [stage["step_id"] for stage in profile["stages"]] == [
        bounded_research_foundation.STAGE_ID
    ]
    assert profile["stages"][0]["execution"] == {
        "provider": "NOT_CONFIGURED",
        "model": "NONE",
    }


def test_stage_creates_meaningful_zero_provider_artifact_without_external_inputs(
    tmp_path: Path,
) -> None:
    root, plan = _runtime(tmp_path)
    project_dir = _project_dir(root)
    bootstrap_before = _file_state(
        project_dir / channel_project_bootstrap.MANIFEST_FILENAME
    )
    plan_before = _file_state(project_dir / research_execution_plan.PLAN_FILENAME)

    result = bounded_research_foundation.execute_bounded_research_foundation(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        _command(plan),
        now_iso=FIXED_AT,
    )

    artifact = result["artifact"]
    execution = result["execution"]
    assert artifact["schema_name"] == "research-foundation-artifact"
    assert artifact["source_opportunity"]["opportunity_id"] == OPPORTUNITY_ID
    assert artifact["review_lineage"]["review_event_id"] == REVIEW_EVENT_ID
    assert artifact["factual_context"]["competition"]["metrics"] == {
        "channel_count": 6,
        "video_count": 6,
    }
    assert artifact["factual_context"]["trend"]["metrics"] == {
        "median_views_per_day": 24.466
    }
    assert {item["classification"] for item in artifact["evidence_inventory"]} == {
        "PERSISTED_SOURCE_EVIDENCE",
        "OWNER_REVIEW_DECISION",
    }
    assert all(
        item["evidence_status"] == "NOT_EVIDENCE"
        for item in artifact["bounded_research_questions"]
    )
    assert any(item["status"] == "NOT_PROVEN" for item in artifact["evidence_gaps"])
    assert artifact["provider_calls_performed"] == 0
    assert artifact["new_external_evidence_acquired"] is False
    assert execution["result"]["completed_stage_count"] == 1
    assert execution["result"]["downstream_stage_count"] == 0
    assert execution["result"]["next_stage_authorized"] is False
    assert not (project_dir / "competitor_reference.md").exists()
    assert not (project_dir / "competitor_transcript.txt").exists()
    assert _file_state(
        project_dir / channel_project_bootstrap.MANIFEST_FILENAME
    ) == bootstrap_before
    assert _file_state(project_dir / research_execution_plan.PLAN_FILENAME) == plan_before


def test_explicit_binding_budget_stage_and_plan_lineage_are_enforced(
    tmp_path: Path,
) -> None:
    root, plan = _runtime(tmp_path)
    cases = [
        (
            {**_command(plan), "workflow_binding": None},
            "EXPLICIT_WORKFLOW_BINDING_REQUIRED",
        ),
        (
            {**_command(plan), "provider_budget": 1},
            "PROVIDER_BUDGET_NOT_ALLOWED",
        ),
        (
            {**_command(plan), "stage_id": "RESEARCHING"},
            "UNSUPPORTED_BOUNDED_RESEARCH_STAGE",
        ),
        (
            {**_command(plan), "expected_plan_fingerprint": "0" * 64},
            "STALE_RESEARCH_PLAN",
        ),
        (
            {
                **_command(plan),
                "workflow_binding": {
                    **_binding(),
                    "workflow_definition_sha256": "0" * 64,
                },
            },
            "UNSUPPORTED_BOUNDED_WORKFLOW",
        ),
    ]
    for command, expected_code in cases:
        with pytest.raises(
            bounded_research_foundation.BoundedResearchFoundationError
        ) as excinfo:
            bounded_research_foundation.execute_bounded_research_foundation(
                root,
                CHANNEL_ID,
                PROJECT_ID,
                command,
            )
        assert excinfo.value.code == expected_code
    assert not (_project_dir(root) / bounded_research_foundation.RUN_DIRECTORY).exists()


def test_execution_never_selects_latest_or_default_implicitly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, plan = _runtime(tmp_path)

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("implicit workflow selection must not run")

    monkeypatch.setattr(channel_workflow, "get_channel_default_workflow", forbidden)
    monkeypatch.setattr(
        channel_workflow,
        "resolve_requested_channel_workflow_binding",
        forbidden,
    )
    result = bounded_research_foundation.execute_bounded_research_foundation(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        _command(plan),
        now_iso=FIXED_AT,
    )
    assert result["execution"]["workflow_binding"] == _binding()


def test_identical_retry_is_byte_timestamp_and_fingerprint_idempotent(
    tmp_path: Path,
) -> None:
    root, plan = _runtime(tmp_path)
    command = _command(plan)
    first = bounded_research_foundation.execute_bounded_research_foundation(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        command,
        now_iso=FIXED_AT,
    )
    run_dir = _project_dir(root) / bounded_research_foundation.RUN_DIRECTORY
    before = {
        path.name: _file_state(path)
        for path in run_dir.iterdir()
        if path.is_file()
    }

    second = bounded_research_foundation.execute_bounded_research_foundation(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        command,
        now_iso="2026-07-23T09:00:00+00:00",
    )

    after = {
        path.name: _file_state(path)
        for path in run_dir.iterdir()
        if path.is_file()
    }
    assert second == first
    assert after == before


def test_conflicting_retry_and_simulated_failure_leave_no_partial_result(
    tmp_path: Path,
) -> None:
    failure_root, failure_plan = _runtime(tmp_path / "failure")
    with pytest.raises(
        bounded_research_foundation.BoundedResearchFoundationError
    ) as excinfo:
        bounded_research_foundation.execute_bounded_research_foundation(
            failure_root,
            CHANNEL_ID,
            PROJECT_ID,
            _command(failure_plan),
            now_iso=FIXED_AT,
            fail_stage="before_publish",
        )
    assert excinfo.value.code == "BOUNDED_RESEARCH_WRITE_FAILED"
    failure_project = _project_dir(failure_root)
    assert not (
        failure_project / bounded_research_foundation.RUN_DIRECTORY
    ).exists()
    assert not list((failure_project / "research").glob("*.staged"))

    root, plan = _runtime(tmp_path / "conflict")
    bounded_research_foundation.execute_bounded_research_foundation(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        _command(plan),
        now_iso=FIXED_AT,
    )
    conflict = _command(plan)
    conflict["authorization"] = {
        **conflict["authorization"],
        "authorization_reference": "test:different-authorization",
    }
    with pytest.raises(
        bounded_research_foundation.BoundedResearchFoundationError
    ) as excinfo:
        bounded_research_foundation.execute_bounded_research_foundation(
            root,
            CHANNEL_ID,
            PROJECT_ID,
            conflict,
        )
    assert excinfo.value.code == "BOUNDED_RESEARCH_EXECUTION_CONFLICT"


def test_api_profile_summary_and_ui_expose_only_the_bounded_action(
    tmp_path: Path,
) -> None:
    root, plan = _runtime(tmp_path)

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("provider path must not run")

    context = ui_server.build_app_context(
        root=root,
        competitor_video_fetcher=forbidden,
        thumbnail_fetcher=forbidden,
        metrics_syncer=forbidden,
    )
    route = (
        f"/api/v2/channel-profiles/{CHANNEL_ID}/projects/{PROJECT_ID}/"
        "research-foundation-stage"
    )
    status, result = ui_server.dispatch_v2_request(
        "POST",
        route,
        _command(plan),
        context=context,
    )
    retry_status, retry = ui_server.dispatch_v2_request(
        "POST",
        route,
        _command(plan),
        context=context,
    )
    read_status, read = ui_server.dispatch_v2_request(
        "GET",
        route,
        context=context,
    )
    profile = channel_profile_registry.build_channel_profile_registry_view(
        root,
        channel_id=CHANNEL_ID,
    )["profiles"][0]

    assert status == 201
    assert retry_status == 200
    assert read_status == 200
    assert retry == result == read["result"]
    assert profile["bounded_research_foundations"][0]["result"] == result
    assert "Build Research Foundation" in ui_server.HTML_PAGE
    assert "Provider budget" in ui_server.HTML_PAGE
    assert "Stop after stage" in ui_server.HTML_PAGE
    assert "None will be acquired" in ui_server.HTML_PAGE
    assert "data-run-research-foundation" in ui_server.HTML_PAGE
    assert "Run All" not in ui_server.HTML_PAGE
    assert "Auto Research" not in ui_server.HTML_PAGE

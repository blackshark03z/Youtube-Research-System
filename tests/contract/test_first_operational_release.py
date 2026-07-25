from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from research_system.content_development.legacy import (
    bounded_provider_evidence,
    bounded_research_brief,
    owner_research_brief_flow,
    research_brief_content_adapter,
)
from research_system.content_development.narration.service import write_narration
from research_system.content_development.package.service import create_package
from research_system.content_development.projects.service import create_project, transition_project
from research_system.content_development.red_team.service import run_red_team
from research_system.content_development.research.evidence_ledger import write_evidence_ledger
from research_system.content_development.research.research_pack import write_research_pack
from research_system.content_development.retention.service import write_retention_outline
from research_system.content_development.service import finalize_content
from research_system.content_development.workspace.service import create_channel
from research_system.production_handoff.service import export_handoff
from research_system.production_package.format_contract import select_content_format
from research_system.production_package.service import export_operator_package
from research_system.shared.schemas.registry import SchemaRegistry
from research_system.shared.storage.atomic import atomic_write_text, read_json
from research_system.shared.validation.policies import validate_instance
from research_system.topic_decision.service import decide_topic
from tests.fixtures.phase6_fixture import (
    FIXED_CLOCK,
    channel_profile,
    domain_profile,
    topic_candidate,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_ROOT = REPOSITORY_ROOT / "channel_workspaces" / "mist_of_ages"
ROMAN_BRIEF = (
    RUNTIME_ROOT
    / "channels/validation_soldiers_following_generals/projects"
    / "soldiers_following_generals_validation_001/research/research_brief_v1/research_brief.json"
)
VALIDATION_ARTIFACT = (
    RUNTIME_ROOT
    / "channels/validation_soldiers_following_generals/projects"
    / "soldiers_following_generals_validation_001/research/research_foundation_v1/research_foundation.json"
)


def _observation_input() -> dict:
    channels = [
        {
            "channel_name": f"Historical Mechanisms Lab {index}",
            "channel_url": f"https://example.com/channel/historical-{index}",
            "subscriber_count": 4000 + index * 700,
            "video_count": 20 + index,
        }
        for index in range(1, 7)
    ]
    videos = [
        {
            "title": f"Observed mechanism case {index}",
            "url": f"https://example.com/video/mechanism-{index}",
            "channel_name": channels[index - 1]["channel_name"],
            "views": 1000 + index * 400,
        }
        for index in range(1, 7)
    ]
    return {
        "opportunity_evidence": {
            "summary": (
                "Six supplied videos across six supplied channels create a bounded "
                "observation set for a historical-mechanism brief."
            ),
            "median_views_per_day": 24.466,
        },
        "demand_reference": {
            "reference_id": "synthetic:historical_mechanisms",
            "reference_type": "owner_observation",
        },
        "observed_videos": videos,
        "observed_channels": channels,
        "notes": (
            "Synthetic source-backed fixture only. It contains no provider data, "
            "credentials, or factual historical conclusion."
        ),
    }


def _brief_payload() -> dict:
    return {
        "project_name": "Historical Mechanisms Operational Fixture",
        "research_question": "Why did soldiers follow generals against Rome?",
        "target_market": "US",
        "output_language": "English",
        "observation_input": _observation_input(),
    }


def _brief_project(root: Path, public_id: str) -> Path:
    record = read_json(root / owner_research_brief_flow.FLOW_ROOT / f"{public_id}.json")
    return root / "channels" / record["internal"]["channel_id"] / "projects" / record["internal"]["project_id"]


def _build_blocked_red_team_fixture(root: Path) -> dict:
    from tests.fixtures.phase6_fixture import create_fixture_project

    project_dir, manifest = create_fixture_project(root)
    transition_project(project_dir, "RESEARCHING", clock=FIXED_CLOCK)
    write_research_pack(project_dir, "# Synthetic evidence.\n", source_references=["source_blocked"], clock=FIXED_CLOCK)
    write_evidence_ledger(
        project_dir,
        [{
            "evidence_entry_id": "evidence_blocked",
            "claim_text": "This claim is explicitly false for the negative fixture.",
            "claim_status": "FALSE",
            "claim_status_profile": "history_v1",
            "content_project_id": manifest["content_project_id"],
            "source_references": [{
                "reference_id": "source_blocked",
                "reference_type": "synthetic_fixture",
                "location": "sources/blocked.md",
            }],
            "allowed_wording": "This claim is explicitly false for the negative fixture.",
            "prohibited_wording": [],
        }],
        clock=FIXED_CLOCK,
    )
    transition_project(project_dir, "PACKAGE_REVIEW", clock=FIXED_CLOCK)
    package = create_package(
        project_dir,
        package_version="1.0.0",
        primary_title="Blocked red-team fixture",
        thumbnail_concept="A readable conflict",
        package_promise="Test a blocked claim",
        first_15_second_proof="The fixture exposes the claim",
        demand_anchor="blocked claim",
        approval_status="APPROVED",
        operator_id="fixture_operator",
        clock=FIXED_CLOCK,
    )
    transition_project(project_dir, "WRITING", clock=FIXED_CLOCK)
    write_narration(project_dir, "This narration contains the blocked claim.", package=package)
    return run_red_team(
        project_dir,
        forbidden_claim_statuses={"FALSE"},
        operator_warning_override=True,
    )


def test_first_operational_release_closes_synthetic_brief_to_handoff(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden_provider(*args: object, **kwargs: object) -> None:
        raise AssertionError("provider-backed acquisition is outside this fixture")

    monkeypatch.setattr(
        bounded_provider_evidence,
        "execute_bounded_provider_evidence",
        forbidden_provider,
    )

    protected_before = {
        path: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (ROMAN_BRIEF, VALIDATION_ARTIFACT)
        if path.is_file()
    }
    root = tmp_path / "mist_of_ages"
    root.mkdir()
    payload = _brief_payload()

    created = owner_research_brief_flow.create_owner_research_brief(
        root,
        payload,
        now_iso=FIXED_CLOCK.now_iso(),
    )
    public_id = created["public_id"]
    flow_record = read_json(root / owner_research_brief_flow.FLOW_ROOT / f"{public_id}.json")
    project_dir = _brief_project(root, public_id)
    brief_path = project_dir / bounded_research_brief.ARTIFACT_RELATIVE_PATH
    brief = read_json(brief_path)
    brief_bytes_before = brief_path.read_bytes()
    bounded_research_brief.validate_research_brief_artifact(
        brief,
        expected_channel_id=flow_record["internal"]["channel_id"],
        expected_project_id=flow_record["internal"]["project_id"],
    )
    assert created["status"] == "COMPLETED"
    assert {len(brief["sections"]["OBSERVED_EVIDENCE"]["videos"]), len(brief["sections"]["OBSERVED_EVIDENCE"]["channels"])} == {6}
    assert brief["sections"]["OBSERVED_EVIDENCE"]["market_metrics"]["median_views_per_day"] == 24.466
    assert set(brief["sections"]) == {
        "OBSERVED_EVIDENCE",
        "DERIVED_ANALYSIS",
        "NOT_PROVEN",
        "PLANNING_QUESTIONS",
    }
    assert brief["counts"]["provider_calls"] == 0
    assert brief["counts"]["external_network_calls"] == 0

    retry = owner_research_brief_flow.create_owner_research_brief(
        root,
        payload,
        now_iso="2099-01-01T00:00:00+00:00",
    )
    assert retry == created

    continued = research_brief_content_adapter.continue_owner_research_brief_to_content_workflow(
        root,
        public_id,
    )
    assert continued["status"] == "CREATED"
    assert continued["topic_approval"] == {
        "status": "REQUIRED",
        "auto_approved": False,
        "next_action": "Approve or reject the selected topic through the existing Content Workflow.",
    }
    assert continued["current_gate"]["code"] == "EVIDENCE_LIMITED_NOT_SCRIPT_READY"
    assert continued["content_project"]["created"] is False

    input_dir = root / owner_research_brief_flow.INPUT_ROOT / public_id / "shortlist"
    shortlisted = read_json(input_dir / "topic_candidates.json")[0]
    candidate = topic_candidate(
        channel_id=flow_record["internal"]["channel_id"],
        topic_id=shortlisted["topic_candidate_id"],
    )
    candidate["topic_label"] = shortlisted["topic_label"]
    candidate["demand_anchor"] = shortlisted["demand_anchor"]
    candidate["one_sentence_premise"] = shortlisted["one_sentence_premise"]
    candidate["evidence_summary"] = (
        "Six observed videos across six observed channels support a bounded "
        "content angle; historical claims remain unproven."
    )
    candidate["observed_evidence"] = {
        "cross_channel_count": 6,
        "public_demand_metrics": {"median_outlier": 24.466},
        "supporting_channels": [item["youtube_channel_id"] for item in brief["sections"]["OBSERVED_EVIDENCE"]["channels"]],
        "supporting_video_candidates": [item["video_candidate_id"] for item in brief["sections"]["OBSERVED_EVIDENCE"]["videos"]],
    }
    candidate["hard_gate_failures"] = ["OBSERVATION_INPUT_DOES_NOT_PROVE_FACTUAL_CLAIMS"]
    assert candidate["topic_candidate_id"] == brief["selected_topic"]["topic_candidate_id"]
    assert candidate["topic_label"] == brief["selected_topic"]["topic_label"]
    hold = decide_topic(
        candidate,
        output_dir=root / "topic_decision_hold",
        operator_verdict="HOLD",
        operator_id="fixture_operator",
        decision_reason="Evidence boundary must be reviewed before approval.",
        clock=FIXED_CLOCK,
    )
    assert hold.approved_topic_candidate is None
    approved = decide_topic(
        candidate,
        output_dir=root / "topic_decision",
        operator_verdict="PRODUCE",
        operator_id="fixture_operator",
        decision_reason="Approve exactly one observed topic for bounded content work.",
        clock=FIXED_CLOCK,
    )
    assert approved.approved_topic_candidate["topic_candidate_id"] == candidate["topic_candidate_id"]

    channel_id = flow_record["internal"]["channel_id"]
    create_channel(
        root,
        channel_slug=channel_id,
        display_name="Synthetic Historical Mechanisms",
        youtube_channel_id="UCSYNTHETIC001",
        youtube_handle="@synthetic_history",
    )
    manifest = create_project(
        root,
        channel_slug=channel_id,
        approved_topic=approved.approved_topic_candidate,
        decision_record=approved.decision_record,
        channel_profile=channel_profile(channel_id, "Synthetic Historical Mechanisms"),
        domain_profile_reference=domain_profile(),
        source_video_id="synthetic-observation-001",
        source_video_url="https://example.com/video/synthetic-observation-001",
        source_metadata={"title": "Synthetic observation source", "channelTitle": "Synthetic observer"},
        project_name="historical mechanisms operational content",
        created_at=FIXED_CLOCK.now_iso(),
        clock=FIXED_CLOCK,
    )
    content_project = root / manifest["workspace_location"]
    select_content_format(content_project, profile="SHORT_FORM")
    atomic_write_text(
        content_project / "sources/owner_observation.md",
        "Synthetic owner observation source for the approved topic.\n",
        fsync=True,
    )
    transition_project(content_project, "RESEARCHING", clock=FIXED_CLOCK)
    write_research_pack(
        content_project,
        (
            "# Research Pack\n\n"
            "The supplied observation set contains six videos and six channels. "
            "It supports investigating a content angle, not a factual historical conclusion.\n"
        ),
        source_references=[continued["lineage"]["planning_request_reference"]],
        clock=FIXED_CLOCK,
    )
    write_evidence_ledger(
        content_project,
        [{
            "evidence_entry_id": "evidence_owner_observation_001",
            "claim_text": (
                "The six-video, six-channel observation set supports testing a "
                "historical-mechanism angle."
            ),
            "claim_status": "VERIFIED",
            "claim_status_profile": "history_v1",
            "content_project_id": manifest["content_project_id"],
            "source_references": [{
                "reference_id": "owner_observation_001",
                "reference_type": "owner_observation",
                "location": "sources/owner_observation.md",
            }],
            "allowed_wording": "The observation set supports testing a historical-mechanism angle.",
            "prohibited_wording": ["The observation set proves why soldiers followed generals."],
        }],
        clock=FIXED_CLOCK,
    )
    transition_project(content_project, "PACKAGE_REVIEW", clock=FIXED_CLOCK)
    package = create_package(
        content_project,
        package_version="1.0.0",
        primary_title="Why Did Soldiers Follow Generals?",
        thumbnail_concept="A soldier faces two paths: an army standard and a civic gate.",
        package_promise="Test the observed historical-mechanism question without overstating proof.",
        first_15_second_proof="The opening contrasts the observed content angle with the unanswered historical question.",
        demand_anchor="historical mechanism",
        approval_status="APPROVED",
        operator_id="fixture_operator",
        clock=FIXED_CLOCK,
    )
    transition_project(content_project, "WRITING", clock=FIXED_CLOCK)
    write_retention_outline(
        content_project,
        "# Retention Outline\n\nOpen with the question, test the observation, disclose the evidence gap, and stop before unsupported history.\n",
    )
    write_narration(
        content_project,
        (
            "This synthetic narration tests the observed historical mechanism. "
            "The supplied videos and channels indicate a usable content angle, "
            "but they do not prove the historical answer. " * 18
        ),
        package=package,
    )
    assert _build_blocked_red_team_fixture(tmp_path / "blocked_red_team")["status"] == "BLOCKED"
    assert run_red_team(
        content_project,
        forbidden_claim_statuses={"FALSE"},
        operator_warning_override=True,
    )["status"] == "PASS"
    finalize_content(
        content_project,
        description=(
            "A source-bounded research deliverable that separates observed demand "
            "from historical claims still requiring verification."
        ),
        hashtags=["#history", "#research"],
    )

    handoff = export_handoff(
        content_project,
        workspace_root=root,
        portfolio_id="portfolio_synthetic_validation",
        export_relative_root=f"{manifest['workspace_location']}/production_handoff",
        clock=FIXED_CLOCK,
    )
    handoff_dir = content_project / "production_handoff/v1"
    assert handoff["handoff_status"] == "EXPORTED"
    validate_instance(SchemaRegistry.from_repository(), "production_handoff", handoff)
    assert {path.name for path in handoff_dir.iterdir()} == {
        "content.md",
        "publishing_package.md",
        "production_handoff.json",
    }
    package_output = root / "operator_outputs/research_package_v1.0.0"
    package_result = export_operator_package(
        content_project,
        handoff_dir,
        package_output,
        clock=FIXED_CLOCK,
    )
    assert package_result == {
        "status": "PRODUCTION_PACKAGE_EXPORT_READY",
        "output": str(package_output),
        "package_id": package["package_id"],
        "package_version": "1.0.0",
        "validation_verdict": "PASS",
        "publication_status": "ELIGIBLE_AFTER_VALIDATION",
    }
    assert (package_output / "package_validation_report.json").is_file()
    assert not list(package_output.parent.glob(f".{package_output.name}.*"))
    assert handoff["downstream_compatibility"] == ["file_handoff_v1"]

    for path, expected in protected_before.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected

    secret_markers = ("RESEARCH_GEMINI_API_KEY", "AIza", "Bearer ")
    for path in root.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="ignore")
            assert not any(marker in text for marker in secret_markers), path

    assert brief_path.read_bytes() == brief_bytes_before

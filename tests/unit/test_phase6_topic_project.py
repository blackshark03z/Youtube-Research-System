from __future__ import annotations

import json
from pathlib import Path

import pytest

from research_system.content_development.projects.service import create_project, transition_project
from research_system.content_development.projects.state import validate_transition
from research_system.content_development.workspace.paths import project_directory
from research_system.content_development.workspace.service import create_channel, open_channel
from research_system.shared.schemas.registry import SchemaRegistry
from research_system.shared.validation.policies import validate_instance
from research_system.topic_decision.service import decide_topic
from tests.fixtures.phase6_fixture import (
    FIXED_CLOCK,
    channel_profile,
    create_fixture_project,
    domain_profile,
    produce_decision,
    setup_channel,
    topic_candidate,
)


def test_valid_topic_produce_writes_both_artifacts(tmp_path: Path) -> None:
    result = produce_decision(tmp_path)
    assert result.decision_record_path.is_file()
    assert result.approved_topic_path and result.approved_topic_path.is_file()
    validate_instance(SchemaRegistry.from_repository(), "topic_candidate", result.approved_topic_candidate)


@pytest.mark.parametrize("verdict", ["HOLD", "REJECT"])
def test_non_produce_does_not_create_approved_topic(tmp_path: Path, verdict: str) -> None:
    result = decide_topic(
        topic_candidate(), output_dir=tmp_path, operator_verdict=verdict,
        operator_id="operator", decision_reason="Not ready", clock=FIXED_CLOCK,
    )
    assert result.approved_topic_candidate is None
    assert not (tmp_path / "approved_topic_candidate.json").exists()


def test_operator_verdict_overrides_machine_recommendation(tmp_path: Path) -> None:
    result = decide_topic(
        topic_candidate(), output_dir=tmp_path, operator_verdict="HOLD",
        machine_recommendation="PRODUCE", operator_id="operator", decision_reason="Hold", clock=FIXED_CLOCK,
    )
    assert result.decision_record["operator_verdict"] == "HOLD"
    assert result.decision_record["machine_recommendation"] == "PRODUCE"


def test_hard_gate_failures_are_stored_individually(tmp_path: Path) -> None:
    candidate = topic_candidate()
    candidate["strategic_assessment"]["researchability"]["rating"] = "FAIL"
    candidate["strategic_assessment"]["one_image_conflict"]["rating"] = "FAIL"
    result = decide_topic(
        candidate, output_dir=tmp_path, operator_verdict="HOLD",
        operator_id="operator", decision_reason="Gates failed", clock=FIXED_CLOCK,
    )
    assert result.decision_record["failed_hard_gates"] == ["one_image_conflict", "researchability"]


def test_missing_required_candidate_evidence_is_rejected(tmp_path: Path) -> None:
    candidate = topic_candidate()
    del candidate["evidence_summary"]
    with pytest.raises(Exception, match="evidence_summary"):
        decide_topic(
            candidate, output_dir=tmp_path, operator_verdict="HOLD",
            operator_id="operator", decision_reason="Missing", clock=FIXED_CLOCK,
        )


def test_invalid_verdict_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="PRODUCE"):
        decide_topic(
            topic_candidate(), output_dir=tmp_path, operator_verdict="MAYBE",
            operator_id="operator", decision_reason="Invalid", clock=FIXED_CLOCK,
        )


def test_decision_revision_appends_audit_entry(tmp_path: Path) -> None:
    decide_topic(
        topic_candidate(), output_dir=tmp_path, operator_verdict="HOLD",
        operator_id="operator", decision_reason="Wait", clock=FIXED_CLOCK,
    )
    result = decide_topic(
        topic_candidate(), output_dir=tmp_path, operator_verdict="PRODUCE",
        operator_id="operator", decision_reason="Now ready", clock=FIXED_CLOCK,
    )
    history = json.loads((tmp_path / "decision_history.json").read_text(encoding="utf-8"))
    assert len(history) == 2
    assert result.decision_record["extensions"]["previous_decision_record_id"] == history[0]["decision_record_id"]


def test_channel_workspace_layout_and_utf8_display_name(tmp_path: Path) -> None:
    setup_channel(tmp_path)
    assert (tmp_path / "channels/channel_alpha/channel.json").is_file()
    assert (tmp_path / "channels/channel_alpha/projects").is_dir()
    assert (tmp_path / "secrets/youtube").is_dir()
    assert "Kênh Lịch Sử" in (tmp_path / "channels/channel_alpha/channel_profile.md").read_text(encoding="utf-8")


def test_existing_channel_reopens_without_rewrite(tmp_path: Path) -> None:
    setup_channel(tmp_path)
    before = (tmp_path / "channels/channel_alpha/channel.json").read_bytes()
    channel = open_channel(tmp_path, "channel_alpha")
    assert channel["youtube_channel_id"] == "UCALPHA001"
    assert (tmp_path / "channels/channel_alpha/channel.json").read_bytes() == before


def test_duplicate_channel_and_project_are_rejected(tmp_path: Path) -> None:
    project_dir, _ = create_fixture_project(tmp_path)
    with pytest.raises(Exception, match="Duplicate source_video_id"):
        decision = produce_decision(tmp_path, topic_id="topic_candidate_002")
        create_project(
            tmp_path,
            channel_slug="channel_alpha",
            approved_topic=decision.approved_topic_candidate,
            decision_record=decision.decision_record,
            channel_profile=channel_profile(),
            domain_profile_reference=domain_profile(),
            source_video_id="video_fixture_001",
            source_video_url="https://www.youtube.com/watch?v=video_fixture_001",
            source_metadata={"title": "Duplicate"},
            clock=FIXED_CLOCK,
        )
    assert project_dir.is_dir()


@pytest.mark.parametrize(
    ("current", "target"),
    [
        ("CREATED", "INPUTS_READY"),
        ("INPUTS_READY", "RESEARCHING"),
        ("RESEARCHING", "PACKAGE_REVIEW"),
        ("PACKAGE_REVIEW", "WRITING"),
        ("WRITING", "RED_TEAM"),
        ("RED_TEAM", "READY_FOR_HANDOFF"),
    ],
)
def test_minimum_state_flow_is_legal(current: str, target: str) -> None:
    validate_transition(current, target)


@pytest.mark.parametrize(
    ("current", "target"),
    [("CREATED", "WRITING"), ("INPUTS_READY", "READY_FOR_HANDOFF"), ("ARCHIVED", "CREATED")],
)
def test_invalid_state_transitions_fail(current: str, target: str) -> None:
    with pytest.raises(ValueError, match="invalid project transition"):
        validate_transition(current, target)


def test_blocked_requires_reason() -> None:
    with pytest.raises(ValueError, match="reason"):
        validate_transition("WRITING", "BLOCKED")
    validate_transition("WRITING", "BLOCKED", reason="Known issue")


def test_path_traversal_and_absolute_project_paths_rejected(tmp_path: Path) -> None:
    with pytest.raises((ValueError, Exception)):
        project_directory(tmp_path, "channel_alpha", "../other")
    with pytest.raises((ValueError, Exception)):
        project_directory(tmp_path, "channel_alpha", "C:\\other")


def test_same_topic_label_in_two_channels_does_not_collide(tmp_path: Path) -> None:
    first, _ = create_fixture_project(
        tmp_path, slug="channel_alpha", channel_id="channel_alpha",
        youtube_id="UCALPHA001", topic_id="topic_candidate_001", video_id="video_fixture_001",
    )
    second, _ = create_fixture_project(
        tmp_path, slug="channel_beta", channel_id="channel_beta",
        youtube_id="UCBETA002", topic_id="topic_candidate_002", video_id="video_fixture_002",
    )
    assert first.name == second.name
    assert first != second


def test_hold_decision_cannot_create_project(tmp_path: Path) -> None:
    setup_channel(tmp_path)
    result = decide_topic(
        topic_candidate(), output_dir=tmp_path / "hold", operator_verdict="HOLD",
        operator_id="operator", decision_reason="Hold", clock=FIXED_CLOCK,
    )
    assert result.approved_topic_candidate is None


def test_no_default_mist_of_ages_in_new_channel_metadata(tmp_path: Path) -> None:
    create_channel(
        tmp_path, channel_slug="new_channel", display_name="New Channel",
        youtube_channel_id="UCNEW0001", youtube_handle="@new",
    )
    assert "mist_of_ages" not in (tmp_path / "channels/new_channel/channel.json").read_text(encoding="utf-8").lower()

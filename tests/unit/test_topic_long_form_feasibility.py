from __future__ import annotations

import copy
from pathlib import Path

import pytest

from research_system.topic_decision.feasibility import evaluate_long_form_feasibility
from research_system.topic_decision.service import decide_topic
from tests.fixtures.phase6_fixture import FIXED_CLOCK, topic_candidate


def viable_assessment() -> dict:
    return {
        "estimated_depth_potential": "STRONG",
        "long_form_15_to_20_minute_feasibility": "SUPPORTED",
        "meaningful_chapter_count": 8,
        "available_case_studies": ["veteran household", "land allocation"],
        "likely_evidence_bearing_sections": 7,
        "source_availability": "STRONG",
        "counterargument_available": True,
        "major_reframe_potential": "STRONG",
        "central_question_minimum_answer_minutes": 16,
        "risk_of_forced_padding": "LOW",
    }


def test_viable_topic_recommends_versioned_high_depth_profile() -> None:
    result = evaluate_long_form_feasibility(viable_assessment())
    assert result["long_form_gate"] == "PASS"
    assert result["recommended_format"] == "LONG_FORM_HIGH_DEPTH_V1"
    assert result["verdict"] == "PRODUCE"


def test_thin_topic_is_not_forced_into_long_form() -> None:
    value = viable_assessment()
    value.update({
        "meaningful_chapter_count": 4,
        "likely_evidence_bearing_sections": 3,
        "central_question_minimum_answer_minutes": 7,
        "risk_of_forced_padding": "HIGH",
    })
    result = evaluate_long_form_feasibility(value)
    assert result["long_form_gate"] == "BLOCKED"
    assert result["recommended_format"] == "SHORT_FORM"
    assert result["verdict"] == "HOLD"


def test_decision_blocks_explicit_infeasible_long_form_promotion(tmp_path: Path) -> None:
    candidate = copy.deepcopy(topic_candidate())
    candidate.setdefault("extensions", {})["requested_format"] = "LONG_FORM_HIGH_DEPTH_V1"
    candidate["extensions"]["long_form_feasibility"] = {
        "meaningful_chapter_count": 3,
        "likely_evidence_bearing_sections": 2,
        "source_availability": "LIMITED",
        "central_question_minimum_answer_minutes": 6,
        "risk_of_forced_padding": "HIGH",
        "available_case_studies": [],
        "major_reframe_potential": "THIN",
    }
    with pytest.raises(ValueError, match="promotion blocked"):
        decide_topic(
            candidate,
            output_dir=tmp_path / "decision",
            operator_verdict="PRODUCE",
            operator_id="operator_primary",
            decision_reason="Attempted long form",
            clock=FIXED_CLOCK,
        )


def test_viable_topic_decision_records_feasibility_in_extensions(tmp_path: Path) -> None:
    candidate = copy.deepcopy(topic_candidate())
    candidate.setdefault("extensions", {})["requested_format"] = "LONG_FORM_HIGH_DEPTH_V1"
    candidate["extensions"]["long_form_feasibility"] = viable_assessment()
    result = decide_topic(
        candidate,
        output_dir=tmp_path / "decision",
        operator_verdict="PRODUCE",
        operator_id="operator_primary",
        decision_reason="Depth supported",
        clock=FIXED_CLOCK,
    )
    assert result.decision_record["extensions"]["long_form_feasibility"]["recommended_format"] == "LONG_FORM_HIGH_DEPTH_V1"


def test_infeasible_topic_can_proceed_only_with_explicit_short_form(tmp_path: Path) -> None:
    candidate = copy.deepcopy(topic_candidate())
    candidate.setdefault("extensions", {})["requested_format"] = "SHORT_FORM"
    candidate["extensions"]["long_form_feasibility"] = {
        "meaningful_chapter_count": 4,
        "likely_evidence_bearing_sections": 3,
        "source_availability": "SUFFICIENT",
        "central_question_minimum_answer_minutes": 7,
        "risk_of_forced_padding": "HIGH",
        "available_case_studies": ["one compact example"],
        "major_reframe_potential": "THIN",
    }
    result = decide_topic(
        candidate,
        output_dir=tmp_path / "decision",
        operator_verdict="PRODUCE",
        operator_id="operator_primary",
        decision_reason="Approved only as short form",
        clock=FIXED_CLOCK,
    )
    feasibility = result.decision_record["extensions"]["long_form_feasibility"]
    assert feasibility["long_form_gate"] == "BLOCKED"
    assert feasibility["recommended_format"] == "SHORT_FORM"

from __future__ import annotations

from typing import Any


HIGH_DEPTH_FORMAT = "LONG_FORM_HIGH_DEPTH_V1"


def default_long_form_feasibility() -> dict[str, Any]:
    return {
        "estimated_depth_potential": "UNKNOWN",
        "long_form_15_to_20_minute_feasibility": "UNASSESSED",
        "meaningful_chapter_count": 0,
        "available_case_studies": [],
        "likely_evidence_bearing_sections": 0,
        "source_availability": "UNASSESSED",
        "counterargument_available": False,
        "major_reframe_potential": "UNASSESSED",
        "central_question_minimum_answer_minutes": 0,
        "risk_of_forced_padding": "UNKNOWN",
        "recommended_format": "CUSTOM",
        "verdict": "HOLD",
    }


def evaluate_long_form_feasibility(value: dict[str, Any] | None) -> dict[str, Any]:
    assessment = dict(default_long_form_feasibility())
    if value:
        assessment.update(value)
    blockers: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    chapters = assessment.get("meaningful_chapter_count")
    evidence_sections = assessment.get("likely_evidence_bearing_sections")
    answer_minutes = assessment.get("central_question_minimum_answer_minutes")
    if not isinstance(chapters, int) or isinstance(chapters, bool) or chapters < 7:
        blockers.append({"code": "INSUFFICIENT_MEANINGFUL_CHAPTERS", "message": "Topic supports fewer than seven meaningful chapters."})
    if not isinstance(evidence_sections, int) or isinstance(evidence_sections, bool) or evidence_sections < 6:
        blockers.append({"code": "INSUFFICIENT_EVIDENCE_SECTIONS", "message": "Topic supports fewer than six likely evidence-bearing sections."})
    if assessment.get("source_availability") not in {"SUFFICIENT", "STRONG"}:
        blockers.append({"code": "SOURCE_AVAILABILITY_TOO_THIN", "message": "Available sources cannot yet support the package promise."})
    if not isinstance(answer_minutes, (int, float)) or isinstance(answer_minutes, bool) or answer_minutes < 15:
        blockers.append({"code": "QUESTION_ANSWERED_BELOW_LONG_FORM_MINIMUM", "message": "Central question can be answered in substantially less than 15 minutes."})
    if str(assessment.get("risk_of_forced_padding", "")).upper() in {"HIGH", "BLOCKED"}:
        blockers.append({"code": "FORCED_PADDING_RISK", "message": "Long-form extension would require padding or tangential background."})
    if not assessment.get("available_case_studies"):
        blockers.append({"code": "CASE_STUDY_AVAILABILITY_MISSING", "message": "No concrete case study is available for long-form development."})
    if assessment.get("counterargument_available") is not True:
        warnings.append({"code": "COUNTERARGUMENT_AVAILABILITY_THIN", "message": "No counterargument or contested interpretation is yet available."})
    if assessment.get("major_reframe_potential") not in {"SUFFICIENT", "STRONG"}:
        blockers.append({"code": "MAJOR_REFRAME_POTENTIAL_THIN", "message": "Topic lacks a supported major reframe."})

    if blockers:
        short_viable = (
            assessment.get("source_availability") in {"LIMITED", "SUFFICIENT", "STRONG"}
            and isinstance(answer_minutes, (int, float))
            and not isinstance(answer_minutes, bool)
            and answer_minutes > 0
        )
        recommended_format = "SHORT_FORM" if short_viable else "CUSTOM"
        verdict = "HOLD"
        status = "BLOCKED"
    else:
        recommended_format = HIGH_DEPTH_FORMAT
        verdict = "PRODUCE"
        status = "WARNING" if warnings else "PASS"
    return {
        "schema": "topic-long-form-feasibility/v1.1",
        **assessment,
        "recommended_format": recommended_format,
        "verdict": verdict,
        "long_form_gate": status,
        "blockers": blockers,
        "warnings": warnings,
    }


def candidate_feasibility(candidate: dict[str, Any]) -> dict[str, Any]:
    extensions = candidate.get("extensions")
    value = extensions.get("long_form_feasibility") if isinstance(extensions, dict) else None
    return evaluate_long_form_feasibility(value if isinstance(value, dict) else None)

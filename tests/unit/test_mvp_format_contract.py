from __future__ import annotations

import json
from pathlib import Path

import pytest

from research_system.production_package.format_contract import (
    build_format_contract,
    evaluate_format_duration,
    select_content_format,
)


def _project(tmp_path: Path, *, channel_id: str = "mist_of_ages") -> Path:
    project = tmp_path / "project"
    (project / "workflow").mkdir(parents=True)
    (project / "content_project_manifest.json").write_text(
        json.dumps({"content_project_id": "synthetic_validation_project", "channel_id": channel_id}),
        encoding="utf-8",
    )
    return project


def _narration(words: int, chapters: int) -> str:
    headings = "\n".join(f"## Synthetic Chapter {index}\n" for index in range(1, chapters + 1))
    return headings + "\n" + " ".join("fixture" for _ in range(words))


def test_valid_long_form_passes_deterministic_duration_gate(tmp_path: Path) -> None:
    project = _project(tmp_path)
    contract = select_content_format(project, profile="LONG_FORM")
    (project / "workflow/narration_v1.md").write_text(_narration(1200, 5), encoding="utf-8")
    result = evaluate_format_duration(project)
    assert contract["minimum_duration_seconds"] == 480
    assert result["validation_verdict"] == "PASS"
    assert result["narration_word_count"] >= 1200
    assert result["estimated_duration_seconds"] >= 480
    assert result["chapter_count"] == 5


def test_pilot_length_long_form_is_blocked(tmp_path: Path) -> None:
    project = _project(tmp_path)
    select_content_format(project, profile="LONG_FORM")
    (project / "workflow/narration_v1.md").write_text(_narration(185, 1), encoding="utf-8")
    result = evaluate_format_duration(project)
    codes = {item["code"] for item in result["validation_failures"]}
    assert result["validation_verdict"] == "BLOCKED"
    assert "NARRATION_WORD_COUNT_BELOW_MINIMUM" in codes
    assert "ESTIMATED_DURATION_BELOW_MINIMUM" in codes
    assert "CHAPTER_COUNT_BELOW_MINIMUM" in codes


def test_explicit_short_form_can_pass(tmp_path: Path) -> None:
    project = _project(tmp_path, channel_id="channel_without_default")
    select_content_format(project, profile="SHORT_FORM")
    (project / "workflow/narration_v1.md").write_text(_narration(100, 0), encoding="utf-8")
    result = evaluate_format_duration(project)
    assert result["selected_format_profile"] == "SHORT_FORM"
    assert result["validation_verdict"] == "PASS"
    assert result["estimated_duration_seconds"] == 40.0


def test_custom_missing_thresholds_is_blocked() -> None:
    with pytest.raises(ValueError, match="missing required thresholds"):
        build_format_contract("CUSTOM", custom={})


def test_valid_custom_profile_passes(tmp_path: Path) -> None:
    project = _project(tmp_path, channel_id="custom_channel")
    custom = {
        "target_duration_seconds": {"minimum": 100, "maximum": 240},
        "minimum_duration_seconds": 90,
        "target_narration_words": {"minimum": 250, "maximum": 600},
        "minimum_narration_words": 225,
        "minimum_chapters": 3,
        "estimated_speaking_rate_wpm": 150,
    }
    select_content_format(project, profile="CUSTOM", custom=custom)
    (project / "workflow/narration_v1.md").write_text(_narration(300, 3), encoding="utf-8")
    result = evaluate_format_duration(project)
    assert result["validation_verdict"] == "PASS"
    assert result["estimated_duration_seconds"] >= 120


def test_mist_of_ages_default_is_long_form(tmp_path: Path) -> None:
    project = _project(tmp_path)
    contract = select_content_format(project)
    assert contract["selected_format_profile"] == "LONG_FORM"
    assert contract["selection_source"] == "CHANNEL_DEFAULT_OPERATOR_CONFIRMED"

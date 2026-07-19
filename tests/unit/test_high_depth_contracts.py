from __future__ import annotations

from pathlib import Path

from research_system.production_package.high_depth import validate_high_depth_project
from research_system.content_development.package.service import create_package
from research_system.content_development.projects.service import transition_project
from research_system.production_package.format_contract import HIGH_DEPTH_PROFILE, select_content_format
from research_system.shared.storage.atomic import atomic_write_json, read_json
from tests.fixtures.high_depth_fixture import build_high_depth_project, high_depth_narration
from tests.fixtures.phase6_fixture import FIXED_CLOCK, create_fixture_project


def test_valid_high_depth_long_form_passes_all_gates(tmp_path: Path) -> None:
    project, _, _ = build_high_depth_project(tmp_path)
    report = validate_high_depth_project(project)
    assert report["overall_verdict"] == "PASS"
    assert {name: gate["status"] for name, gate in report["gates"].items()} == {
        "depth": "PASS",
        "evidence_coverage": "PASS",
        "source_diversity": "PASS",
        "retention": "PASS",
        "anti_padding": "PASS",
        "format": "PASS",
    }
    metrics = report["gates"]["format"]["metrics"]
    assert 2300 <= metrics["narration_word_count"] <= 3000
    assert metrics["estimated_duration_seconds"] >= 900
    assert metrics["chapter_count"] == 8
    assert metrics["evidence_bearing_section_count"] == 8


def test_short_long_form_is_blocked_by_hard_minimums(tmp_path: Path) -> None:
    project, _, _ = build_high_depth_project(tmp_path)
    (project / "workflow/narration_v1.md").write_text(
        "\n".join(f"## Chapter {index}\n" for index in range(1, 8)) + "\n" + " ".join("short" for _ in range(1500)),
        encoding="utf-8",
    )
    report = validate_high_depth_project(project)
    codes = {item["code"] for item in report["gates"]["format"]["failures"]}
    assert report["overall_verdict"] == "BLOCKED"
    assert {"NARRATION_WORD_COUNT_BELOW_MINIMUM", "ESTIMATED_DURATION_BELOW_MINIMUM"} <= codes


def test_word_count_pass_with_repeated_prose_is_blocked(tmp_path: Path) -> None:
    project, _, _ = build_high_depth_project(tmp_path, repeated=True)
    report = validate_high_depth_project(project)
    anti_padding = report["gates"]["anti_padding"]
    assert report["gates"]["format"]["metrics"]["narration_word_count"] >= 2200
    assert anti_padding["status"] == "BLOCKED"
    assert {item["code"] for item in anti_padding["failures"]} & {
        "CHAPTER_NOVELTY_TOO_LOW",
        "WORD_MINIMUM_REACHED_BY_DUPLICATION",
        "DURATION_MINIMUM_REACHED_BY_DUPLICATION",
    }


def test_duration_pass_with_too_few_evidence_sections_is_blocked(tmp_path: Path) -> None:
    project, _, _ = build_high_depth_project(tmp_path)
    path = project / "workflow/evidence_coverage_contract.json"
    coverage = read_json(path)
    for claim in coverage["major_claims"][5:]:
        claim["section_id"] = "chapter_05"
    atomic_write_json(path, coverage, fsync=True)
    report = validate_high_depth_project(project)
    assert report["gates"]["format"]["metrics"]["estimated_duration_seconds"] >= 900
    assert report["gates"]["evidence_coverage"]["status"] == "BLOCKED"
    assert any(item["code"] == "EVIDENCE_BEARING_SECTIONS_BELOW_MINIMUM" for item in report["blockers"])


def test_evidence_pass_with_retention_failure_is_blocked(tmp_path: Path) -> None:
    project, _, _ = build_high_depth_project(tmp_path)
    path = project / "workflow/retention_contract.json"
    retention = read_json(path)
    retention["major_reframe"] = ""
    retention["ending_resolves_central_question"] = False
    atomic_write_json(path, retention, fsync=True)
    report = validate_high_depth_project(project)
    assert report["gates"]["evidence_coverage"]["status"] == "PASS"
    assert report["gates"]["retention"]["status"] == "BLOCKED"


def test_competitor_lead_cannot_validate_a_historical_claim(tmp_path: Path) -> None:
    project, _, _ = build_high_depth_project(tmp_path)
    path = project / "workflow/source_diversity_contract.json"
    sources = read_json(path)
    sources["sources"][0]["source_role"] = "COMPETITOR_LEAD"
    atomic_write_json(path, sources, fsync=True)
    report = validate_high_depth_project(project)
    assert report["gates"]["source_diversity"]["status"] == "BLOCKED"
    assert any(item["code"] == "NON_VALIDATING_SOURCE_ROLE" for item in report["blockers"])


def test_competitor_transcript_cannot_be_reclassified_as_historical_source(tmp_path: Path) -> None:
    project, _, _ = build_high_depth_project(tmp_path)
    path = project / "workflow/evidence_ledger.json"
    ledger = read_json(path)
    ledger[0]["source_references"][0]["reference_type"] = "competitor_transcript"
    atomic_write_json(path, ledger, fsync=True)
    report = validate_high_depth_project(project)
    assert any(item["code"] == "COMPETITOR_TRANSCRIPT_USED_AS_HISTORICAL_SOURCE" for item in report["blockers"])


def test_retention_structure_must_match_narration(tmp_path: Path) -> None:
    project, _, _ = build_high_depth_project(tmp_path)
    path = project / "workflow/retention_contract.json"
    retention = read_json(path)
    retention["chapters"] = retention["chapters"][:-1]
    atomic_write_json(path, retention, fsync=True)
    report = validate_high_depth_project(project)
    assert any(item["code"] == "CHAPTER_STRUCTURE_DIVERGENCE" for item in report["blockers"])


def test_soft_maximum_only_warns_when_depth_and_novelty_pass(tmp_path: Path) -> None:
    project, _, _ = build_high_depth_project(tmp_path)
    (project / "workflow/narration_v1.md").write_text(high_depth_narration() + high_depth_narration(), encoding="utf-8")
    report = validate_high_depth_project(project)
    assert any(item["code"] == "SOFT_MAXIMUM_DURATION_EXCEEDED" for item in report["warnings"])


def test_package_approval_uses_shared_high_depth_validator(tmp_path: Path) -> None:
    project, _ = create_fixture_project(tmp_path)
    select_content_format(project, profile=HIGH_DEPTH_PROFILE)
    transition_project(project, "RESEARCHING", clock=FIXED_CLOCK)
    transition_project(project, "PACKAGE_REVIEW", clock=FIXED_CLOCK)
    try:
        create_package(
            project,
            package_version="1.1.0",
            primary_title="Blocked package",
            thumbnail_concept="A single conflict",
            package_promise="A promise without depth contracts",
            first_15_second_proof="Immediate proof",
            demand_anchor="blocked depth",
            approval_status="APPROVED",
            operator_id="operator_primary",
            clock=FIXED_CLOCK,
        )
    except ValueError as exc:
        assert "high-depth contract" in str(exc)
    else:
        raise AssertionError("package approval should fail closed without high-depth contracts")

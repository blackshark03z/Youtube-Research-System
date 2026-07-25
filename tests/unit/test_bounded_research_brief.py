from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from research_system.content_development.legacy import (
    bounded_provider_evidence,
    bounded_research_brief,
    bounded_research_foundation,
    channel_workflow,
)
from research_system.content_development.workspace.legacy_adapter import (
    ensure_workflow_assets,
)
from tests.unit.test_bounded_research_foundation import (
    CHANNEL_ID,
    PROJECT_ID,
    _command as foundation_command,
    _project_dir,
    _runtime as foundation_runtime,
)


FIXED_AT = "2026-07-23T15:00:00+00:00"
SELECTED_TOPIC_ID = "topic:pilot01:soldiers_followed_generals"


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _file_state(path: Path) -> tuple[bytes, int]:
    return path.read_bytes(), path.stat().st_mtime_ns


def _topic(
    topic_id: str,
    label: str,
    demand_anchor: str,
    *,
    recommendation: str,
    rank: int,
    video_count: int,
    channel_count: int,
) -> dict[str, object]:
    return {
        "schema_name": "topic_candidate",
        "schema_version": "1.0.0",
        "topic_candidate_id": topic_id,
        "topic_label": label,
        "candidate_status": "SHORTLIST",
        "channel_id": "mist_of_ages",
        "research_run_id": "run_market_scan:validation",
        "demand_anchor": demand_anchor,
        "one_sentence_premise": (
            "Roman soldiers followed individual generals into civil war because "
            "pay, loot, land, and survival increasingly came from commanders."
        ),
        "decision_state": {"machine_recommendation": recommendation},
        "hard_gate_failures": (
            ["PUBLIC_DEMAND_EVIDENCE_IS_NOT_SPECIFIC_TO_SOLDIER_LOYALTY"]
            if topic_id == SELECTED_TOPIC_ID
            else []
        ),
        "observed_evidence": {
            "supporting_video_candidates": [
                "video_candidate:1",
                "video_candidate:2",
                "video_candidate:3",
            ]
            if topic_id == SELECTED_TOPIC_ID
            else [],
            "supporting_channels": ["channel:1", "channel:2", "channel:3"]
            if topic_id == SELECTED_TOPIC_ID
            else [],
            "public_demand_metrics": {
                "cluster_video_count": video_count,
                "cluster_channel_count": channel_count,
                "cluster_median_views_per_day": 24.466,
            },
        },
        "extensions": {"operator_rank": rank},
    }


def _seed_brief_sources(tmp_path: Path) -> None:
    root = tmp_path / "runtime"
    scan = root / "pilot_01/discovery/market_scan"
    topics = [
        _topic(
            "topic:pilot01:roman_veterans_land",
            "How Rome's Victories Turned Soldiers Against the Republic",
            "Roman veterans and land",
            recommendation="PRODUCE",
            rank=1,
            video_count=8,
            channel_count=8,
        ),
        _topic(
            SELECTED_TOPIC_ID,
            "Why Roman Soldiers Followed Generals Against Rome",
            "why Roman soldiers followed generals",
            recommendation="HOLD",
            rank=2,
            video_count=6,
            channel_count=6,
        ),
        _topic(
            "topic:pilot01:victories_destroyed_farmers",
            "How Rome's Victories Destroyed the Farmers Who Won Them",
            "Rome victories hurting ordinary citizens",
            recommendation="REJECT",
            rank=3,
            video_count=0,
            channel_count=0,
        ),
    ]
    _write_json(root / "pilot_01/shortlist/topic_candidates.json", topics)

    videos = []
    channels = []
    for index in range(1, 7):
        videos.append(
            {
                "video_candidate_id": f"video_candidate:{index}",
                "video_id": f"video{index}",
                "title": f"Observed Roman video {index}",
                "url": f"https://www.youtube.com/watch?v=video{index}",
                "channel_id": f"channel:{index}",
                "source_query": "why Roman soldiers followed generals",
                "search_rank": index,
                "observed_metrics": {"views": index * 1000},
            }
        )
        channels.append(
            {
                "youtube_channel_id": f"channel:{index}",
                "channel_name": f"Observed Channel {index}",
                "channel_url": f"https://www.youtube.com/channel/channel{index}",
                "subscriber_count": index * 100,
                "video_count": index * 10,
            }
        )
    _write_json(scan / "video_candidates.json", videos)
    _write_json(scan / "channel_candidates.json", channels)


def _runtime(tmp_path: Path) -> tuple[Path, dict[str, object]]:
    _seed_brief_sources(tmp_path)
    root, plan = foundation_runtime(tmp_path)
    foundation = bounded_research_foundation.execute_bounded_research_foundation(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        foundation_command(plan),
        now_iso="2026-07-23T09:18:16+00:00",
    )
    marker = {
        "schema_name": "bounded-provider-evidence-recovery",
        "schema_version": "1.0.0",
        "request_state": "TERMINAL_UNRECOVERABLE",
        "reconciliation": {
            "outcome": "TERMINAL_UNRECOVERABLE",
            "retry_authorized": False,
            "canonical_artifact_created": False,
        },
    }
    _write_json(
        _project_dir(root) / bounded_research_brief.RECOVERY_RELATIVE_PATH,
        marker,
    )
    return root, foundation


def _binding() -> dict[str, str]:
    return {
        "workflow_profile_id": bounded_research_brief.WORKFLOW_PROFILE_ID,
        "workflow_version": bounded_research_brief.WORKFLOW_VERSION,
        "workflow_definition_sha256": (
            bounded_research_brief.WORKFLOW_DEFINITION_SHA256
        ),
    }


def _command(
    root: Path,
    foundation: dict[str, object],
) -> dict[str, object]:
    foundation_path = (
        _project_dir(root) / bounded_research_brief.FOUNDATION_RELATIVE_PATH
    )
    return {
        "expected_foundation_fingerprint": foundation["artifact"][
            "artifact_fingerprint"
        ],
        "expected_foundation_sha256": hashlib.sha256(
            foundation_path.read_bytes()
        ).hexdigest(),
        "workflow_binding": _binding(),
        "stage_id": bounded_research_brief.STAGE_ID,
        "provider_budget": 0,
        "stop_after_stage": True,
    }


def test_workflow_is_registered_without_changing_existing_shas_or_defaults(
    tmp_path: Path,
) -> None:
    root = tmp_path / "runtime"
    ensure_workflow_assets(root)
    registry = channel_workflow.load_workflow_registry(root)

    assert registry["channel_defaults"] == {
        "mist_of_ages": {"workflow_id": "mist_of_ages_assisted_content"}
    }
    assert registry["workflows"]["mist_of_ages_assisted_content"]["versions"]["1"][
        "definition_sha256"
    ] == "BF0845A079F4083BB1AC8101AA8846D00577C738EAA2DCDAB582FDB4A4E9935E"
    assert registry["workflows"]["research_foundation_zero_provider"]["versions"][
        "1"
    ]["definition_sha256"] == (
        "D307EAE816E03A13A1568B5062538CBA6BD32994B5268398E6B0C8BCBC97C83E"
    )
    assert registry["workflows"]["historical_evidence_acquisition_gemini"][
        "versions"
    ]["1"]["definition_sha256"] == (
        "F884C108A5B0072CBCDFB91B06A3D52B74DD878429F8606810A96DCBB2461BFC"
    )
    foundation_definition = channel_workflow.load_workflow_definition(
        root,
        "research_foundation_zero_provider",
        "1",
    )
    mist_definition = channel_workflow.load_workflow_definition(
        root,
        "mist_of_ages_assisted_content",
        "3",
    )
    definition = channel_workflow.load_workflow_definition(
        root,
        bounded_research_brief.WORKFLOW_PROFILE_ID,
        bounded_research_brief.WORKFLOW_VERSION,
    )
    assert [step["step_id"] for step in foundation_definition["steps"]] == [
        "build_research_foundation"
    ]
    assert mist_definition["workflow_id"] == "mist_of_ages_assisted_content"
    assert [step["step_id"] for step in definition["steps"]] == [
        bounded_research_brief.STAGE_ID
    ]
    assert definition["steps"][0]["required_model"] == "NONE"


def test_compiles_one_evidence_limited_human_usable_brief(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, foundation = _runtime(tmp_path)
    project = _project_dir(root)
    foundation_path = project / bounded_research_brief.FOUNDATION_RELATIVE_PATH
    marker_path = project / bounded_research_brief.RECOVERY_RELATIVE_PATH
    foundation_before = _file_state(foundation_path)
    marker_before = _file_state(marker_path)

    def forbidden_provider(*args: object, **kwargs: object) -> None:
        raise AssertionError("provider adapter must not be invoked")

    monkeypatch.setattr(
        bounded_provider_evidence,
        "execute_bounded_provider_evidence",
        forbidden_provider,
    )
    result = bounded_research_brief.execute_bounded_research_brief(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        _command(root, foundation),
        now_iso=FIXED_AT,
    )

    artifact = result["artifact"]
    observed = artifact["sections"]["OBSERVED_EVIDENCE"]
    assert artifact["schema_name"] == "research-brief-artifact"
    assert artifact["schema_version"] == "1.0.0"
    assert artifact["evidence_status"] == "EVIDENCE_LIMITED"
    assert artifact["script_readiness"] == "NOT_SCRIPT_READY"
    assert artifact["selected_topic"]["topic_candidate_id"] == SELECTED_TOPIC_ID
    assert artifact["selected_topic"]["evaluated_candidate_count"] == 3
    assert artifact["selected_topic"]["selection_scores"][0][
        "exact_seed_query_anchor_match"
    ] is True
    assert observed["market_metrics"]["median_views_per_day"] == 24.466
    assert len(observed["videos"]) == 6
    assert len(observed["channels"]) == 6
    assert all(item["source_ref"] for item in observed["videos"])
    assert all(item["source_ref"] for item in observed["channels"])
    assert artifact["sections"]["DERIVED_ANALYSIS"]["classification"] == (
        "DERIVED_ANALYSIS"
    )
    assert artifact["sections"]["NOT_PROVEN"][
        "historical_mechanism_evidence"
    ] == "NOT_PROVEN"
    questions = artifact["sections"]["PLANNING_QUESTIONS"]["questions"]
    assert len(questions) == 3
    assert all(item["evidence_status"] == "NOT_EVIDENCE" for item in questions)
    assert all(
        item["classification"] == "DERIVED_PLANNING_QUESTION"
        for item in questions
    )
    assert artifact["counts"] == {
        "selected_topics": 1,
        "research_briefs": 1,
        "observed_videos": 6,
        "observed_channels": 6,
        "provider_calls": 0,
        "external_network_calls": 0,
        "scripts": 0,
        "jobs": 0,
        "production_packages": 0,
        "downstream_content_development_projects": 0,
    }
    assert _file_state(foundation_path) == foundation_before
    assert _file_state(marker_path) == marker_before
    assert not (project / bounded_research_brief.PROVIDER_ARTIFACT_RELATIVE_PATH).exists()
    assert "RESEARCH_GEMINI_API_KEY" not in json.dumps(result)


def test_atomic_publication_leaves_no_partial_canonical_artifact(
    tmp_path: Path,
) -> None:
    root, foundation = _runtime(tmp_path)
    project = _project_dir(root)
    with pytest.raises(bounded_research_brief.BoundedResearchBriefError) as excinfo:
        bounded_research_brief.execute_bounded_research_brief(
            root,
            CHANNEL_ID,
            PROJECT_ID,
            _command(root, foundation),
            now_iso=FIXED_AT,
            fail_stage="before_publish",
        )

    assert excinfo.value.code == "RESEARCH_BRIEF_WRITE_FAILED"
    assert not (project / bounded_research_brief.RUN_DIRECTORY).exists()
    assert not list((project / "research").glob(".research_brief_v1.*.staged"))


def test_identical_rerun_preserves_bytes_mtime_and_fingerprint(
    tmp_path: Path,
) -> None:
    root, foundation = _runtime(tmp_path)
    command = _command(root, foundation)
    first = bounded_research_brief.execute_bounded_research_brief(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        command,
        now_iso=FIXED_AT,
    )
    run_dir = _project_dir(root) / bounded_research_brief.RUN_DIRECTORY
    before = {
        path.name: _file_state(path)
        for path in run_dir.iterdir()
        if path.is_file()
    }

    second = bounded_research_brief.execute_bounded_research_brief(
        root,
        CHANNEL_ID,
        PROJECT_ID,
        command,
        now_iso="2026-07-23T16:00:00+00:00",
    )
    after = {
        path.name: _file_state(path)
        for path in run_dir.iterdir()
        if path.is_file()
    }

    assert second == first
    assert after == before
    assert second["artifact"]["artifact_fingerprint"] == first["artifact"][
        "artifact_fingerprint"
    ]


def test_stale_foundation_and_source_lineage_fail_closed(
    tmp_path: Path,
) -> None:
    stale_root, stale_foundation = _runtime(tmp_path / "foundation")
    stale_command = _command(stale_root, stale_foundation)
    stale_command["expected_foundation_sha256"] = "0" * 64
    with pytest.raises(bounded_research_brief.BoundedResearchBriefError) as excinfo:
        bounded_research_brief.execute_bounded_research_brief(
            stale_root,
            CHANNEL_ID,
            PROJECT_ID,
            stale_command,
        )
    assert excinfo.value.code == "STALE_RESEARCH_FOUNDATION"

    source_root, source_foundation = _runtime(tmp_path / "source")
    market_path = (
        source_root / "pilot_01/discovery/market_scan/market_candidates.json"
    )
    market = json.loads(market_path.read_text(encoding="utf-8"))
    market[0]["derived_metrics"]["median_views_per_day"] = 99.0
    _write_json(market_path, market)
    with pytest.raises(bounded_research_brief.BoundedResearchBriefError) as excinfo:
        bounded_research_brief.execute_bounded_research_brief(
            source_root,
            CHANNEL_ID,
            PROJECT_ID,
            _command(source_root, source_foundation),
        )
    assert excinfo.value.code == "STALE_FOUNDATION_SOURCE_LINEAGE"
    assert not (
        _project_dir(source_root) / bounded_research_brief.RUN_DIRECTORY
    ).exists()


def test_command_rejects_provider_budget_downstream_stage_and_nonterminal_recovery(
    tmp_path: Path,
) -> None:
    root, foundation = _runtime(tmp_path)
    cases = [
        (
            {**_command(root, foundation), "provider_budget": 1},
            "PROVIDER_BUDGET_NOT_ALLOWED",
        ),
        (
            {**_command(root, foundation), "stage_id": "write_script"},
            "UNSUPPORTED_RESEARCH_BRIEF_STAGE",
        ),
        (
            {**_command(root, foundation), "stop_after_stage": False},
            "STOP_AFTER_STAGE_REQUIRED",
        ),
    ]
    for command, expected_code in cases:
        with pytest.raises(
            bounded_research_brief.BoundedResearchBriefError
        ) as excinfo:
            bounded_research_brief.execute_bounded_research_brief(
                root,
                CHANNEL_ID,
                PROJECT_ID,
                command,
            )
        assert excinfo.value.code == expected_code

    marker_path = (
        _project_dir(root) / bounded_research_brief.RECOVERY_RELATIVE_PATH
    )
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    marker["request_state"] = "REQUEST_IN_FLIGHT"
    _write_json(marker_path, marker)
    with pytest.raises(bounded_research_brief.BoundedResearchBriefError) as excinfo:
        bounded_research_brief.execute_bounded_research_brief(
            root,
            CHANNEL_ID,
            PROJECT_ID,
            _command(root, foundation),
        )
    assert excinfo.value.code == "TERMINAL_PROVIDER_RECOVERY_REQUIRED"

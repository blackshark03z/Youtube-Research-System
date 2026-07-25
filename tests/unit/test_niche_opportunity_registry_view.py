from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from research_system.content_development.legacy import niche_opportunity_registry, ui_server


def _file_hashes(root: Path) -> dict[str, str]:
    hashes = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            hashes[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def _file_mtimes(root: Path) -> dict[str, int]:
    mtimes = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            mtimes[path.relative_to(root).as_posix()] = path.stat().st_mtime_ns
    return mtimes


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _runtime_with_candidates(tmp_path: Path) -> Path:
    root = tmp_path / "runtime"
    run_dir = root / "operator_outputs" / "market_run"
    _write_json(
        run_dir / "research_run_manifest.json",
        {"channel_id": "mist_of_ages", "run_status": "COMPLETED"},
    )
    _write_json(
        run_dir / "market_candidates.json",
        [
            {
                "market_candidate_id": "market_candidate:rough_historical_explainers",
                "market_id": "market:rough_historical_explainers",
                "channel_id": "mist_of_ages",
                "research_run_id": "run:history",
                "label": "Rough historical explainers",
                "target_language": "en",
                "target_country": "US",
                "seed_queries": ["history explained"],
                "public_demand_evidence": [{"kind": "youtube_search", "query": "history explained"}],
                "observed_metrics": {"video_count": 12, "channel_count": 3},
                "derived_metrics": {"median_views_per_day": 1200},
                "analyst_notes": "Durable public-history interest with approachable visuals.",
                "status": "SHORTLIST",
                "created_at": "2026-07-22T08:00:00Z",
            }
        ],
    )
    _write_json(
        run_dir / "topic_candidates.json",
        [
            {
                "topic_candidate_id": "topic_candidate:smoke_cave",
                "market_id": "market:rough_historical_explainers",
                "channel_id": "mist_of_ages",
                "research_run_id": "run:history",
                "domain_profile": "rough historical editorial",
                "topic_label": "The smoke-filled cave parliament",
                "one_sentence_premise": "A focused topic candidate inside the historical explainer niche.",
                "demand_anchor": "Public interest in unusual medieval civic rituals.",
                "evidence_summary": "Topic evidence is present but remains topic-level.",
                "candidate_status": "SHORTLIST",
                "observed_evidence": {
                    "public_demand_metrics": {"search_result_count": 8},
                    "supporting_channels": [{"channel_id": "UCExample"}],
                    "supporting_video_candidates": [{"video_id": "abc123"}],
                },
                "extensions": {"long_form_feasibility": "NOT_PROVEN"},
                "created_at": "2026-07-22T08:30:00Z",
            }
        ],
    )
    return root


def test_market_candidates_load_as_read_only_niche_level_opportunities(tmp_path: Path) -> None:
    root = _runtime_with_candidates(tmp_path)

    payload = niche_opportunity_registry.build_niche_opportunity_registry_view(root)
    market = next(record for record in payload["records"] if record["source_type"] == "MARKET_CANDIDATE")

    assert payload["read_only"] is True
    assert payload["write_actions"] == []
    assert payload["registry_location"] == "market_candidates.json; topic_candidates.json"
    assert market["source_classification"] == "CANONICAL_STRUCTURED_SOURCE"
    assert market["opportunity_level"] == "NICHE_LEVEL"
    assert market["identity_status"] == "PRESENT"
    assert market["opportunity_id"] == "market_candidate:rough_historical_explainers"
    assert market["linked_topic_candidate_count"] == 1


def test_topic_candidates_remain_topic_level_not_niche_opportunities(tmp_path: Path) -> None:
    root = _runtime_with_candidates(tmp_path)

    payload = niche_opportunity_registry.build_niche_opportunity_registry_view(root)
    topic = next(record for record in payload["records"] if record["source_type"] == "TOPIC_CANDIDATE")

    assert topic["source_classification"] == "TOPIC_LEVEL_NOT_NICHE_LEVEL"
    assert topic["opportunity_level"] == "TOPIC_LEVEL"
    assert topic["opportunity_id"] is None
    assert topic["topic_candidate_id"] == "topic_candidate:smoke_cave"


def test_missing_stable_identity_is_explicit_missing_without_fabricated_id(tmp_path: Path) -> None:
    root = tmp_path / "runtime"
    _write_json(root / "scan" / "market_candidates.json", [{"label": "Unidentified candidate"}])

    payload = niche_opportunity_registry.build_niche_opportunity_registry_view(root)
    record = payload["records"][0]

    assert record["identity_status"] == "MISSING"
    assert record["safe_read_key"] is None
    assert record["opportunity_id"] is None
    assert record["diagnostics"][0]["code"] == "OPPORTUNITY_IDENTITY_MISSING"


def test_missing_optional_evidence_returns_not_available_states(tmp_path: Path) -> None:
    root = tmp_path / "runtime"
    _write_json(
        root / "scan" / "market_candidates.json",
        [{"market_candidate_id": "market_candidate:minimal", "label": "Minimal candidate"}],
    )

    record = niche_opportunity_registry.build_niche_opportunity_registry_view(root)["records"][0]

    assert record["channel_id"] == "NOT_CONFIGURED"
    assert record["demand_evidence_summary"]["status"] == "NOT_AVAILABLE"
    assert record["competition_evidence_summary"]["status"] == "NOT_AVAILABLE"
    assert record["trend_freshness_evidence"]["status"] == "NOT_AVAILABLE"
    assert record["production_fit_notes"] == "NOT_PROVEN"


def test_malformed_source_returns_safe_diagnostic_without_absolute_path(tmp_path: Path) -> None:
    root = _runtime_with_candidates(tmp_path)
    malformed = root / "bad" / "market_candidates.json"
    malformed.parent.mkdir(parents=True, exist_ok=True)
    malformed.write_text("{not valid json", encoding="utf-8")

    payload = niche_opportunity_registry.build_niche_opportunity_registry_view(root)

    assert payload["status"] == "PARTIAL"
    assert payload["diagnostics"][0]["code"] == "EVIDENCE_MALFORMED"
    assert str(root) not in payload["diagnostics"][0]["message"]


def test_filters_and_stable_detail_route_use_existing_read_keys(tmp_path: Path) -> None:
    root = _runtime_with_candidates(tmp_path)

    status, payload = ui_server.dispatch_v2_request(
        "GET",
        "/api/v2/niche-opportunities/market_candidate:rough_historical_explainers?opportunity_level=NICHE_LEVEL&source_type=MARKET_CANDIDATE",
        context=ui_server.build_app_context(root=root),
    )

    assert status == 200
    assert len(payload["records"]) == 1
    assert payload["records"][0]["opportunity_id"] == "market_candidate:rough_historical_explainers"


def test_unknown_detail_route_does_not_crash(tmp_path: Path) -> None:
    root = _runtime_with_candidates(tmp_path)

    status, payload = ui_server.dispatch_v2_request(
        "GET",
        "/api/v2/niche-opportunities/unknown",
        context=ui_server.build_app_context(root=root),
    )

    assert status == 200
    assert payload["status"] == "UNAVAILABLE"
    assert payload["records"] == []
    assert payload["diagnostic"]["code"] == "NICHE_OPPORTUNITY_NOT_FOUND"


def test_niche_opportunity_endpoint_is_read_only_and_does_not_write_files(tmp_path: Path) -> None:
    root = _runtime_with_candidates(tmp_path)
    before = _file_hashes(root)
    before_mtimes = _file_mtimes(root)

    for _ in range(2):
        status, payload = ui_server.dispatch_v2_request(
            "GET",
            "/api/v2/niche-opportunities",
            context=ui_server.build_app_context(root=root),
        )
        assert status == 200
        assert payload["write_actions"] == []
        assert "create" not in payload
        assert "approve" not in payload
        assert "scan" not in payload

    assert _file_hashes(root) == before
    assert _file_mtimes(root) == before_mtimes


def test_mist_specific_policy_context_is_channel_or_workflow_policy() -> None:
    payload = niche_opportunity_registry.build_niche_opportunity_registry_view(Path("empty-runtime"))

    assert payload["policy_context"]
    assert {item["metadata_class"] for item in payload["policy_context"]} == {
        "CHANNEL_POLICY",
        "WORKFLOW_POLICY",
    }


def test_niche_opportunities_ui_contract_is_read_only() -> None:
    assert "niche-opportunities" in ui_server.HTML_PAGE
    assert "Niche Opportunity Evidence" in ui_server.HTML_PAGE
    assert "Market candidates are shown as niche-level records" in ui_server.HTML_PAGE
    assert "Opportunity Write Actions" in ui_server.HTML_PAGE


def test_post_to_niche_opportunities_is_not_supported(tmp_path: Path) -> None:
    root = _runtime_with_candidates(tmp_path)

    with pytest.raises(ui_server.V2Error) as excinfo:
        ui_server.dispatch_v2_request(
            "POST",
            "/api/v2/niche-opportunities",
            payload={},
            context=ui_server.build_app_context(root=root),
        )

    assert excinfo.value.code == "INVALID_REQUEST"

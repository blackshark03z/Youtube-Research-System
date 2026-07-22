from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from research_system.content_development.legacy import niche_opportunity_registry, ui_server


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _file_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _file_mtimes(root: Path) -> dict[str, int]:
    return {
        path.relative_to(root).as_posix(): path.stat().st_mtime_ns
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _market_candidate(index: int, **overrides: object) -> dict[str, object]:
    candidate: dict[str, object] = {
        "market_candidate_id": f"market_candidate:niche_{index}",
        "market_id": f"market:niche_{index}",
        "channel_id": "mist_of_ages",
        "research_run_id": "run:comparison",
        "label": f"Niche {index}",
        "target_language": "en",
        "target_country": "US",
        "seed_queries": [f"history niche {index}"],
        "public_demand_evidence": [{"kind": "youtube_search", "query": f"history niche {index}"}],
        "observed_metrics": {"video_count": 10 + index, "channel_count": index, "unit": "videos"},
        "derived_metrics": {"median_views_per_day": 100 * index, "unit": "views_per_day"},
        "opportunity_score": 70 + index,
        "status": "SHORTLIST",
        "created_at": f"2026-07-22T0{index}:00:00Z",
    }
    candidate.update(overrides)
    return candidate


def _runtime_with_markets(tmp_path: Path, candidates: list[dict[str, object]], topics: list[dict[str, object]] | None = None) -> Path:
    root = tmp_path / "runtime"
    run_dir = root / "operator_outputs" / "market_run"
    _write_json(run_dir / "research_run_manifest.json", {"channel_id": "mist_of_ages", "run_status": "COMPLETED"})
    _write_json(run_dir / "market_candidates.json", candidates)
    _write_json(run_dir / "topic_candidates.json", topics or [])
    return root


def _comparison(root: Path, keys: list[str] | None = None) -> dict:
    return niche_opportunity_registry.build_opportunity_evidence_comparison_view(root, candidate_keys=keys)


def _dimension(payload: dict, key: str) -> dict:
    return next(item for item in payload["dimensions"] if item["dimension_key"] == key)


def test_two_niche_level_candidates_can_be_compared(tmp_path: Path) -> None:
    root = _runtime_with_markets(tmp_path, [_market_candidate(1), _market_candidate(2)])

    payload = _comparison(root, ["market_candidate:niche_1", "market_candidate:niche_2"])

    assert payload["read_only"] is True
    assert payload["write_actions"] == []
    assert payload["comparison_id"] == "NOT_PERSISTED"
    assert payload["status"] == "AVAILABLE"
    assert [item["persisted_identity"] for item in payload["selected_candidates"]] == [
        "market_candidate:niche_1",
        "market_candidate:niche_2",
    ]
    assert _dimension(payload, "competitor_count")["comparability_status"] == "COMPARABLE"


def test_three_and_four_candidates_preserve_requested_order(tmp_path: Path) -> None:
    root = _runtime_with_markets(tmp_path, [_market_candidate(1), _market_candidate(2), _market_candidate(3), _market_candidate(4)])

    payload = _comparison(root, ["market_candidate:niche_3", "market_candidate:niche_1", "market_candidate:niche_4"])
    assert [item["persisted_identity"] for item in payload["selected_candidates"]] == [
        "market_candidate:niche_3",
        "market_candidate:niche_1",
        "market_candidate:niche_4",
    ]

    payload = _comparison(root, ["market_candidate:niche_4", "market_candidate:niche_3", "market_candidate:niche_2", "market_candidate:niche_1"])
    assert [item["persisted_identity"] for item in payload["selected_candidates"]] == [
        "market_candidate:niche_4",
        "market_candidate:niche_3",
        "market_candidate:niche_2",
        "market_candidate:niche_1",
    ]


def test_topic_level_candidate_is_rejected_as_ineligible(tmp_path: Path) -> None:
    root = _runtime_with_markets(
        tmp_path,
        [_market_candidate(1), _market_candidate(2)],
        topics=[{"topic_candidate_id": "topic_candidate:one", "topic_label": "Topic one"}],
    )

    payload = _comparison(root, ["market_candidate:niche_1", "topic_candidate:one"])

    assert payload["status"] == "UNAVAILABLE"
    assert payload["diagnostic"]["code"] == "NOT_ELIGIBLE_FOR_NICHE_COMPARISON"
    assert payload["ineligible_key"] == "topic_candidate:one"
    assert payload["ineligible_records"][0]["opportunity_level"] == "TOPIC_LEVEL"


def test_unknown_level_candidate_is_not_promoted() -> None:
    registry_payload = {
        "read_only": True,
        "write_actions": [],
        "records": [
            {"safe_read_key": "unknown:one", "opportunity_level": "UNKNOWN", "label": "Unknown", "source_ref": "unknown.json"},
            {"safe_read_key": "market_candidate:one", "opportunity_level": "NICHE_LEVEL", "opportunity_id": "market_candidate:one"},
        ],
    }

    payload = niche_opportunity_registry._comparison_payload(registry_payload, candidate_keys=["unknown:one", "market_candidate:one"])

    assert payload["status"] == "UNAVAILABLE"
    assert payload["diagnostic"]["code"] == "NOT_ELIGIBLE_FOR_NICHE_COMPARISON"


def test_unknown_safe_read_key_returns_safe_diagnostic(tmp_path: Path) -> None:
    root = _runtime_with_markets(tmp_path, [_market_candidate(1), _market_candidate(2)])

    payload = _comparison(root, ["market_candidate:niche_1", "missing"])

    assert payload["status"] == "UNAVAILABLE"
    assert payload["diagnostic"]["code"] == "NICHE_COMPARISON_CANDIDATE_NOT_FOUND"
    assert payload["unknown_key"] == "missing"


def test_fewer_than_two_candidates_returns_insufficient(tmp_path: Path) -> None:
    root = _runtime_with_markets(tmp_path, [_market_candidate(1), _market_candidate(2)])

    payload = _comparison(root, ["market_candidate:niche_1"])

    assert payload["status"] == "UNAVAILABLE"
    assert payload["diagnostic"]["code"] == "INSUFFICIENT_CANDIDATES_FOR_COMPARISON"


def test_more_than_max_candidates_is_rejected(tmp_path: Path) -> None:
    root = _runtime_with_markets(tmp_path, [_market_candidate(i) for i in range(1, 6)])

    payload = _comparison(root, [f"market_candidate:niche_{i}" for i in range(1, 6)])

    assert payload["status"] == "UNAVAILABLE"
    assert payload["diagnostic"]["code"] == "TOO_MANY_CANDIDATES_FOR_COMPARISON"
    assert payload["max_candidates"] == 4


def test_different_units_are_marked_without_normalization(tmp_path: Path) -> None:
    root = _runtime_with_markets(
        tmp_path,
        [_market_candidate(1, observed_metrics={"video_count": 11, "unit": "videos"}), _market_candidate(2, observed_metrics={"subscriber_count": 22, "unit": "subscribers"})],
    )

    payload = _comparison(root, ["market_candidate:niche_1", "market_candidate:niche_2"])

    assert _dimension(payload, "competition_evidence")["comparability_status"] == "DIFFERENT_UNITS"


def test_missing_and_partial_dimensions_are_explicit(tmp_path: Path) -> None:
    root = _runtime_with_markets(
        tmp_path,
        [
            _market_candidate(1, public_demand_evidence=[]),
            _market_candidate(2),
        ],
    )

    payload = _comparison(root, ["market_candidate:niche_1", "market_candidate:niche_2"])
    demand = _dimension(payload, "demand_evidence")

    assert demand["comparability_status"] == "PARTIALLY_COMPARABLE"
    assert [item["evidence_state"] for item in demand["values"]] == ["MISSING", "AVAILABLE"]
    assert _dimension(payload, "production_fit")["comparability_status"] == "NOT_PROVEN"


def test_policy_context_is_policy_only_and_not_generic_scoring(tmp_path: Path) -> None:
    root = _runtime_with_markets(tmp_path, [_market_candidate(1), _market_candidate(2)])

    payload = _comparison(root, ["market_candidate:niche_1", "market_candidate:niche_2"])
    policy = _dimension(payload, "policy_context")

    assert policy["dimension_class"] == "CHANNEL_OR_WORKFLOW_POLICY_CONTEXT"
    assert policy["comparability_status"] == "POLICY_CONTEXT_ONLY"


def test_no_aggregate_score_ranking_or_winner_exists(tmp_path: Path) -> None:
    root = _runtime_with_markets(tmp_path, [_market_candidate(1), _market_candidate(2)])

    payload = _comparison(root, ["market_candidate:niche_1", "market_candidate:niche_2"])

    assert payload["aggregate_score"] is None
    assert payload["ranking"] is None
    assert payload["winner"] is None
    assert "best" not in payload
    assert "recommendation" not in payload


def test_persisted_source_scores_remain_raw_and_uncombined(tmp_path: Path) -> None:
    root = _runtime_with_markets(tmp_path, [_market_candidate(1, opportunity_score=81), _market_candidate(2, opportunity_score=64)])

    payload = _comparison(root, ["market_candidate:niche_1", "market_candidate:niche_2"])
    scores = _dimension(payload, "raw_persisted_scores")

    assert scores["comparability_status"] == "NOT_PROVEN"
    assert scores["values"][0]["value"][0]["value"] == 81
    assert scores["values"][1]["value"][0]["value"] == 64
    assert scores["values"][0]["value"][0]["methodology"] == "NOT_PROVEN"


def test_missing_ids_remain_missing_and_no_comparison_id_is_fabricated(tmp_path: Path) -> None:
    root = _runtime_with_markets(tmp_path, [_market_candidate(1), _market_candidate(2, market_candidate_id="")])

    registry = niche_opportunity_registry.build_niche_opportunity_registry_view(root)
    missing = next(record for record in registry["records"] if record["identity_status"] == "MISSING")
    payload = _comparison(root, ["market_candidate:niche_1"])

    assert missing["identity_status"] == "MISSING"
    assert missing["safe_read_key"] is None
    assert payload["comparison_id"] == "NOT_PERSISTED"


def test_malformed_evidence_returns_safe_diagnostics(tmp_path: Path) -> None:
    root = _runtime_with_markets(tmp_path, [_market_candidate(1), _market_candidate(2)])
    malformed = root / "bad" / "market_candidates.json"
    malformed.parent.mkdir(parents=True)
    malformed.write_text("{bad json", encoding="utf-8")

    payload = _comparison(root, ["market_candidate:niche_1", "market_candidate:niche_2"])

    assert any(item["code"] == "EVIDENCE_MALFORMED" for item in payload["diagnostics"])
    assert str(root) not in payload["diagnostics"][0]["message"]


def test_comparison_endpoint_is_read_only_and_does_not_persist_artifact(tmp_path: Path) -> None:
    root = _runtime_with_markets(tmp_path, [_market_candidate(1), _market_candidate(2)])
    before_hashes = _file_hashes(root)
    before_mtimes = _file_mtimes(root)

    for _ in range(2):
        status, payload = ui_server.dispatch_v2_request(
            "GET",
            "/api/v2/niche-opportunities/comparison?candidate=market_candidate:niche_1&candidate=market_candidate:niche_2",
            context=ui_server.build_app_context(root=root),
        )
        assert status == 200
        assert payload["write_actions"] == []
        assert payload["comparison_id"] == "NOT_PERSISTED"

    assert _file_hashes(root) == before_hashes
    assert _file_mtimes(root) == before_mtimes
    assert not list(root.rglob("*comparison*"))


def test_post_to_comparison_route_is_not_supported(tmp_path: Path) -> None:
    root = _runtime_with_markets(tmp_path, [_market_candidate(1), _market_candidate(2)])

    with pytest.raises(ui_server.V2Error) as excinfo:
        ui_server.dispatch_v2_request(
            "POST",
            "/api/v2/niche-opportunities/comparison",
            payload={},
            context=ui_server.build_app_context(root=root),
        )

    assert excinfo.value.code == "INVALID_REQUEST"


def test_comparison_ui_contract_is_read_only() -> None:
    assert "Opportunity Evidence Comparison" in ui_server.HTML_PAGE
    assert "Compare Evidence" in ui_server.HTML_PAGE
    assert "no aggregate score, ranking, or winner" in ui_server.HTML_PAGE
    assert "Best niche" not in ui_server.HTML_PAGE
    assert "Auto-score" not in ui_server.HTML_PAGE

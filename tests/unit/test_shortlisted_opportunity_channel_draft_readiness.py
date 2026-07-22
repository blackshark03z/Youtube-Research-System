from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path

import pytest

from research_system.content_development.legacy import channel_draft_readiness, opportunity_review_ledger, ui_server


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


def _market(index: int, **overrides: object) -> dict[str, object]:
    candidate: dict[str, object] = {
        "market_candidate_id": f"market_candidate:niche_{index}",
        "market_id": f"market:niche_{index}",
        "channel_id": "mist_of_ages",
        "research_run_id": "run:channel-draft",
        "label": f"Niche {index}",
        "target_language": "en",
        "target_country": "US",
        "seed_queries": [f"history niche {index}"],
        "public_demand_evidence": [{"kind": "youtube_search", "query": f"history niche {index}"}],
        "observed_metrics": {"video_count": 10 + index, "channel_count": index},
        "derived_metrics": {"median_views_per_day": 100 * index},
        "opportunity_score": 70 + index,
        "status": "SHORTLIST",
        "created_at": f"2026-07-22T0{index}:00:00Z",
    }
    candidate.update(overrides)
    return candidate


def _runtime(tmp_path: Path, markets: list[dict[str, object]] | None = None, topics: list[dict[str, object]] | None = None) -> Path:
    root = tmp_path / "runtime"
    run_dir = root / "operator_outputs" / "market_run"
    _write_json(run_dir / "research_run_manifest.json", {"channel_id": "mist_of_ages", "run_status": "COMPLETED"})
    _write_json(run_dir / "market_candidates.json", markets if markets is not None else [_market(1), _market(2)])
    _write_json(run_dir / "topic_candidates.json", topics or [])
    return root


def _record(root: Path, key: str, new_state: str, expected: str = "PENDING_REVIEW", *, now: str = "2026-07-22T10:00:00Z") -> dict:
    return opportunity_review_ledger.record_review_event(
        root,
        key,
        {
            "new_state": new_state,
            "reason": "Ready for draft preview",
            "reviewer": "Operator",
            "expected_previous_state": expected,
        },
        now_iso=now,
    )


def _draft(root: Path, key: str = "market_candidate:niche_1") -> dict:
    return channel_draft_readiness.build_channel_draft_readiness_view(root, key)


def _ledger_text(root: Path) -> str:
    return opportunity_review_ledger.ledger_path(root).read_text(encoding="utf-8")


def test_shortlisted_niche_level_opportunity_has_deterministic_ready_preview(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    review = _record(root, "market_candidate:niche_1", "SHORTLISTED")

    payload = _draft(root)
    second = _draft(root)

    assert payload["read_only"] is True
    assert payload["write_actions"] == []
    assert payload["draft_identity"] == "NOT_PERSISTED"
    assert payload["eligible"] is True
    assert payload["draft_status"] == "READY_FOR_OWNER_REVIEW"
    assert payload["readiness"]["overall_state"] == "READY_FOR_OWNER_REVIEW"
    assert payload["review_lineage"]["latest_event_id"] == review["latest_event"]["event_id"]
    assert payload["review_lineage"]["reviewer"] == "Operator"
    assert payload["review_lineage"]["reason"] == "Ready for draft preview"
    assert payload["review_lineage"]["source_evidence_changed_since_review"] is False
    assert payload["source_opportunity"]["source_fingerprint"] == review["current_source_fingerprint"]
    assert payload["proposed_channel_profile"]["channel_id"] == "NOT_AVAILABLE"
    assert payload["profile_contract"]["path"].endswith("channel_profile_registry.py")
    assert len(payload["draft_fingerprint"]) == 64
    assert payload["draft_fingerprint"] == second["draft_fingerprint"]
    assert all(item["provenance_type"] in channel_draft_readiness.PROVENANCE_TYPES for item in payload["field_provenance"])
    assert {item["field_name"] for item in payload["field_provenance"]} >= {"display_name", "audience_market", "workflow_binding.workflow_profile_id"}
    assert "channel_id" in payload["readiness"]["owner_decision_fields"]
    assert "approval_to_create_channel_profile" in payload["readiness"]["owner_decision_fields"]
    assert "APPROVED" not in payload["readiness_states"]
    assert "READY_TO_CREATE" not in payload["readiness_states"]


@pytest.mark.parametrize("state", ["PENDING_REVIEW", "ON_HOLD", "REJECTED"])
def test_non_shortlisted_review_states_are_ineligible(tmp_path: Path, state: str) -> None:
    root = _runtime(tmp_path)
    if state != "PENDING_REVIEW":
        _record(root, "market_candidate:niche_1", "SHORTLISTED", now="2026-07-22T10:00:00Z")
        _record(root, "market_candidate:niche_1", state, expected="SHORTLISTED", now="2026-07-22T10:01:00Z")

    payload = _draft(root)

    assert payload["eligible"] is False
    assert payload["draft_status"] == "INELIGIBLE"
    assert payload["diagnostic"]["code"] == "NOT_SHORTLISTED"


def test_topic_unknown_missing_identity_and_malformed_sources_are_safe(tmp_path: Path) -> None:
    root = _runtime(
        tmp_path,
        markets=[_market(1), _market(2, market_candidate_id="")],
        topics=[{"topic_candidate_id": "topic_candidate:one", "topic_label": "Topic one"}],
    )

    topic = _draft(root, "topic_candidate:one")
    unknown = _draft(root, "missing")
    missing = _draft(root, "")

    assert topic["diagnostic"]["code"] == "NOT_NICHE_LEVEL"
    assert unknown["diagnostic"]["code"] == "OPPORTUNITY_NOT_FOUND"
    assert missing["diagnostic"]["code"] == "OPPORTUNITY_NOT_FOUND"
    assert missing["source_opportunity"]["opportunity_id"] is None
    assert missing["draft_identity"] == "NOT_PERSISTED"

    malformed_root = tmp_path / "malformed"
    bad_path = malformed_root / "bad" / "market_candidates.json"
    bad_path.parent.mkdir(parents=True)
    bad_path.write_text("{bad json", encoding="utf-8")

    malformed = channel_draft_readiness.build_channel_draft_readiness_view(malformed_root, "market_candidate:missing")
    assert malformed["diagnostic"]["code"] == "SOURCE_INVALID"
    assert str(malformed_root) not in malformed["diagnostic"]["message"]


def test_malformed_ledger_returns_ledger_invalid_without_repair(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    path = opportunity_review_ledger.ledger_path(root)
    path.parent.mkdir(parents=True)
    path.write_text("{bad json", encoding="utf-8")
    before = path.read_text(encoding="utf-8")

    payload = _draft(root)

    assert payload["diagnostic"]["code"] == "LEDGER_INVALID"
    assert payload["readiness"]["overall_state"] == "INELIGIBLE"
    assert path.read_text(encoding="utf-8") == before


def test_missing_demand_evidence_is_incomplete_not_owner_ready(tmp_path: Path) -> None:
    root = _runtime(tmp_path, markets=[_market(1, public_demand_evidence=[])])
    _record(root, "market_candidate:niche_1", "SHORTLISTED")

    payload = _draft(root)

    assert payload["draft_status"] == "INCOMPLETE"
    assert payload["readiness"]["overall_state"] == "INCOMPLETE"
    assert "demand_evidence_summary" in payload["readiness"]["missing_required_fields"]
    assert payload["readiness"]["blockers"][0]["code"] == "MISSING_REQUIRED_FIELD"


def test_changed_source_evidence_warns_without_rewriting_review_history(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    _record(root, "market_candidate:niche_1", "SHORTLISTED")
    before_ledger = _ledger_text(root)

    market_path = root / "operator_outputs" / "market_run" / "market_candidates.json"
    markets = json.loads(market_path.read_text(encoding="utf-8"))
    markets[0]["public_demand_evidence"].append({"kind": "manual_fixture", "query": "changed"})
    _write_json(market_path, markets)

    payload = _draft(root)

    assert payload["review_lineage"]["source_evidence_changed_since_review"] is True
    assert any(item["code"] == "SOURCE_EVIDENCE_CHANGED_SINCE_REVIEW" for item in payload["readiness"]["warnings"])
    assert payload["review_lineage"]["projected_state"] == "SHORTLISTED"
    assert _ledger_text(root) == before_ledger


def test_repeated_get_route_does_not_persist_draft_or_modify_runtime_files(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    _record(root, "market_candidate:niche_1", "SHORTLISTED")
    before_hashes = _file_hashes(root)
    before_mtimes = _file_mtimes(root)

    for _ in range(2):
        status, payload = ui_server.dispatch_v2_request(
            "GET",
            "/api/v2/niche-opportunities/market_candidate%3Aniche_1/channel-draft",
            context=ui_server.build_app_context(root=root),
        )
        assert status == 200
        assert payload["write_actions"] == []
        assert payload["draft_identity"] == "NOT_PERSISTED"
        assert payload["proposed_channel_profile"]["channel_id"] == "NOT_AVAILABLE"

    assert _file_hashes(root) == before_hashes
    assert _file_mtimes(root) == before_mtimes
    assert not list(root.rglob("*channel_draft*"))
    assert not list(root.rglob("*draft*.json"))


def test_channel_draft_route_is_get_only(tmp_path: Path) -> None:
    root = _runtime(tmp_path)

    with pytest.raises(ui_server.V2Error) as excinfo:
        ui_server.dispatch_v2_request(
            "POST",
            "/api/v2/niche-opportunities/market_candidate%3Aniche_1/channel-draft",
            payload={},
            context=ui_server.build_app_context(root=root),
        )

    assert excinfo.value.code == "INVALID_REQUEST"


def test_ui_preview_wording_and_escaping_contract() -> None:
    assert "View Channel Draft" in ui_server.HTML_PAGE
    assert "PREVIEW ONLY — NOT A CREATED CHANNEL" in ui_server.HTML_PAGE
    assert "Selected for further evaluation, not approved for channel creation." in ui_server.HTML_PAGE
    assert "Draft is ready for owner review, not for automatic creation." in ui_server.HTML_PAGE
    assert "Save Draft" not in ui_server.HTML_PAGE
    assert "Create Channel" not in ui_server.HTML_PAGE
    assert "Bind Workflow" not in ui_server.HTML_PAGE
    assert "Auto-fill Missing Fields" not in ui_server.HTML_PAGE
    assert "&lt;draft&gt;" in html.escape("<draft>")

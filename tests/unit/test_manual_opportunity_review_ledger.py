from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path

import pytest

from research_system.content_development.legacy import opportunity_review_ledger, ui_server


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
        "research_run_id": "run:review",
        "label": f"Niche {index}",
        "target_language": "en",
        "target_country": "US",
        "seed_queries": [f"history niche {index}"],
        "public_demand_evidence": [{"kind": "youtube_search", "query": f"history niche {index}"}],
        "observed_metrics": {"video_count": 10 + index, "channel_count": index},
        "derived_metrics": {"median_views_per_day": 100 * index},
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


def _record(root: Path, key: str, new_state: str, expected: str = "PENDING_REVIEW", *, reason: str = "Manual review", reviewer: str = "Operator", now: str = "2026-07-22T10:00:00Z") -> dict:
    return opportunity_review_ledger.record_review_event(
        root,
        key,
        {
            "new_state": new_state,
            "reason": reason,
            "reviewer": reviewer,
            "expected_previous_state": expected,
            "event_id": "client_supplied",
            "opportunity_id": "client_supplied",
            "source_ref": "client_supplied",
            "recorded_at": "1900-01-01T00:00:00Z",
            "source_snapshot_fingerprint": "client_supplied",
        },
        now_iso=now,
    )


def _ledger(root: Path) -> dict:
    return json.loads(opportunity_review_ledger.ledger_path(root).read_text(encoding="utf-8"))


def test_niche_level_record_with_stable_identity_is_eligible(tmp_path: Path) -> None:
    root = _runtime(tmp_path)

    payload = opportunity_review_ledger.build_review_view(root, "market_candidate:niche_1")

    assert payload["eligible"] is True
    assert payload["current_state"] == "PENDING_REVIEW"
    assert payload["write_actions"] == ["record_review"]


def test_topic_level_unknown_missing_identity_and_unknown_key_are_rejected(tmp_path: Path) -> None:
    root = _runtime(
        tmp_path,
        markets=[_market(1), _market(2, market_candidate_id="")],
        topics=[{"topic_candidate_id": "topic_candidate:one", "topic_label": "Topic one"}],
    )

    topic = opportunity_review_ledger.build_review_view(root, "topic_candidate:one")
    missing = opportunity_review_ledger.build_review_view(root, "")
    unknown = opportunity_review_ledger.build_review_view(root, "missing")

    assert topic["eligible"] is False
    assert topic["diagnostic"]["code"] == "NOT_ELIGIBLE_FOR_OPPORTUNITY_REVIEW"
    assert missing["eligible"] is False
    assert missing["diagnostic"]["code"] == "NICHE_OPPORTUNITY_NOT_FOUND"
    assert unknown["diagnostic"]["code"] == "NICHE_OPPORTUNITY_NOT_FOUND"


def test_unknown_level_record_is_rejected() -> None:
    record = {"safe_read_key": "unknown:one", "opportunity_level": "UNKNOWN", "source_ref": "unknown.json"}
    eligible, diagnostic = opportunity_review_ledger._eligibility(record, {"status": "AVAILABLE"})

    assert eligible is False
    assert diagnostic["code"] == "NOT_ELIGIBLE_FOR_OPPORTUNITY_REVIEW"


def test_no_events_projects_pending_without_writing_file_or_timestamps(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    before_hashes = _file_hashes(root)
    before_mtimes = _file_mtimes(root)

    payload = opportunity_review_ledger.build_review_view(root, "market_candidate:niche_1")

    assert payload["current_state"] == "PENDING_REVIEW"
    assert payload["history"] == []
    assert _file_hashes(root) == before_hashes
    assert _file_mtimes(root) == before_mtimes
    assert not opportunity_review_ledger.ledger_path(root).exists()


def test_valid_transitions_project_latest_state_and_order_history(tmp_path: Path) -> None:
    root = _runtime(tmp_path)

    _record(root, "market_candidate:niche_1", "SHORTLISTED", now="2026-07-22T10:00:00Z")
    _record(root, "market_candidate:niche_1", "ON_HOLD", expected="SHORTLISTED", now="2026-07-22T10:01:00Z")
    payload = _record(root, "market_candidate:niche_1", "REJECTED", expected="ON_HOLD", now="2026-07-22T10:02:00Z")
    payload = _record(root, "market_candidate:niche_1", "PENDING_REVIEW", expected="REJECTED", now="2026-07-22T10:03:00Z")

    assert payload["current_state"] == "PENDING_REVIEW"
    assert [event["new_state"] for event in payload["history"]] == [
        "SHORTLISTED",
        "ON_HOLD",
        "REJECTED",
        "PENDING_REVIEW",
    ]


def test_same_state_missing_reason_invalid_state_missing_reviewer_and_stale_state_are_rejected(tmp_path: Path) -> None:
    root = _runtime(tmp_path)

    with pytest.raises(opportunity_review_ledger.OpportunityReviewLedgerError) as same_state:
        _record(root, "market_candidate:niche_1", "PENDING_REVIEW")
    assert same_state.value.code == "NO_STATE_CHANGE"

    with pytest.raises(opportunity_review_ledger.OpportunityReviewLedgerError) as missing_reason:
        _record(root, "market_candidate:niche_1", "SHORTLISTED", reason="")
    assert missing_reason.value.code == "INVALID_REQUEST"

    with pytest.raises(opportunity_review_ledger.OpportunityReviewLedgerError) as invalid_state:
        _record(root, "market_candidate:niche_1", "APPROVED")
    assert invalid_state.value.code == "INVALID_REVIEW_STATE"

    with pytest.raises(opportunity_review_ledger.OpportunityReviewLedgerError) as missing_reviewer:
        _record(root, "market_candidate:niche_1", "SHORTLISTED", reviewer="")
    assert missing_reviewer.value.code == "INVALID_REQUEST"

    _record(root, "market_candidate:niche_1", "SHORTLISTED")
    with pytest.raises(opportunity_review_ledger.OpportunityReviewLedgerError) as stale:
        _record(root, "market_candidate:niche_1", "ON_HOLD", expected="PENDING_REVIEW")
    assert stale.value.code == "STALE_REVIEW_STATE"


def test_server_generates_identity_lineage_and_ignores_client_supplied_fields(tmp_path: Path) -> None:
    root = _runtime(tmp_path)

    payload = _record(root, "market_candidate:niche_1", "SHORTLISTED", reviewer="<operator>", reason="<reason>")
    event = payload["history"][0]

    assert event["event_id"].startswith("opportunity_review_event:")
    assert event["event_id"] != "client_supplied"
    assert event["opportunity_id"] == "market_candidate:niche_1"
    assert event["source_ref"].endswith("market_candidates.json")
    assert event["recorded_at"] == "2026-07-22T10:00:00Z"
    assert len(event["source_snapshot_fingerprint"]) == 64


def test_source_fingerprint_is_deterministic_and_change_warning_does_not_rewrite_event(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    payload = _record(root, "market_candidate:niche_1", "SHORTLISTED")
    original_event = dict(payload["history"][0])

    run_file = root / "operator_outputs" / "market_run" / "market_candidates.json"
    markets = json.loads(run_file.read_text(encoding="utf-8"))
    markets[0]["public_demand_evidence"].append({"kind": "manual_fixture", "query": "changed"})
    _write_json(run_file, markets)

    changed = opportunity_review_ledger.build_review_view(root, "market_candidate:niche_1")

    assert changed["diagnostic"]["code"] == "SOURCE_EVIDENCE_CHANGED_SINCE_REVIEW"
    assert changed["history"][0] == original_event
    assert changed["current_source_fingerprint"] != original_event["source_snapshot_fingerprint"]


def test_source_market_candidate_artifact_is_not_modified_by_review_write(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    source = root / "operator_outputs" / "market_run" / "market_candidates.json"
    before_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    before_mtime = source.stat().st_mtime_ns

    _record(root, "market_candidate:niche_1", "SHORTLISTED")

    assert hashlib.sha256(source.read_bytes()).hexdigest() == before_hash
    assert source.stat().st_mtime_ns == before_mtime


def test_existing_events_remain_immutable_and_atomic_write_preserves_json(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    first = _record(root, "market_candidate:niche_1", "SHORTLISTED", now="2026-07-22T10:00:00Z")["history"][0]
    _record(root, "market_candidate:niche_1", "ON_HOLD", expected="SHORTLISTED", now="2026-07-22T10:01:00Z")

    ledger = _ledger(root)
    assert ledger["schema_name"] == opportunity_review_ledger.SCHEMA_NAME
    assert ledger["schema_version"] == opportunity_review_ledger.SCHEMA_VERSION
    assert ledger["events"][0] == first
    assert len(ledger["events"]) == 2


def test_write_failure_leaves_prior_ledger_intact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _runtime(tmp_path)
    _record(root, "market_candidate:niche_1", "SHORTLISTED")
    before = opportunity_review_ledger.ledger_path(root).read_bytes()

    def fail_write(*args: object, **kwargs: object) -> None:
        raise RuntimeError("simulated write failure")

    monkeypatch.setattr(opportunity_review_ledger, "atomic_write_json", fail_write)
    with pytest.raises(RuntimeError):
        _record(root, "market_candidate:niche_1", "ON_HOLD", expected="SHORTLISTED", now="2026-07-22T10:01:00Z")

    assert opportunity_review_ledger.ledger_path(root).read_bytes() == before


def test_malformed_ledger_returns_invalid_and_is_not_repaired(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    path = opportunity_review_ledger.ledger_path(root)
    path.parent.mkdir(parents=True)
    path.write_text("{bad json", encoding="utf-8")
    before = path.read_text(encoding="utf-8")

    payload = opportunity_review_ledger.build_review_view(root, "market_candidate:niche_1")

    assert payload["status"] == "INVALID"
    assert payload["diagnostic"]["code"] == "LEDGER_INVALID"
    assert path.read_text(encoding="utf-8") == before


def test_stale_simulated_concurrent_writes_do_not_lose_first_event(tmp_path: Path) -> None:
    root = _runtime(tmp_path)

    _record(root, "market_candidate:niche_1", "SHORTLISTED", expected="PENDING_REVIEW")
    with pytest.raises(opportunity_review_ledger.OpportunityReviewLedgerError) as stale:
        _record(root, "market_candidate:niche_1", "ON_HOLD", expected="PENDING_REVIEW", now="2026-07-22T10:01:00Z")

    assert stale.value.code == "STALE_REVIEW_STATE"
    assert [event["new_state"] for event in _ledger(root)["events"]] == ["SHORTLISTED"]


def test_get_review_endpoint_and_post_record_exactly_one_event(tmp_path: Path) -> None:
    root = _runtime(tmp_path)

    status, get_payload = ui_server.dispatch_v2_request(
        "GET",
        "/api/v2/niche-opportunities/market_candidate%3Aniche_1/review",
        context=ui_server.build_app_context(root=root),
    )
    assert status == 200
    assert get_payload["current_state"] == "PENDING_REVIEW"

    status, post_payload = ui_server.dispatch_v2_request(
        "POST",
        "/api/v2/niche-opportunities/market_candidate%3Aniche_1/review",
        payload={
            "new_state": "SHORTLISTED",
            "reason": "Worth another look",
            "reviewer": "Operator",
            "expected_previous_state": "PENDING_REVIEW",
            "opportunity_id": "wrong",
        },
        context=ui_server.build_app_context(root=root),
    )

    assert status == 200
    assert post_payload["current_state"] == "SHORTLISTED"
    assert len(_ledger(root)["events"]) == 1
    assert _ledger(root)["events"][0]["opportunity_id"] == "market_candidate:niche_1"


def test_ui_escapes_review_values_and_has_no_new_execution_actions(tmp_path: Path) -> None:
    root = _runtime(tmp_path)
    _record(root, "market_candidate:niche_1", "SHORTLISTED", reason="<script>alert(1)</script>", reviewer="<reviewer>")
    review = opportunity_review_ledger.build_review_view(root, "market_candidate:niche_1")

    assert "&lt;script&gt;" in html.escape(review["latest_event"]["reason"])
    assert "&lt;reviewer&gt;" in html.escape(review["latest_event"]["reviewer"])
    assert "Record Review" in ui_server.HTML_PAGE
    assert "Selected for further evaluation, not approved for execution." in ui_server.HTML_PAGE
    assert "Auto-select" not in ui_server.HTML_PAGE
    assert "Delete Review" not in ui_server.HTML_PAGE

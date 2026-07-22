from __future__ import annotations

import hashlib
import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from ...shared.storage.atomic import atomic_write_json
from ...shared.serialization.json_codec import deterministic_dumps

from . import niche_opportunity_registry


SCHEMA_NAME = "research-opportunity-review-ledger"
SCHEMA_VERSION = "1.0.0"
LEDGER_RELATIVE_PATH = Path("operator_reviews") / "opportunity_review_ledger.v1.json"
ALLOWED_STATES = ["PENDING_REVIEW", "SHORTLISTED", "ON_HOLD", "REJECTED"]
REASON_MAX_LENGTH = 1000
REVIEWER_MAX_LENGTH = 120


class OpportunityReviewLedgerError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _error(code: str, message: str, status: int = 400) -> OpportunityReviewLedgerError:
    return OpportunityReviewLedgerError(code, message, status)


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def ledger_path(root: Path | str) -> Path:
    return Path(root).resolve() / LEDGER_RELATIVE_PATH


def _lock_path(path: Path) -> Path:
    return path.with_suffix(path.suffix + ".lock")


@contextmanager
def _ledger_lock(path: Path) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = _lock_path(path)
    fd: int | None = None
    try:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
        except FileExistsError as exc:
            raise _error("LEDGER_LOCKED", "Opportunity review ledger is currently locked.", 409) from exc
        os.write(fd, _now_iso().encode("utf-8"))
        yield
    finally:
        if fd is not None:
            os.close(fd)
            try:
                lock_path.unlink()
            except FileNotFoundError:
                pass


def _safe_diagnostic(code: str, message: str, source_ref: str | None = None) -> dict[str, str]:
    diagnostic = {"code": code, "message": message}
    if source_ref:
        diagnostic["source_ref"] = source_ref
    return diagnostic


def _load_ledger(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"schema_name": SCHEMA_NAME, "schema_version": SCHEMA_VERSION, "events": []}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise _error("LEDGER_INVALID", "Opportunity review ledger JSON is malformed.", 409) from exc
    _validate_ledger(payload)
    return payload


def _validate_ledger(payload: Any) -> None:
    if not isinstance(payload, dict):
        raise _error("LEDGER_INVALID", "Opportunity review ledger must be a JSON object.", 409)
    if payload.get("schema_name") != SCHEMA_NAME or payload.get("schema_version") != SCHEMA_VERSION:
        raise _error("LEDGER_INVALID", "Opportunity review ledger schema is unsupported.", 409)
    events = payload.get("events")
    if not isinstance(events, list):
        raise _error("LEDGER_INVALID", "Opportunity review ledger events must be an array.", 409)
    seen_ids: set[str] = set()
    previous_by_opportunity: dict[str, str] = {}
    for event in events:
        if not isinstance(event, dict):
            raise _error("LEDGER_INVALID", "Opportunity review ledger event is malformed.", 409)
        required = {
            "event_id",
            "opportunity_source_type",
            "opportunity_id",
            "source_ref",
            "previous_state",
            "new_state",
            "reason",
            "reviewer",
            "reviewed_at",
            "recorded_at",
            "source_snapshot_fingerprint",
        }
        if required - set(event):
            raise _error("LEDGER_INVALID", "Opportunity review ledger event is missing required fields.", 409)
        event_id = event["event_id"]
        if not isinstance(event_id, str) or not event_id or event_id in seen_ids:
            raise _error("LEDGER_INVALID", "Opportunity review ledger event identity is invalid.", 409)
        seen_ids.add(event_id)
        opportunity_id = event["opportunity_id"]
        previous_state = event["previous_state"]
        new_state = event["new_state"]
        if new_state not in ALLOWED_STATES or previous_state not in ALLOWED_STATES:
            raise _error("LEDGER_INVALID", "Opportunity review ledger event state is invalid.", 409)
        expected_previous = previous_by_opportunity.get(opportunity_id, "PENDING_REVIEW")
        if previous_state != expected_previous:
            raise _error("LEDGER_INVALID", "Opportunity review ledger event ordering is inconsistent.", 409)
        previous_by_opportunity[opportunity_id] = new_state


def _event_sort_key(event: dict[str, Any]) -> tuple[str, str]:
    return (str(event.get("recorded_at") or ""), str(event.get("event_id") or ""))


def _events_for(ledger: dict[str, Any], opportunity_id: str) -> list[dict[str, Any]]:
    return sorted(
        [event for event in ledger.get("events", []) if event.get("opportunity_id") == opportunity_id],
        key=_event_sort_key,
    )


def _current_state(events: list[dict[str, Any]]) -> str:
    return events[-1]["new_state"] if events else "PENDING_REVIEW"


def _resolve_record(root: Path | str, safe_read_key: str) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    registry = niche_opportunity_registry.build_niche_opportunity_registry_view(root)
    for record in registry.get("records", []):
        if record.get("safe_read_key") == safe_read_key:
            return record, registry
    return None, registry


def _eligibility(record: dict[str, Any] | None, registry: dict[str, Any]) -> tuple[bool, dict[str, str] | None]:
    if record is None:
        return False, _safe_diagnostic("NICHE_OPPORTUNITY_NOT_FOUND", "The requested review candidate was not found.")
    if registry.get("status") == "INVALID":
        return False, _safe_diagnostic("SOURCE_EVIDENCE_INVALID", "Source opportunity evidence is invalid.")
    if record.get("opportunity_level") != "NICHE_LEVEL":
        return False, _safe_diagnostic("NOT_ELIGIBLE_FOR_OPPORTUNITY_REVIEW", "Only NICHE_LEVEL opportunities can receive review events.", record.get("source_ref"))
    if record.get("identity_status") != "PRESENT" or not record.get("opportunity_id"):
        return False, _safe_diagnostic("OPPORTUNITY_IDENTITY_MISSING", "A persisted market_candidate_id is required for review.", record.get("source_ref"))
    if record.get("source_type") != "MARKET_CANDIDATE":
        return False, _safe_diagnostic("NOT_ELIGIBLE_FOR_OPPORTUNITY_REVIEW", "Only MARKET_CANDIDATE records are eligible for review.", record.get("source_ref"))
    return True, None


def _fingerprint_payload(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_type": record.get("source_type"),
        "source_classification": record.get("source_classification"),
        "opportunity_level": record.get("opportunity_level"),
        "opportunity_id": record.get("opportunity_id"),
        "channel_id": record.get("channel_id"),
        "label": record.get("label"),
        "summary": record.get("summary"),
        "status": record.get("status"),
        "audience_or_market": record.get("audience_or_market"),
        "demand_evidence_summary": record.get("demand_evidence_summary"),
        "competition_evidence_summary": record.get("competition_evidence_summary"),
        "trend_freshness_evidence": record.get("trend_freshness_evidence"),
        "competitor_count": record.get("competitor_count"),
        "evidence_artifact_count": record.get("evidence_artifact_count"),
        "production_fit_notes": record.get("production_fit_notes"),
        "linked_topic_candidate_count": record.get("linked_topic_candidate_count"),
        "validation_state": record.get("validation_state"),
        "raw_persisted_scores": record.get("raw_persisted_scores"),
    }


def source_fingerprint(record: dict[str, Any]) -> str:
    return hashlib.sha256(deterministic_dumps(_fingerprint_payload(record)).encode("utf-8")).hexdigest().upper()


def _event_id(opportunity_id: str, previous_state: str, new_state: str, reviewer: str, reason: str, recorded_at: str) -> str:
    material = deterministic_dumps(
        {
            "opportunity_id": opportunity_id,
            "previous_state": previous_state,
            "new_state": new_state,
            "reviewer": reviewer,
            "reason": reason,
            "recorded_at": recorded_at,
        }
    )
    return "opportunity_review_event:" + hashlib.sha256(material.encode("utf-8")).hexdigest()[:24]


def _validate_text(value: Any, *, field_name: str, max_length: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _error("INVALID_REQUEST", f"{field_name} is required.", 400)
    cleaned = value.strip()
    if len(cleaned) > max_length:
        raise _error("INVALID_REQUEST", f"{field_name} is too long.", 400)
    return cleaned


def build_review_view(root: Path | str, safe_read_key: str) -> dict[str, Any]:
    record, registry = _resolve_record(root, safe_read_key)
    eligible, diagnostic = _eligibility(record, registry)
    path = ledger_path(root)
    try:
        ledger = _load_ledger(path)
    except OpportunityReviewLedgerError as exc:
        return {
            "read_only": True,
            "write_actions": [],
            "ledger_location": LEDGER_RELATIVE_PATH.as_posix(),
            "schema_name": SCHEMA_NAME,
            "schema_version": SCHEMA_VERSION,
            "eligible": False,
            "status": "INVALID",
            "diagnostic": _safe_diagnostic(exc.code, exc.message),
            "allowed_states": ALLOWED_STATES,
            "current_state": "PENDING_REVIEW",
            "latest_event": None,
            "history": [],
        }
    opportunity_id = record.get("opportunity_id") if record else None
    history = _events_for(ledger, opportunity_id) if opportunity_id else []
    current_fingerprint = source_fingerprint(record) if record else None
    latest_event = history[-1] if history else None
    diagnostics = []
    if diagnostic:
        diagnostics.append(diagnostic)
    if latest_event and current_fingerprint and latest_event.get("source_snapshot_fingerprint") != current_fingerprint:
        diagnostics.append(_safe_diagnostic("SOURCE_EVIDENCE_CHANGED_SINCE_REVIEW", "Source opportunity evidence has changed since the latest review.", record.get("source_ref")))
    return {
        "read_only": not eligible,
        "write_actions": ["record_review"] if eligible else [],
        "ledger_location": LEDGER_RELATIVE_PATH.as_posix(),
        "schema_name": SCHEMA_NAME,
        "schema_version": SCHEMA_VERSION,
        "eligible": eligible,
        "status": "AVAILABLE" if eligible else "UNAVAILABLE",
        "diagnostic": diagnostics[0] if diagnostics else None,
        "diagnostics": diagnostics,
        "allowed_states": ALLOWED_STATES,
        "opportunity": {
            "safe_read_key": safe_read_key,
            "opportunity_id": opportunity_id,
            "source_type": record.get("source_type") if record else None,
            "source_ref": record.get("source_ref") if record else None,
            "label": record.get("label") if record else None,
            "identity_status": record.get("identity_status") if record else "MISSING",
            "opportunity_level": record.get("opportunity_level") if record else "UNKNOWN",
        },
        "current_state": _current_state(history),
        "latest_event": latest_event,
        "history": history,
        "current_source_fingerprint": current_fingerprint,
        "shortlisted_semantics": "Selected for further evaluation, not approved for execution.",
    }


def record_review_event(
    root: Path | str,
    safe_read_key: str,
    payload: dict[str, Any],
    *,
    now_iso: str | None = None,
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise _error("INVALID_REQUEST", "Request payload must be a JSON object.", 400)
    new_state = payload.get("new_state")
    if new_state not in ALLOWED_STATES:
        raise _error("INVALID_REVIEW_STATE", "new_state is not allowed.", 400)
    reason = _validate_text(payload.get("reason"), field_name="reason", max_length=REASON_MAX_LENGTH)
    reviewer = _validate_text(payload.get("reviewer"), field_name="reviewer", max_length=REVIEWER_MAX_LENGTH)
    expected_previous_state = payload.get("expected_previous_state")
    if expected_previous_state not in ALLOWED_STATES:
        raise _error("INVALID_REQUEST", "expected_previous_state is required and must be an allowed state.", 400)

    record, registry = _resolve_record(root, safe_read_key)
    eligible, diagnostic = _eligibility(record, registry)
    if not eligible:
        code = diagnostic["code"] if diagnostic else "NOT_ELIGIBLE_FOR_OPPORTUNITY_REVIEW"
        message = diagnostic["message"] if diagnostic else "Opportunity is not eligible for review."
        raise _error(code, message, 409)
    assert record is not None
    path = ledger_path(root)
    with _ledger_lock(path):
        ledger = _load_ledger(path)
        opportunity_id = str(record["opportunity_id"])
        history = _events_for(ledger, opportunity_id)
        previous_state = _current_state(history)
        if previous_state != expected_previous_state:
            raise _error("STALE_REVIEW_STATE", "Review state changed before this submission was recorded.", 409)
        if previous_state == new_state:
            raise _error("NO_STATE_CHANGE", "new_state matches the current review state.", 409)
        recorded_at = now_iso or _now_iso()
        fingerprint = source_fingerprint(record)
        event = {
            "event_id": _event_id(opportunity_id, previous_state, new_state, reviewer, reason, recorded_at),
            "opportunity_source_type": record["source_type"],
            "opportunity_id": opportunity_id,
            "source_ref": record["source_ref"],
            "previous_state": previous_state,
            "new_state": new_state,
            "reason": reason,
            "reviewer": reviewer,
            "reviewed_at": recorded_at,
            "recorded_at": recorded_at,
            "source_snapshot_fingerprint": fingerprint,
            "notes": _validate_text(payload["notes"], field_name="notes", max_length=REASON_MAX_LENGTH)
            if isinstance(payload.get("notes"), str) and payload.get("notes", "").strip()
            else "",
        }
        next_ledger = {
            "schema_name": SCHEMA_NAME,
            "schema_version": SCHEMA_VERSION,
            "events": [*ledger.get("events", []), event],
        }
        _validate_ledger(next_ledger)
        atomic_write_json(path, next_ledger, fsync=True)
    return build_review_view(root, safe_read_key)

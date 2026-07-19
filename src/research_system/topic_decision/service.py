from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from ..shared.schemas.registry import SchemaRegistry
from ..shared.storage.atomic import atomic_write_json, read_json
from ..shared.time.utc import UtcClock
from ..shared.validation.policies import validate_instance
from .decision_record import build_decision_record
from .gates import failed_gates, gate_results_from_candidate, validate_gate_results
from .feasibility import candidate_feasibility
from .models import DecisionResult
from .validation import validate_candidate, validate_verdict


def _decision_history(output_dir: Path) -> list[dict[str, Any]]:
    path = output_dir / "decision_history.json"
    if not path.exists():
        return []
    value = read_json(path)
    if not isinstance(value, list):
        raise ValueError("decision_history.json must contain an array")
    return value


def decide_topic(
    candidate: dict[str, Any],
    *,
    output_dir: Path | str,
    operator_verdict: str,
    operator_id: str,
    decision_reason: str,
    machine_recommendation: str | None = None,
    hard_gate_results: dict[str, bool] | None = None,
    competitor_references: list[str] | None = None,
    risk_notes: list[str] | None = None,
    next_action: str | None = None,
    clock: UtcClock | None = None,
    registry: SchemaRegistry | None = None,
) -> DecisionResult:
    registry = registry or SchemaRegistry.from_repository()
    validate_candidate(candidate, registry)
    verdict = validate_verdict(operator_verdict)
    recommendation = validate_verdict(machine_recommendation or candidate["decision_state"]["machine_recommendation"])
    if not operator_id.strip() or not decision_reason.strip():
        raise ValueError("operator_id and decision_reason are required")

    feasibility = candidate_feasibility(candidate)
    extensions = candidate.get("extensions") if isinstance(candidate.get("extensions"), dict) else {}
    requested_format = extensions.get("selected_format_profile") or extensions.get("requested_format")
    has_feasibility_assessment = isinstance(extensions.get("long_form_feasibility"), dict)
    if verdict == "PRODUCE" and has_feasibility_assessment and feasibility["long_form_gate"] == "BLOCKED" and requested_format not in {"SHORT_FORM", "CUSTOM"}:
        raise ValueError("high-depth LONG_FORM promotion blocked; explicitly select SHORT_FORM or CUSTOM: " + ", ".join(
            item["code"] for item in feasibility["blockers"]
        ))

    results = validate_gate_results(hard_gate_results or gate_results_from_candidate(candidate))
    failures = failed_gates(results)
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    history = _decision_history(target)
    now = (clock or UtcClock()).now_iso()
    record = build_decision_record(
        candidate,
        version=len(history) + 1,
        machine_recommendation=recommendation,
        operator_verdict=verdict,
        operator_id=operator_id.strip(),
        decision_reason=decision_reason.strip(),
        hard_gate_results=results,
        failed_hard_gates=failures,
        competitor_references=competitor_references or [],
        risk_notes=risk_notes or [],
        next_action=next_action or ("Create content project" if verdict == "PRODUCE" else "Await operator review"),
        decided_at=now,
        previous_decision_record_id=history[-1]["decision_record_id"] if history else None,
    )
    record.setdefault("extensions", {})["long_form_feasibility"] = feasibility
    validate_instance(registry, "topic_decision_record", record)
    history.append(record)
    decision_path = target / "decision_record.json"
    atomic_write_json(decision_path, record, fsync=True)
    atomic_write_json(target / "decision_history.json", history, fsync=True)

    approved = None
    approved_path = None
    if verdict == "PRODUCE":
        approved = deepcopy(candidate)
        approved["candidate_status"] = "APPROVED_FOR_CONTENT"
        approved["updated_at"] = now
        approved["decision_state"] = {
            "machine_recommendation": recommendation,
            "operator_verdict": verdict,
            "operator_reason": decision_reason.strip(),
            "decided_at": now,
        }
        approved["hard_gate_failures"] = failures
        approved.setdefault("extensions", {})["long_form_feasibility_evaluation"] = feasibility
        validate_instance(registry, "topic_candidate", approved)
        approved_path = target / "approved_topic_candidate.json"
        atomic_write_json(approved_path, approved, fsync=True)
    else:
        stale = target / "approved_topic_candidate.json"
        if stale.exists():
            raise ValueError("a prior approved topic exists; revision requires a new decision output directory")

    return DecisionResult(record, approved, decision_path, approved_path)

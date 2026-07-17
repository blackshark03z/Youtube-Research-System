from __future__ import annotations

from copy import deepcopy
from typing import Any

from ..shared.identity.ids import deterministic_id


def build_decision_record(
    candidate: dict[str, Any],
    *,
    version: int,
    machine_recommendation: str,
    operator_verdict: str,
    operator_id: str,
    decision_reason: str,
    hard_gate_results: dict[str, bool],
    failed_hard_gates: list[str],
    competitor_references: list[str],
    risk_notes: list[str],
    next_action: str,
    decided_at: str,
    previous_decision_record_id: str | None = None,
) -> dict[str, Any]:
    candidate_id = candidate["topic_candidate_id"]
    record_id = deterministic_id("decision", candidate_id, version, operator_verdict, decided_at)
    record: dict[str, Any] = {
        "schema_name": "topic_decision_record",
        "schema_version": "1.0.0",
        "created_at": decided_at,
        "decision_record_id": record_id,
        "topic_candidate_id": candidate_id,
        "machine_recommendation": machine_recommendation,
        "operator_verdict": operator_verdict,
        "decision_reason": decision_reason,
        "decided_at": decided_at,
        "operator_id": operator_id,
        "hard_gate_results": deepcopy(hard_gate_results),
        "failed_hard_gates": list(failed_hard_gates),
        "risk_notes": list(risk_notes),
        "selected_competitor_references": list(competitor_references),
        "next_action": next_action,
        "extensions": {"decision_version": version},
    }
    if previous_decision_record_id:
        record["extensions"]["previous_decision_record_id"] = previous_decision_record_id
    return record

from __future__ import annotations

from typing import Any

from .models import DEMAND_ANCHOR_FIELDS, HARD_GATE_FIELDS


def gate_results_from_candidate(candidate: dict[str, Any]) -> dict[str, bool]:
    assessment = candidate.get("strategic_assessment", {})
    results = {
        name: assessment.get(name, {}).get("rating") == "PASS"
        for name in HARD_GATE_FIELDS
    }
    anchor = candidate.get("demand_anchor_audit", {})
    results["demand_anchor"] = bool(anchor.get("demand_anchor"))
    results["title_keeps_anchor"] = anchor.get("title_keeps_anchor") is True
    results["thumbnail_keeps_anchor"] = anchor.get("thumbnail_keeps_anchor") is True
    return results


def validate_gate_results(results: dict[str, Any]) -> dict[str, bool]:
    if not isinstance(results, dict):
        raise ValueError("hard_gate_results must be an object")
    required = set(HARD_GATE_FIELDS) | {"demand_anchor", "title_keeps_anchor", "thumbnail_keeps_anchor"}
    missing = sorted(required - set(results))
    if missing:
        raise ValueError("missing hard gate results: " + ", ".join(missing))
    invalid = sorted(name for name, value in results.items() if not isinstance(value, bool))
    if invalid:
        raise ValueError("hard gate results must be boolean: " + ", ".join(invalid))
    return dict(results)


def failed_gates(results: dict[str, bool]) -> list[str]:
    return sorted(name for name, passed in results.items() if not passed)


def validate_demand_anchor_audit(candidate: dict[str, Any]) -> None:
    audit = candidate.get("demand_anchor_audit")
    if not isinstance(audit, dict):
        raise ValueError("topic candidate is missing demand_anchor_audit")
    missing = [name for name in DEMAND_ANCHOR_FIELDS if name not in audit]
    if missing:
        raise ValueError("missing demand-anchor fields: " + ", ".join(missing))

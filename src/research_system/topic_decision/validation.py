from __future__ import annotations

from typing import Any

from ..shared.schemas.registry import SchemaRegistry
from ..shared.validation.policies import validate_instance
from .gates import validate_demand_anchor_audit
from .models import VERDICTS


def validate_candidate(candidate: dict[str, Any], registry: SchemaRegistry) -> dict[str, Any]:
    validate_instance(registry, "topic_candidate", candidate)
    validate_demand_anchor_audit(candidate)
    return candidate


def validate_verdict(value: str) -> str:
    normalized = str(value).strip().upper()
    if normalized not in VERDICTS:
        raise ValueError("operator_verdict must be PRODUCE, HOLD, or REJECT")
    return normalized

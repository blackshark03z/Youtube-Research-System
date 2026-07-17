from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal


OperatorVerdict = Literal["PRODUCE", "HOLD", "REJECT"]
VERDICTS = frozenset({"PRODUCE", "HOLD", "REJECT"})

HARD_GATE_FIELDS = (
    "cold_audience_comprehension",
    "concrete_action_or_consequence",
    "human_consequence",
    "one_image_conflict",
    "specific_information_gap",
    "mobile_readability_hypothesis",
    "first_15_second_deliverability",
    "production_complexity",
    "originality_room",
    "researchability",
)

DEMAND_ANCHOR_FIELDS = (
    "demand_anchor",
    "title_keeps_anchor",
    "thumbnail_keeps_anchor",
    "replacement_anchor",
    "why_replacement_is_stronger",
)


@dataclass(frozen=True)
class DecisionResult:
    decision_record: dict
    approved_topic_candidate: dict | None
    decision_record_path: Path
    approved_topic_path: Path | None

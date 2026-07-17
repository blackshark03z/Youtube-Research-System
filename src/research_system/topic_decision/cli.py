from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..shared.storage.atomic import read_json
from .service import decide_topic


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--operator-verdict", choices=("PRODUCE", "HOLD", "REJECT"), required=True)
    parser.add_argument("--operator-id", required=True)
    parser.add_argument("--decision-reason", required=True)
    parser.add_argument("--machine-recommendation", choices=("PRODUCE", "HOLD", "REJECT"))
    parser.add_argument("--hard-gate-results", type=Path)
    parser.add_argument("--competitor-reference", action="append", default=[])
    parser.add_argument("--risk-note", action="append", default=[])
    parser.add_argument("--next-action")


def execute(args: argparse.Namespace) -> int:
    result = decide_topic(
        read_json(args.candidate),
        output_dir=args.output_dir,
        operator_verdict=args.operator_verdict,
        operator_id=args.operator_id,
        decision_reason=args.decision_reason,
        machine_recommendation=args.machine_recommendation,
        hard_gate_results=read_json(args.hard_gate_results) if args.hard_gate_results else None,
        competitor_references=args.competitor_reference,
        risk_notes=args.risk_note,
        next_action=args.next_action,
    )
    print(json.dumps({
        "decision_record": str(result.decision_record_path),
        "approved_topic_candidate": str(result.approved_topic_path) if result.approved_topic_path else None,
        "operator_verdict": result.decision_record["operator_verdict"],
    }, indent=2, sort_keys=True))
    return 0

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .format_contract import HIGH_DEPTH_PROFILE, build_format_contract, select_content_format
from .high_depth import validate_high_depth_project
from .service import PackageValidationError, export_operator_package, validate_operator_package


def _add_custom_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--target-duration-min-seconds", type=float)
    parser.add_argument("--target-duration-max-seconds", type=float)
    parser.add_argument("--minimum-duration-seconds", type=float)
    parser.add_argument("--target-words-min", type=int)
    parser.add_argument("--target-words-max", type=int)
    parser.add_argument("--minimum-words", type=int)
    parser.add_argument("--minimum-chapters", type=int)
    parser.add_argument("--speaking-rate-wpm", type=float)


def _custom(args: argparse.Namespace) -> dict | None:
    threshold_values = (
        args.target_duration_min_seconds,
        args.target_duration_max_seconds,
        args.minimum_duration_seconds,
        args.target_words_min,
        args.target_words_max,
        args.minimum_words,
        args.minimum_chapters,
    )
    if args.profile != "CUSTOM":
        if any(value is not None for value in threshold_values):
            raise ValueError("custom thresholds require --profile CUSTOM")
        return None
    if not any(value is not None for value in (*threshold_values, args.speaking_rate_wpm)):
        return None
    return {
        "target_duration_seconds": {
            "minimum": args.target_duration_min_seconds,
            "maximum": args.target_duration_max_seconds,
        },
        "minimum_duration_seconds": args.minimum_duration_seconds,
        "target_narration_words": {"minimum": args.target_words_min, "maximum": args.target_words_max},
        "minimum_narration_words": args.minimum_words,
        "minimum_chapters": args.minimum_chapters,
        "estimated_speaking_rate_wpm": args.speaking_rate_wpm,
    }


def add_format_select_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project-dir", type=Path, required=True)
    parser.add_argument("--profile", choices=("LONG_FORM", HIGH_DEPTH_PROFILE, "SHORT_FORM", "CUSTOM"))
    _add_custom_arguments(parser)


def execute_format_select(args: argparse.Namespace) -> int:
    contract = select_content_format(
        args.project_dir,
        profile=args.profile,
        speaking_rate_wpm=args.speaking_rate_wpm,
        custom=_custom(args),
    )
    print(json.dumps(contract, indent=2, sort_keys=True))
    return 0


def add_validate_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project-dir", type=Path, required=True)
    parser.add_argument("--handoff-dir", type=Path)


def execute_validate(args: argparse.Namespace) -> int:
    if args.handoff_dir:
        report = validate_operator_package(args.project_dir, args.handoff_dir)
        verdict = report["validation_verdict"]
    else:
        report = validate_high_depth_project(args.project_dir)
        verdict = report["overall_verdict"]
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if verdict in {"PASS", "WARNING"} else 2


def add_export_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project-dir", type=Path, required=True)
    parser.add_argument("--handoff-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)


def execute_export(args: argparse.Namespace) -> int:
    try:
        result = export_operator_package(args.project_dir, args.handoff_dir, args.output_dir)
    except PackageValidationError as exc:
        print(json.dumps({"status": "BLOCKED", "error": str(exc)}, indent=2))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0

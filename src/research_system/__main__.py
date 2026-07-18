from __future__ import annotations

import argparse
import json
import sys

from .competitor_research.video_probe.cli import add_arguments as add_probe_arguments
from .competitor_research.video_probe.cli import execute as execute_probe
from .competitor_research.dataset.cli import add_arguments as add_dataset_arguments
from .competitor_research.dataset.cli import execute as execute_dataset
from .discovery.topic_scan.cli import add_arguments as add_topic_arguments
from .discovery.topic_scan.cli import execute as execute_topic
from .discovery.market_scan.cli import add_arguments as add_market_arguments
from .discovery.market_scan.cli import execute as execute_market
from .topic_decision.cli import add_arguments as add_decision_arguments
from .topic_decision.cli import execute as execute_decision
from .content_development.cli import (
    add_prepare_arguments,
    add_project_create_arguments,
    add_status_arguments,
    add_validate_arguments,
    execute_prepare,
    execute_project_create,
    execute_status as execute_content_status,
    execute_validate,
)
from .production_handoff.cli import add_arguments as add_handoff_arguments
from .production_handoff.cli import execute as execute_handoff
from .production_package.cli import (
    add_export_arguments as add_package_export_arguments,
    add_format_select_arguments,
    add_validate_arguments as add_package_validate_arguments,
    execute_export as execute_package_export,
    execute_format_select,
    execute_validate as execute_package_validate,
)
from .shared.schemas.registry import SchemaRegistry
from .version import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="research_system")
    parser.add_argument("--version", action="store_true")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("status", help="Show module readiness.")
    discover = commands.add_parser("discover", help="Market discovery commands.")
    discover_commands = discover.add_subparsers(dest="discover_command", required=True)
    topic = discover_commands.add_parser("topic-scan", help="Scan YouTube topic opportunities.")
    add_topic_arguments(topic)
    market = discover_commands.add_parser("market-scan", help="Run full YouTube market discovery.")
    add_market_arguments(market)
    competitor = commands.add_parser("competitor", help="Competitor research commands.")
    competitor_commands = competitor.add_subparsers(dest="competitor_command", required=True)
    probe = competitor_commands.add_parser("video-probe", help="Probe one competitor video and channel baseline.")
    add_probe_arguments(probe)
    dataset = competitor_commands.add_parser("dataset-build", help="Build a canonical competitor dataset.")
    add_dataset_arguments(dataset)
    topic_root = commands.add_parser("topic", help="Topic decision commands.")
    topic_commands = topic_root.add_subparsers(dest="topic_command", required=True)
    decide = topic_commands.add_parser("decide", help="Record an operator-authoritative topic decision.")
    add_decision_arguments(decide)
    content = commands.add_parser("content", help="Content development commands.")
    content_commands = content.add_subparsers(dest="content_command", required=True)
    project_create = content_commands.add_parser("project-create", help="Create a channel-scoped content project.")
    add_project_create_arguments(project_create)
    content_status = content_commands.add_parser("status", help="Show canonical project status.")
    add_status_arguments(content_status)
    prepare = content_commands.add_parser("prepare", help="Export a versioned manual-AI prompt bundle.")
    add_prepare_arguments(prepare)
    validate = content_commands.add_parser("validate", help="Validate required project inputs.")
    add_validate_arguments(validate)
    handoff = commands.add_parser("handoff", help="Production handoff commands.")
    handoff_commands = handoff.add_subparsers(dest="handoff_command", required=True)
    export = handoff_commands.add_parser("export", help="Export exactly three validated handoff files.")
    add_handoff_arguments(export)
    package = commands.add_parser("package", help="Validate and export operator-facing Production Packages.")
    package_commands = package.add_subparsers(dest="package_command", required=True)
    format_select = package_commands.add_parser("format-select", help="Select an explicit content format contract.")
    add_format_select_arguments(format_select)
    package_validate = package_commands.add_parser("validate", help="Validate format, duration, package and handoff gates.")
    add_package_validate_arguments(package_validate)
    package_export = package_commands.add_parser("export", help="Export a validated package to operator_outputs.")
    add_package_export_arguments(package_export)
    return parser


def status_payload() -> dict[str, object]:
    registry = SchemaRegistry.from_repository()
    return {
        "research_system_version": __version__,
        "schema_catalog_version": registry.catalog_version,
        "shared_core_readiness": registry.readiness(),
        "modules": {
            "market_discovery": {"status": "READY", "topic_scan": "READY", "market_scan": "READY"},
            "competitor_research": {"status": "READY", "video_probe": "READY", "dataset_build": "READY"},
            "topic_decision": "READY",
            "content_development": "READY",
            "production_handoff": "READY",
            "production_system_youtube_auto": "EXTERNAL_UNCHANGED",
            "learning_system": "NOT_IMPLEMENTED",
        },
    }


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.version:
        print(__version__)
        return 0
    try:
        if args.command == "discover" and args.discover_command == "topic-scan":
            return execute_topic(args)
        if args.command == "discover" and args.discover_command == "market-scan":
            return execute_market(args)
        if args.command == "competitor" and args.competitor_command == "video-probe":
            return execute_probe(args)
        if args.command == "competitor" and args.competitor_command == "dataset-build":
            return execute_dataset(args)
        if args.command == "topic" and args.topic_command == "decide":
            return execute_decision(args)
        if args.command == "content" and args.content_command == "project-create":
            return execute_project_create(args)
        if args.command == "content" and args.content_command == "status":
            return execute_content_status(args)
        if args.command == "content" and args.content_command == "prepare":
            return execute_prepare(args)
        if args.command == "content" and args.content_command == "validate":
            return execute_validate(args)
        if args.command == "handoff" and args.handoff_command == "export":
            return execute_handoff(args)
        if args.command == "package" and args.package_command == "format-select":
            return execute_format_select(args)
        if args.command == "package" and args.package_command == "validate":
            return execute_package_validate(args)
        if args.command == "package" and args.package_command == "export":
            return execute_package_export(args)
        print(json.dumps(status_payload(), indent=2, sort_keys=True))
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

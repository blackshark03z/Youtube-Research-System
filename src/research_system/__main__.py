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
            "topic_decision": "NOT_MIGRATED",
            "content_development": "NOT_MIGRATED",
            "production_handoff": "NOT_MIGRATED",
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
        print(json.dumps(status_payload(), indent=2, sort_keys=True))
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

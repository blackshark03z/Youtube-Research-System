from __future__ import annotations

import argparse
import json
import sys

from .competitor_research.video_probe.cli import add_arguments as add_probe_arguments
from .competitor_research.video_probe.cli import execute as execute_probe
from .discovery.topic_scan.cli import add_arguments as add_topic_arguments
from .discovery.topic_scan.cli import execute as execute_topic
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
    competitor = commands.add_parser("competitor", help="Competitor research commands.")
    competitor_commands = competitor.add_subparsers(dest="competitor_command", required=True)
    probe = competitor_commands.add_parser("video-probe", help="Probe one competitor video and channel baseline.")
    add_probe_arguments(probe)
    return parser


def status_payload() -> dict[str, object]:
    registry = SchemaRegistry.from_repository()
    return {
        "research_system_version": __version__,
        "schema_catalog_version": registry.catalog_version,
        "shared_core_readiness": registry.readiness(),
        "modules": {
            "market_discovery": {"status": "PARTIAL", "topic_scan": "READY", "remaining": "NOT_MIGRATED"},
            "competitor_research": {"status": "PARTIAL", "video_probe": "READY", "remaining": "NOT_MIGRATED"},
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
        if args.command == "competitor" and args.competitor_command == "video-probe":
            return execute_probe(args)
        print(json.dumps(status_payload(), indent=2, sort_keys=True))
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

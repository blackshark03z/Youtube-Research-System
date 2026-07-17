from __future__ import annotations

import argparse
import json

from .shared.schemas.registry import SchemaRegistry
from .version import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="research_system")
    parser.add_argument("command", nargs="?", choices=["status"], default="status")
    parser.add_argument("--version", action="store_true")
    return parser


def status_payload() -> dict[str, object]:
    registry = SchemaRegistry.from_repository()
    return {
        "research_system_version": __version__,
        "schema_catalog_version": registry.catalog_version,
        "shared_core_readiness": registry.readiness(),
        "modules": {
            "market_discovery": "NOT_MIGRATED",
            "competitor_research": "NOT_MIGRATED",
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
    print(json.dumps(status_payload(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


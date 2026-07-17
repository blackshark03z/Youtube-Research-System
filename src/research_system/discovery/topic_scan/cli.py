from __future__ import annotations

import argparse

from ...cli_support import build_youtube_client, parse_anchor
from .service import TopicScanOptions, run_topic_scan


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--query", action="append", required=True)
    parser.add_argument("--results", type=int, default=8)
    parser.add_argument("--recent", type=int, default=12)
    parser.add_argument("--published-days", type=int, default=365)
    parser.add_argument("--min-duration", type=int, default=300)
    parser.add_argument("--api-key", action="append")
    parser.add_argument("--config")
    parser.add_argument("--anchor-time", help="Deterministic UTC timestamp, for example 2026-07-17T12:00:00Z")
    parser.add_argument("--output-dir", default="topic_opportunity_scan")
    parser.add_argument("--legacy-output", action="store_true")


def execute(args: argparse.Namespace) -> int:
    client = build_youtube_client(api_keys=args.api_key, config_path=args.config)
    paths = run_topic_scan(
        client,
        TopicScanOptions(tuple(args.query), args.results, args.recent, args.published_days, args.min_duration),
        args.output_dir,
        anchor=parse_anchor(args.anchor_time),
        legacy_output=args.legacy_output,
    )
    print(f"Topic scan complete. Artifacts: {len(paths)}")
    for path in paths:
        print(path)
    return 0

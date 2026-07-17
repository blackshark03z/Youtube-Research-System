from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ...cli_support import build_youtube_client, load_domain_profile_reference, parse_anchor
from .service import MarketScanOptions, QuerySpec, read_query_specs, run_market_scan


def add_arguments(parser: argparse.ArgumentParser) -> None:
    query = parser.add_mutually_exclusive_group(required=True)
    query.add_argument("--queries-file")
    query.add_argument("--query", action="append")
    parser.add_argument("--cluster", default="unclustered")
    parser.add_argument("--published-after")
    parser.add_argument("--published-before")
    parser.add_argument("--orders", default="viewCount,date")
    parser.add_argument("--pages-per-order", type=int, default=1)
    parser.add_argument("--region-code", default="US")
    parser.add_argument("--relevance-language", default="en")
    parser.add_argument("--min-duration-seconds", type=int, default=240)
    parser.add_argument("--max-duration-seconds", type=int, default=7200)
    parser.add_argument("--channel-snapshot-limit", type=int, default=40)
    parser.add_argument("--channel-history-uploads", type=int, default=30)
    parser.add_argument("--history-max-age-days", type=int, default=730)
    parser.add_argument("--api-key", action="append")
    parser.add_argument("--config")
    parser.add_argument("--domain-profile", help="JSON domain_profile_reference or compatible four-field reference")
    parser.add_argument("--anchor-time", help="Deterministic UTC timestamp, for example 2026-07-17T12:00:00Z")
    parser.add_argument("--output-dir", default="market_scan")
    parser.add_argument("--legacy-output", action="store_true")


def execute(args: argparse.Namespace) -> int:
    anchor = parse_anchor(args.anchor_time) if args.anchor_time else datetime.now(timezone.utc)
    specs = (
        read_query_specs(args.queries_file)
        if args.queries_file
        else [QuerySpec(args.cluster, value.strip()) for value in args.query if value.strip()]
    )
    options = MarketScanOptions(
        queries=tuple(specs),
        published_after=args.published_after or (anchor - timedelta(days=550)).strftime("%Y-%m-%dT00:00:00Z"),
        published_before=args.published_before or anchor.strftime("%Y-%m-%dT%H:%M:%SZ"),
        orders=tuple(value.strip() for value in args.orders.split(",") if value.strip()),
        pages_per_order=args.pages_per_order,
        region_code=args.region_code,
        relevance_language=args.relevance_language,
        min_duration_seconds=args.min_duration_seconds,
        max_duration_seconds=args.max_duration_seconds,
        channel_snapshot_limit=args.channel_snapshot_limit,
        channel_history_uploads=args.channel_history_uploads,
        history_max_age_days=args.history_max_age_days,
        queries_file=args.queries_file,
        domain_profile=load_domain_profile_reference(args.domain_profile),
    )
    client = build_youtube_client(api_keys=args.api_key, config_path=args.config)
    paths = run_market_scan(client, options, Path(args.output_dir), anchor=anchor, legacy_output=args.legacy_output)
    print(f"Market scan complete. Artifacts: {len(paths)}")
    for path in paths:
        print(path)
    return 0

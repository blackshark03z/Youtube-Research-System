from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from research_system.cli_support import build_youtube_client
from research_system.discovery.market_scan import MarketScanOptions, read_query_specs, run_market_scan


def _parser(now: datetime) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="YouTube market research scanner.")
    parser.add_argument("--queries-file", type=Path, default=ROOT / "market_queries.csv")
    parser.add_argument("--key-file", type=Path, default=ROOT / "youtube_api_key.txt")
    parser.add_argument("--output-root", type=Path, default=ROOT / "output")
    parser.add_argument("--published-after", default=(now - timedelta(days=550)).strftime("%Y-%m-%dT00:00:00Z"))
    parser.add_argument("--published-before", default=now.strftime("%Y-%m-%dT%H:%M:%SZ"))
    parser.add_argument("--orders", default="viewCount,date")
    parser.add_argument("--pages-per-order", type=int, default=1)
    parser.add_argument("--region-code", default="US")
    parser.add_argument("--relevance-language", default="en")
    parser.add_argument("--min-duration-seconds", type=int, default=240)
    parser.add_argument("--max-duration-seconds", type=int, default=7200)
    parser.add_argument("--channel-snapshot-limit", type=int, default=40)
    parser.add_argument("--channel-history-uploads", type=int, default=30)
    parser.add_argument("--history-max-age-days", type=int, default=730)
    parser.add_argument("--self-test", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    now = datetime.now(timezone.utc)
    args = _parser(now).parse_args(argv)
    if args.self_test:
        assert read_query_specs
        print("SELF_TEST_OK")
        return 0
    print("DEPRECATION: use `python -m research_system discover market-scan`.", file=sys.stderr)
    key = args.key_file.read_text(encoding="utf-8").strip() if args.key_file.exists() else None
    client = build_youtube_client(api_keys=[key] if key else None, config_path=None)
    output = args.output_root / f"run_{now.strftime('%Y%m%d_%H%M%S')}"
    options = MarketScanOptions(
        tuple(read_query_specs(args.queries_file)), args.published_after, args.published_before,
        tuple(value.strip() for value in args.orders.split(",") if value.strip()),
        args.pages_per_order, args.region_code, args.relevance_language,
        args.min_duration_seconds, args.max_duration_seconds, args.channel_snapshot_limit,
        args.channel_history_uploads, args.history_max_age_days, str(args.queries_file),
    )
    paths = run_market_scan(client, options, output, anchor=now, legacy_output=True)
    print(f"OUTPUT_DIR={output.resolve()}")
    print(f"ARTIFACTS={len(paths)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

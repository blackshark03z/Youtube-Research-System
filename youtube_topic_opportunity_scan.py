#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from research_system.cli_support import build_youtube_client
from research_system.discovery.topic_scan import TopicScanOptions, run_topic_scan


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--query", action="append", required=True)
    parser.add_argument("--results", type=int, default=8)
    parser.add_argument("--recent", type=int, default=12)
    parser.add_argument("--published-days", type=int, default=365)
    parser.add_argument("--min-duration", type=int, default=300)
    parser.add_argument("--api-key")
    parser.add_argument("--output-dir", default="topic_opportunity_scan")
    args = parser.parse_args()
    print("DEPRECATION: use 'python -m research_system discover topic-scan'. This legacy command still works; no removal date is scheduled.", file=sys.stderr)
    client = build_youtube_client(api_keys=[args.api_key] if args.api_key else None, config_path=None)
    run_topic_scan(client, TopicScanOptions(tuple(args.query), args.results, args.recent, args.published_days, args.min_duration), args.output_dir, legacy_output=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)

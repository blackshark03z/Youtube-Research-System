from __future__ import annotations

import argparse

from ...cli_support import build_youtube_client, parse_anchor
from .service import VideoProbeOptions, run_video_probe


def add_arguments(parser: argparse.ArgumentParser) -> None:
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--query", help="Find a video by title or keyword.")
    source.add_argument("--video-id", help="YouTube video ID or URL.")
    parser.add_argument("--recent", type=int, default=12)
    parser.add_argument("--api-key", action="append")
    parser.add_argument("--config")
    parser.add_argument("--anchor-time", help="Deterministic UTC timestamp, for example 2026-07-17T12:00:00Z")
    parser.add_argument("--output-dir", default="competitor_probe_output")
    parser.add_argument("--legacy-output", action="store_true")


def execute(args: argparse.Namespace) -> int:
    client = build_youtube_client(api_keys=args.api_key, config_path=args.config)
    paths = run_video_probe(
        client,
        VideoProbeOptions(query=args.query, video_id=args.video_id, recent=args.recent),
        args.output_dir,
        anchor=parse_anchor(args.anchor_time),
        legacy_output=args.legacy_output,
    )
    print(f"Video probe complete. Artifacts: {len(paths)}")
    for path in paths:
        print(path)
    return 0

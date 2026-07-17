#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from research_system.cli_support import build_youtube_client
from research_system.competitor_research.video_probe import VideoProbeOptions, run_video_probe


def main() -> int:
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--query", help="Tìm video bằng tiêu đề/từ khóa.")
    source.add_argument("--video-id", help="Video ID hoặc URL YouTube.")
    parser.add_argument("--recent", type=int, default=12, help="Số video mới nhất.")
    parser.add_argument("--api-key", help="API key trực tiếp; không khuyến nghị.")
    parser.add_argument("--output-dir", default="competitor_probe_output")
    args = parser.parse_args()
    print("DEPRECATION: use 'python -m research_system competitor video-probe'. This legacy command still works; no removal date is scheduled.", file=sys.stderr)
    client = build_youtube_client(api_keys=[args.api_key] if args.api_key else None, config_path=None)
    run_video_probe(client, VideoProbeOptions(query=args.query, video_id=args.video_id, recent=args.recent), args.output_dir, legacy_output=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)

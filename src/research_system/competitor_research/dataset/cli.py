from __future__ import annotations

import argparse
import csv
from pathlib import Path

from ...cli_support import build_youtube_client, load_domain_profile_reference, parse_anchor
from .service import ChannelRequest, DatasetOptions, run_dataset_build


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--channel", action="append")
    parser.add_argument("--channel-list")
    parser.add_argument("--topic-scan-csv")
    parser.add_argument("--top-channels", type=int, default=8)
    parser.add_argument("--videos-per-channel", type=int, default=30)
    parser.add_argument("--min-duration", type=int, default=300)
    parser.add_argument("--max-duration", type=int)
    parser.add_argument("--max-uploads-scanned", type=int, default=500)
    parser.add_argument("--min-baseline-age-days", type=float, default=7)
    parser.add_argument("--download-thumbnails", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--download-transcripts", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--refresh-assets", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--operator-channel-id", default="multi_channel")
    parser.add_argument("--api-key", action="append")
    parser.add_argument("--config")
    parser.add_argument("--domain-profile", help="JSON domain_profile_reference or compatible four-field reference")
    parser.add_argument("--anchor-time", help="Deterministic UTC timestamp, for example 2026-07-17T12:00:00Z")
    parser.add_argument("--output-dir", default="competitor_dataset")
    parser.add_argument("--legacy-output", action="store_true")


def _requests(args: argparse.Namespace) -> list[ChannelRequest]:
    values = [value.strip() for value in (args.channel or []) if value.strip()]
    if args.channel_list:
        values.extend(
            line.strip() for line in Path(args.channel_list).read_text(encoding="utf-8-sig").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
    if args.topic_scan_csv:
        with Path(args.topic_scan_csv).open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        ranked: dict[str, float] = {}
        for row in rows:
            channel_id = (row.get("channel_id") or row.get("CHANNEL_ID") or "").strip()
            if channel_id:
                score = row.get("opportunity_score") or row.get("OPPORTUNITY_SCORE") or 0
                try:
                    ranked[channel_id] = max(ranked.get(channel_id, 0), float(score))
                except (TypeError, ValueError):
                    ranked.setdefault(channel_id, 0)
        values.extend(
            channel_id for channel_id, _ in sorted(ranked.items(), key=lambda item: item[1], reverse=True)[:args.top_channels]
        )
    deduped = list(dict.fromkeys(values))
    if not deduped:
        raise ValueError("Provide --channel, --channel-list, or --topic-scan-csv.")
    return [ChannelRequest(value) for value in deduped]


def execute(args: argparse.Namespace) -> int:
    client = build_youtube_client(api_keys=args.api_key, config_path=args.config)
    options = DatasetOptions(
        channels=tuple(_requests(args)),
        videos_per_channel=args.videos_per_channel,
        min_duration_seconds=args.min_duration,
        max_duration_seconds=args.max_duration,
        max_uploads_scanned_per_channel=args.max_uploads_scanned,
        min_baseline_age_days=args.min_baseline_age_days,
        download_thumbnails=args.download_thumbnails,
        download_transcripts=args.download_transcripts,
        refresh_assets=args.refresh_assets,
        resume=args.resume,
        operator_channel_id=args.operator_channel_id,
        domain_profile=load_domain_profile_reference(args.domain_profile),
    )
    paths = run_dataset_build(
        client, options, args.output_dir,
        anchor=parse_anchor(args.anchor_time) if args.anchor_time else None,
        legacy_output=args.legacy_output,
    )
    print(f"Competitor dataset complete. Artifacts: {len(paths)}")
    for path in paths:
        print(path)
    return 0

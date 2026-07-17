from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from research_system.cli_support import build_youtube_client
from research_system.competitor_research.dataset import ChannelRequest, DatasetOptions, run_dataset_build
from research_system.competitor_research.dataset.service import (
    GROWTH_FIELDS,
    SNAPSHOT_FIELDS,
    _growth_rows,
    _legacy_csv,
    _read_csv,
    _snapshot_rows,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="YouTube competitor dataset tool")
    parser.add_argument("--version", action="version", version="%(prog)s 1.1.2")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("collect", "resume"):
        command = commands.add_parser(name)
        command.add_argument("--config", default="config/app.local.yaml")
        command.add_argument("--secrets", default="config/secrets.local.yaml")
        command.add_argument("--output-dir")
        command.add_argument("--debug", action="store_true")
        command.add_argument("--channel", action="append")
        command.add_argument("--channel-list")
        command.add_argument("--topic-scan-csv")
        command.add_argument("--top-channels", type=int, default=8)
        command.add_argument("--videos-per-channel", type=int)
        command.add_argument("--min-duration", type=int)
        command.add_argument("--max-duration", type=int)
        command.add_argument("--download-thumbnails", action="store_true")
        command.add_argument("--download-transcripts", action="store_true")
        command.add_argument("--no-download-transcripts", action="store_true")
        command.add_argument("--refresh-assets", action="store_true")
        command.add_argument("--no-zip", action="store_true")
    for name in ("snapshot", "package", "inspect", "validate-config"):
        command = commands.add_parser(name)
        command.add_argument("--config", default="config/app.local.yaml")
        command.add_argument("--secrets", default="config/secrets.local.yaml")
        command.add_argument("--output-dir", default="outputs/competitor_dataset")
        command.add_argument("--debug", action="store_true")
        if name in {"snapshot", "package", "inspect"}:
            command.add_argument("--dataset-dir")
        if name == "snapshot":
            command.add_argument("--label")
        if name == "validate-config":
            command.add_argument("--operational", action="store_true")
    return parser


def _channel_values(args: argparse.Namespace) -> list[str]:
    values = list(args.channel or [])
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
                try:
                    ranked[channel_id] = max(ranked.get(channel_id, 0), float(row.get("opportunity_score") or 0))
                except (TypeError, ValueError):
                    ranked.setdefault(channel_id, 0)
        values.extend(
            channel_id for channel_id, _ in sorted(ranked.items(), key=lambda item: item[1], reverse=True)[:args.top_channels]
        )
    return list(dict.fromkeys(values))


def _yaml(path: str) -> dict:
    source = Path(path)
    if not source.exists():
        return {}
    try:
        import yaml
    except ImportError as exc:
        raise RuntimeError("PyYAML is required only when a legacy YAML file is supplied.") from exc
    value = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
    if not isinstance(value, dict):
        raise ValueError(f"Legacy YAML root must be a mapping: {source}")
    return value


def _legacy_keys(path: str) -> list[str]:
    data = _yaml(path)
    youtube = data.get("youtube", {}) if isinstance(data.get("youtube"), dict) else {}
    values = youtube.get("api_keys") or data.get("api_keys") or []
    if isinstance(values, str):
        values = [values]
    return [str(value).strip() for value in values if str(value).strip()]


def _package(dataset_dir: Path) -> tuple[Path, str]:
    stamp = datetime.fromtimestamp(dataset_dir.stat().st_mtime, tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = dataset_dir.parent / f"{dataset_dir.name}_{stamp}.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as handle:
        for path in sorted(dataset_dir.rglob("*")):
            if path.is_file():
                handle.write(path, path.relative_to(dataset_dir.parent))
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(archive.suffix + ".sha256").write_text(
        f"{checksum}  {archive.name}\n", encoding="utf-8"
    )
    return archive, checksum


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    print("DEPRECATION: use `python -m research_system competitor dataset-build`.", file=sys.stderr)
    config = _yaml(args.config)
    project = config.get("project", {}) if isinstance(config.get("project"), dict) else {}
    collection = config.get("collection", {}) if isinstance(config.get("collection"), dict) else {}
    thumbnails = config.get("thumbnails", {}) if isinstance(config.get("thumbnails"), dict) else {}
    transcripts = config.get("transcripts", {}) if isinstance(config.get("transcripts"), dict) else {}
    output = Path(args.output_dir or project.get("output_dir") or "outputs/competitor_dataset")
    if args.command == "inspect":
        dataset_dir = Path(args.dataset_dir or output)
        print(json.dumps({
            "dataset_dir": str(dataset_dir.resolve()),
            "channel_count": len(_read_csv(dataset_dir / "channels.csv")),
            "video_count": len(_read_csv(dataset_dir / "videos.csv")),
        }, indent=2))
        return 0
    if args.command == "validate-config":
        print(json.dumps({"config": config, "api_keys": ["REDACTED"] * len(_legacy_keys(args.secrets))}, indent=2))
        return 0
    if args.command == "package":
        dataset_dir = Path(args.dataset_dir or output)
        if not dataset_dir.exists():
            raise FileNotFoundError(dataset_dir)
        archive, checksum = _package(dataset_dir)
        print(f"ZIP={archive}")
        print(f"SHA256={checksum}")
        return 0
    if args.command == "snapshot":
        dataset_dir = Path(args.dataset_dir or output)
        videos = _read_csv(dataset_dir / "videos.csv")
        if not videos:
            raise FileNotFoundError(dataset_dir / "videos.csv")
        now = datetime.now(timezone.utc)
        current = _snapshot_rows(videos, now.isoformat(timespec="seconds").replace("+00:00", "Z"))
        snapshots = dataset_dir / "snapshots"
        history_path = snapshots / "snapshot_history.csv"
        history = _read_csv(history_path)
        label = args.label or now.strftime("%Y%m%dT%H%M%SZ")
        _legacy_csv(snapshots / f"snapshot_{label}.csv", SNAPSHOT_FIELDS, current)
        _legacy_csv(history_path, SNAPSHOT_FIELDS, [*history, *current])
        _legacy_csv(snapshots / "growth.csv", GROWTH_FIELDS, _growth_rows(history, current))
        print(json.dumps({"dataset_dir": str(dataset_dir.resolve()), "snapshot_label": label, "video_count": len(videos)}, indent=2))
        return 0
    channels = _channel_values(args)
    for item in config.get("channels", []):
        value = item.get("value") if isinstance(item, dict) else item
        if value:
            channels.append(str(value))
    channels = list(dict.fromkeys(channels))
    if not channels:
        raise ValueError("At least one --channel or --channel-list entry is required.")
    client = build_youtube_client(api_keys=_legacy_keys(args.secrets) or None, config_path=None)
    options = DatasetOptions(
        tuple(ChannelRequest(value) for value in channels),
        videos_per_channel=args.videos_per_channel or int(collection.get("videos_per_channel", 30)),
        min_duration_seconds=args.min_duration or int(collection.get("min_duration_seconds", 300)),
        max_duration_seconds=args.max_duration if args.max_duration is not None else collection.get("max_duration_seconds"),
        max_uploads_scanned_per_channel=int(collection.get("max_uploads_scanned_per_channel", 500)),
        min_baseline_age_days=float(collection.get("min_baseline_age_days", 7)),
        download_thumbnails=args.download_thumbnails or bool(thumbnails.get("enabled", True)),
        download_transcripts=(
            (args.download_transcripts or bool(transcripts.get("enabled", False)))
            and not args.no_download_transcripts
        ),
        refresh_assets=args.refresh_assets,
        resume=args.command == "resume",
    )
    paths = run_dataset_build(client, options, output, legacy_output=True)
    if not args.no_zip:
        archive, checksum = _package(output)
        print(f"ZIP={archive}")
        print(f"SHA256={checksum}")
    print(f"OUTPUT_DIR={output.resolve()}")
    print(f"ARTIFACTS={len(paths)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

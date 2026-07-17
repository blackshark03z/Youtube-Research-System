from __future__ import annotations

import csv
import io
import json
import re
import statistics
import unicodedata
import urllib.parse
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Protocol

from ...shared.identity.ids import deterministic_id
from ...shared.manifests import artifact_entry, build_research_run_manifest
from ...shared.parsing.common import legacy_duration_to_seconds, legacy_format_duration, safe_int
from ...shared.schemas import SchemaRegistry
from ...shared.storage.atomic import (
    atomic_write_bytes,
    atomic_write_json,
    atomic_write_native_text,
    atomic_write_text,
    sha256_bytes,
    sha256_file,
)
from ...shared.time.utc import parse_utc, to_utc_iso
from ...shared.validation.policies import validate_instance
from ...version import __version__
from ..video_probe import VideoProbeOptions, run_video_probe


VIDEO_FIELDS = [
    "CHANNEL_NAME", "CHANNEL_ID", "CHANNEL_URL", "COMPETITOR_GROUP", "VIDEO_ID", "VIDEO_URL",
    "TITLE", "PUBLISHED_AT", "AGE_DAYS", "DURATION_SECONDS", "DURATION_TEXT", "VIEWS", "LIKES",
    "COMMENTS", "VIEWS_PER_DAY", "CHANNEL_SUBSCRIBERS", "VIEWS_PER_SUBSCRIBER",
    "LIKES_PER_1000_VIEWS", "COMMENTS_PER_1000_VIEWS", "RECENT_MEDIAN_VIEWS",
    "RECENT_MEDIAN_VIEWS_PER_DAY", "OUTLIER_SCORE", "VELOCITY_OUTLIER_SCORE",
    "OPPORTUNITY_SCORE", "THUMBNAIL_FILENAME", "THUMBNAIL_URL", "THUMBNAIL_SELECTION_REASON",
    "THUMBNAIL_STATUS", "TRANSCRIPT_FILENAME", "TRANSCRIPT_SELECTION_REASON", "TRANSCRIPT_STATUS",
    "CAPTION_AVAILABLE", "DESCRIPTION", "TOPIC", "HISTORICAL_EVENT", "TITLE_PATTERN",
    "THUMBNAIL_TEXT", "THUMBNAIL_CONCEPT", "OPENING_TYPE", "VIDEO_FORMAT", "NOTES", "COLLECTED_AT",
]

CHANNEL_FIELDS = [
    "CHANNEL_NAME", "CHANNEL_ID", "CHANNEL_URL", "HANDLE", "COUNTRY", "PUBLISHED_AT",
    "SUBSCRIBERS", "TOTAL_VIEWS", "VIDEO_COUNT", "HIDDEN_SUBSCRIBERS", "UPLOADS_PLAYLIST_ID",
    "COMPETITOR_GROUP", "NOTES", "LONGFORM_VIDEOS_COLLECTED", "MEDIAN_LONGFORM_VIEWS",
    "MEDIAN_LONGFORM_VIEWS_PER_DAY", "COLLECTED_AT",
]

SNAPSHOT_FIELDS = [
    "SNAPSHOT_AT", "VIDEO_ID", "CHANNEL_ID", "CHANNEL_NAME", "TITLE", "PUBLISHED_AT",
    "VIEWS", "LIKES", "COMMENTS", "CHANNEL_SUBSCRIBERS", "RANK_BY_VIEWS",
    "RANK_BY_VIEWS_PER_DAY", "VIDEO_URL",
]

GROWTH_FIELDS = [
    "SNAPSHOT_AT", "VIDEO_ID", "CHANNEL_ID", "CHANNEL_NAME", "TITLE", "CURRENT_VIEWS",
    "CURRENT_LIKES", "CURRENT_COMMENTS", "NEW_VIEWS", "NEW_VIEWS_7D", "NEW_VIEWS_30D",
    "VIEW_GROWTH_RATE", "DAILY_VIEW_VELOCITY", "RANK_CHANGE", "GROWTH_PERIOD_DAYS",
]


class ApiClient(Protocol):
    def get(self, resource: str, **params: Any) -> dict[str, Any]: ...


class _MeteredClient:
    def __init__(self, client: ApiClient):
        self.client = client
        self.request_count = 0

    def get(self, resource: str, **params: Any) -> dict[str, Any]:
        self.request_count += 1
        return self.client.get(resource, **params)


TranscriptFetcher = Callable[[str], tuple[str, str, str, bool]]
ThumbnailFetcher = Callable[[str], bytes]


@dataclass(frozen=True)
class ChannelRequest:
    value: str
    group: str = "direct"
    notes: str = ""


@dataclass(frozen=True)
class DatasetOptions:
    channels: tuple[ChannelRequest, ...]
    videos_per_channel: int = 30
    min_duration_seconds: int = 300
    max_duration_seconds: int | None = None
    max_uploads_scanned_per_channel: int = 500
    min_baseline_age_days: float = 7
    download_thumbnails: bool = True
    download_transcripts: bool = False
    refresh_assets: bool = False
    resume: bool = False
    operator_channel_id: str = "multi_channel"
    date_range_start: str | None = None
    domain_profile: dict[str, str] | None = None

    def validate(self) -> None:
        if not self.channels:
            raise ValueError("At least one competitor channel is required.")
        if self.videos_per_channel < 1 or self.max_uploads_scanned_per_channel < self.videos_per_channel:
            raise ValueError("video collection limits are invalid.")
        if self.min_duration_seconds < 0:
            raise ValueError("min_duration_seconds cannot be negative.")
        if self.max_duration_seconds is not None and self.max_duration_seconds < self.min_duration_seconds:
            raise ValueError("max_duration_seconds must be at least min_duration_seconds.")


def extract_channel_reference(value: str) -> tuple[str, str]:
    raw = value.strip()
    if raw.startswith("@") and len(raw) > 1:
        return "handle", raw[1:]
    if raw.startswith("UC") and len(raw) == 24:
        return "id", raw
    parsed = urllib.parse.urlparse(raw if "://" in raw else f"https://{raw}")
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if "youtube.com" in parsed.netloc.lower() or "youtu.be" in parsed.netloc.lower():
        if len(parts) >= 2 and parts[0] == "channel":
            return "id", parts[1]
        if parts and parts[0].startswith("@"):
            return "handle", parts[0][1:]
        if len(parts) >= 2 and parts[0] == "user":
            return "username", parts[1]
    return "search", raw


def _resolve_channel(client: ApiClient, request: ChannelRequest) -> dict[str, Any]:
    kind, token = extract_channel_reference(request.value)
    params: dict[str, Any] = {"part": "snippet,contentDetails,statistics", "maxResults": 1}
    if kind == "id":
        params["id"] = token
    elif kind == "handle":
        params["forHandle"] = token
    elif kind == "username":
        params["forUsername"] = token
    else:
        search = client.get("search", part="snippet", q=token, type="channel", maxResults=5, order="relevance")
        items = search.get("items", [])
        if not items:
            raise RuntimeError(f"No YouTube channel found for: {request.value}")
        params["id"] = items[0].get("snippet", {}).get("channelId") or items[0].get("id", {}).get("channelId")
    items = client.get("channels", **params).get("items", [])
    if not items:
        raise RuntimeError(f"No YouTube channel found for: {request.value}")
    channel = dict(items[0])
    channel["_competitor_group"] = request.group
    channel["_notes"] = request.notes
    return channel


def _batch_videos(client: ApiClient, video_ids: list[str]) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    unique = list(dict.fromkeys(video_ids))
    for index in range(0, len(unique), 50):
        batch = unique[index:index + 50]
        if not batch:
            continue
        payload = client.get(
            "videos", part="snippet,contentDetails,statistics,liveStreamingDetails", id=",".join(batch)
        )
        output.update({item["id"]: item for item in payload.get("items", [])})
    return output


def _eligible(item: dict[str, Any], options: DatasetOptions) -> bool:
    duration = legacy_duration_to_seconds(item.get("contentDetails", {}).get("duration", ""))
    if duration < options.min_duration_seconds:
        return False
    if options.max_duration_seconds is not None and duration > options.max_duration_seconds:
        return False
    if item.get("liveStreamingDetails"):
        return False
    return item.get("snippet", {}).get("liveBroadcastContent") in (None, "none")


def _recent_longform(
    client: ApiClient, playlist_id: str, options: DatasetOptions
) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    scanned = 0
    token: str | None = None
    while len(output) < options.videos_per_channel and scanned < options.max_uploads_scanned_per_channel:
        payload = client.get(
            "playlistItems",
            part="contentDetails",
            playlistId=playlist_id,
            maxResults=min(50, options.max_uploads_scanned_per_channel - scanned),
            pageToken=token,
        )
        ids = [
            item.get("contentDetails", {}).get("videoId", "")
            for item in payload.get("items", [])
            if item.get("contentDetails", {}).get("videoId")
        ]
        scanned += len(ids)
        videos = _batch_videos(client, ids)
        for video_id in ids:
            item = videos.get(video_id)
            if item and _eligible(item, options):
                output.append(item)
                if len(output) >= options.videos_per_channel:
                    break
        token = payload.get("nextPageToken")
        if not token or not ids:
            break
    output.sort(key=lambda item: item.get("snippet", {}).get("publishedAt", ""), reverse=True)
    return output[:options.videos_per_channel]


def _safe_float(value: Any) -> float | None:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


def _round_or_blank(value: float | None) -> float | str:
    return "" if value is None else round(value, 4)


def _slugify(value: str, limit: int = 60) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^A-Za-z0-9]+", "_", normalized).strip("_").lower()
    return (slug[:limit] or "channel").rstrip("_")


def add_channel_baselines(rows: list[dict[str, Any]], min_age_days: float) -> None:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["CHANNEL_ID"])].append(row)
    for channel_rows in grouped.values():
        baseline = [row for row in channel_rows if float(row.get("AGE_DAYS") or 0) >= min_age_days]
        if len(baseline) < 3:
            baseline = channel_rows
        median_views = float(statistics.median([safe_int(row["VIEWS"]) for row in baseline])) if baseline else 0
        median_vpd = float(statistics.median([float(row["VIEWS_PER_DAY"]) for row in baseline])) if baseline else 0
        for row in channel_rows:
            views, likes, comments = safe_int(row["VIEWS"]), safe_int(row["LIKES"]), safe_int(row["COMMENTS"])
            outlier = views / median_views if median_views else None
            velocity = float(row["VIEWS_PER_DAY"]) / median_vpd if median_vpd else None
            row.update({
                "RECENT_MEDIAN_VIEWS": round(median_views, 4),
                "RECENT_MEDIAN_VIEWS_PER_DAY": round(median_vpd, 4),
                "OUTLIER_SCORE": _round_or_blank(outlier),
                "VELOCITY_OUTLIER_SCORE": _round_or_blank(velocity),
                "LIKES_PER_1000_VIEWS": _round_or_blank((likes / views) * 1000 if views else None),
                "COMMENTS_PER_1000_VIEWS": _round_or_blank((comments / views) * 1000 if views else None),
                "OPPORTUNITY_SCORE": _round_or_blank(
                    ((outlier or 0) * .7) + ((velocity or 0) * .3)
                ),
            })


def select_thumbnails(rows: list[dict[str, Any]]) -> dict[str, set[str]]:
    selected: dict[str, set[str]] = defaultdict(set)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["CHANNEL_ID"])].append(row)
    for channel_rows in grouped.values():
        for row in sorted(channel_rows, key=lambda value: safe_int(value["VIEWS"]), reverse=True)[:10]:
            selected[str(row["VIDEO_ID"])].add("top_views")
        for row in sorted(channel_rows, key=lambda value: _safe_float(value["OUTLIER_SCORE"]) or 0, reverse=True)[:10]:
            selected[str(row["VIDEO_ID"])].add("top_outlier")
        for row in sorted(channel_rows, key=lambda value: value["PUBLISHED_AT"], reverse=True)[:10]:
            selected[str(row["VIDEO_ID"])].add("newest")
        controls = [row for row in channel_rows if (_safe_float(row["OUTLIER_SCORE"]) or 0) < 3]
        for row in sorted(controls, key=lambda value: safe_int(value["VIEWS"]))[:5]:
            selected[str(row["VIDEO_ID"])].add("low_control")
    return dict(selected)


def select_transcripts(rows: list[dict[str, Any]]) -> dict[str, set[str]]:
    selected: dict[str, set[str]] = defaultdict(set)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["CHANNEL_ID"])].append(row)
    for channel_rows in grouped.values():
        ranked = sorted(channel_rows, key=lambda row: _safe_float(row["OUTLIER_SCORE"]) or 0, reverse=True)
        selected[str(ranked[0]["VIDEO_ID"])].add("strong_outlier")
        middle = min(channel_rows, key=lambda row: abs((_safe_float(row["OUTLIER_SCORE"]) or 1) - 1))
        selected[str(middle["VIDEO_ID"])].add("median_control")
        selected[str(ranked[-1]["VIDEO_ID"])].add("weak_control")
    return dict(selected)


def _best_thumbnail(item: dict[str, Any]) -> tuple[str, int, int]:
    thumbnails = item.get("snippet", {}).get("thumbnails", {})
    for key in ("maxres", "standard", "high", "medium", "default"):
        data = thumbnails.get(key, {})
        if data.get("url"):
            return str(data["url"]), max(safe_int(data.get("width")), 1), max(safe_int(data.get("height")), 1)
    video_id = str(item.get("id", ""))
    return f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg", 1280, 720


def _video_row(item: dict[str, Any], channel: dict[str, Any], anchor: datetime) -> dict[str, Any]:
    snippet, details, stats = item.get("snippet", {}), item.get("contentDetails", {}), item.get("statistics", {})
    channel_snippet, channel_stats = channel.get("snippet", {}), channel.get("statistics", {})
    published = str(snippet.get("publishedAt") or to_utc_iso(anchor))
    age = max((anchor - parse_utc(published)).total_seconds() / 86400, 1 / 24)
    duration = legacy_duration_to_seconds(details.get("duration", ""))
    views, likes, comments = safe_int(stats.get("viewCount")), safe_int(stats.get("likeCount")), safe_int(stats.get("commentCount"))
    hidden = bool(channel_stats.get("hiddenSubscriberCount", False))
    subscribers = None if hidden else safe_int(channel_stats.get("subscriberCount"))
    video_id, channel_id = str(item.get("id", "")), str(channel.get("id", ""))
    thumb_url, _, _ = _best_thumbnail(item)
    return {
        "CHANNEL_NAME": str(channel_snippet.get("title") or snippet.get("channelTitle") or ""),
        "CHANNEL_ID": channel_id, "CHANNEL_URL": f"https://www.youtube.com/channel/{channel_id}",
        "COMPETITOR_GROUP": str(channel.get("_competitor_group") or "direct"),
        "VIDEO_ID": video_id, "VIDEO_URL": f"https://www.youtube.com/watch?v={video_id}",
        "TITLE": str(snippet.get("title") or video_id), "PUBLISHED_AT": published,
        "AGE_DAYS": round(age, 4), "DURATION_SECONDS": duration, "DURATION_TEXT": legacy_format_duration(duration),
        "VIEWS": views, "LIKES": likes, "COMMENTS": comments, "VIEWS_PER_DAY": round(views / age, 4),
        "CHANNEL_SUBSCRIBERS": "" if subscribers is None else subscribers,
        "VIEWS_PER_SUBSCRIBER": round(views / subscribers, 4) if subscribers else "",
        "LIKES_PER_1000_VIEWS": "", "COMMENTS_PER_1000_VIEWS": "", "RECENT_MEDIAN_VIEWS": "",
        "RECENT_MEDIAN_VIEWS_PER_DAY": "", "OUTLIER_SCORE": "", "VELOCITY_OUTLIER_SCORE": "",
        "OPPORTUNITY_SCORE": "", "THUMBNAIL_FILENAME": "", "THUMBNAIL_URL": thumb_url,
        "THUMBNAIL_SELECTION_REASON": "", "THUMBNAIL_STATUS": "", "TRANSCRIPT_FILENAME": "",
        "TRANSCRIPT_SELECTION_REASON": "", "TRANSCRIPT_STATUS": "",
        "CAPTION_AVAILABLE": str(details.get("caption") or "false").lower(),
        "DESCRIPTION": str(snippet.get("description") or ""), "TOPIC": "", "HISTORICAL_EVENT": "",
        "TITLE_PATTERN": "", "THUMBNAIL_TEXT": "", "THUMBNAIL_CONCEPT": "", "OPENING_TYPE": "",
        "VIDEO_FORMAT": "LONG", "NOTES": "", "COLLECTED_AT": to_utc_iso(anchor),
        "_THUMBNAIL_WIDTH": _best_thumbnail(item)[1], "_THUMBNAIL_HEIGHT": _best_thumbnail(item)[2],
        "_RAW": item,
    }


def _channel_row(channel: dict[str, Any], videos: list[dict[str, Any]], anchor: datetime) -> dict[str, Any]:
    snippet, details, stats = channel.get("snippet", {}), channel.get("contentDetails", {}), channel.get("statistics", {})
    channel_id = str(channel.get("id", ""))
    return {
        "CHANNEL_NAME": str(snippet.get("title") or channel_id), "CHANNEL_ID": channel_id,
        "CHANNEL_URL": f"https://www.youtube.com/channel/{channel_id}", "HANDLE": str(snippet.get("customUrl") or ""),
        "COUNTRY": str(snippet.get("country") or ""), "PUBLISHED_AT": str(snippet.get("publishedAt") or ""),
        "SUBSCRIBERS": "" if stats.get("hiddenSubscriberCount", False) else safe_int(stats.get("subscriberCount")),
        "TOTAL_VIEWS": safe_int(stats.get("viewCount")), "VIDEO_COUNT": safe_int(stats.get("videoCount")),
        "HIDDEN_SUBSCRIBERS": str(bool(stats.get("hiddenSubscriberCount", False))).lower(),
        "UPLOADS_PLAYLIST_ID": str(details.get("relatedPlaylists", {}).get("uploads") or ""),
        "COMPETITOR_GROUP": str(channel.get("_competitor_group") or "direct"),
        "NOTES": str(channel.get("_notes") or ""), "LONGFORM_VIDEOS_COLLECTED": len(videos),
        "MEDIAN_LONGFORM_VIEWS": round(float(statistics.median([safe_int(row["VIEWS"]) for row in videos])), 4) if videos else 0,
        "MEDIAN_LONGFORM_VIEWS_PER_DAY": round(float(statistics.median([float(row["VIEWS_PER_DAY"]) for row in videos])), 4) if videos else 0,
        "COLLECTED_AT": to_utc_iso(anchor),
    }


def _public_row(row: dict[str, Any]) -> dict[str, Any]:
    return {key: row.get(key, "") for key in VIDEO_FIELDS}


def _legacy_csv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    atomic_write_bytes(path, buffer.getvalue().encode("utf-8-sig"))


def _legacy_json(path: Path, value: Any) -> None:
    atomic_write_native_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def _snapshot_rows(videos: list[dict[str, Any]], snapshot_at: str) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in videos:
        grouped[str(row["CHANNEL_ID"])].append(row)
    for channel_rows in grouped.values():
        by_views = sorted(channel_rows, key=lambda row: safe_int(row["VIEWS"]), reverse=True)
        by_vpd = sorted(channel_rows, key=lambda row: float(row["VIEWS_PER_DAY"]), reverse=True)
        views_rank = {row["VIDEO_ID"]: index + 1 for index, row in enumerate(by_views)}
        vpd_rank = {row["VIDEO_ID"]: index + 1 for index, row in enumerate(by_vpd)}
        for row in channel_rows:
            output.append({
                "SNAPSHOT_AT": snapshot_at, "VIDEO_ID": row["VIDEO_ID"], "CHANNEL_ID": row["CHANNEL_ID"],
                "CHANNEL_NAME": row["CHANNEL_NAME"], "TITLE": row["TITLE"], "PUBLISHED_AT": row["PUBLISHED_AT"],
                "VIEWS": row["VIEWS"], "LIKES": row["LIKES"], "COMMENTS": row["COMMENTS"],
                "CHANNEL_SUBSCRIBERS": row["CHANNEL_SUBSCRIBERS"],
                "RANK_BY_VIEWS": views_rank[row["VIDEO_ID"]],
                "RANK_BY_VIEWS_PER_DAY": vpd_rank[row["VIDEO_ID"]], "VIDEO_URL": row["VIDEO_URL"],
            })
    return output


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _growth_rows(history: list[dict[str, Any]], current: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in history:
        grouped[str(row["VIDEO_ID"])].append(row)
    output: list[dict[str, Any]] = []
    for row in current:
        previous = sorted(grouped.get(str(row["VIDEO_ID"]), []), key=lambda value: value["SNAPSHOT_AT"])
        common = {
            "SNAPSHOT_AT": row["SNAPSHOT_AT"], "VIDEO_ID": row["VIDEO_ID"], "CHANNEL_ID": row["CHANNEL_ID"],
            "CHANNEL_NAME": row["CHANNEL_NAME"], "TITLE": row["TITLE"], "CURRENT_VIEWS": row["VIEWS"],
            "CURRENT_LIKES": row["LIKES"], "CURRENT_COMMENTS": row["COMMENTS"],
        }
        if not previous:
            output.append({**common, **{key: "" for key in GROWTH_FIELDS if key not in common}})
            continue
        last = previous[-1]
        days = max((parse_utc(row["SNAPSHOT_AT"]) - parse_utc(last["SNAPSHOT_AT"])).total_seconds() / 86400, 0)
        new_views = safe_int(row["VIEWS"]) - safe_int(last["VIEWS"])
        output.append({
            **common, "NEW_VIEWS": new_views,
            "NEW_VIEWS_7D": new_views if abs(days - 7) <= 1 else "",
            "NEW_VIEWS_30D": new_views if abs(days - 30) <= 1 else "",
            "VIEW_GROWTH_RATE": round(new_views / safe_int(last["VIEWS"]), 4) if safe_int(last["VIEWS"]) else 0,
            "DAILY_VIEW_VELOCITY": round(new_views / days, 4) if days else 0,
            "RANK_CHANGE": safe_int(last["RANK_BY_VIEWS"]) - safe_int(row["RANK_BY_VIEWS"]),
            "GROWTH_PERIOD_DAYS": round(days, 4),
        })
    return output


def _write_legacy(
    output: Path, channels: list[dict[str, Any]], videos: list[dict[str, Any]], anchor: datetime,
    warnings: list[str], api_request_count: int, raw_channels: list[dict[str, Any]],
) -> list[Path]:
    output.mkdir(parents=True, exist_ok=True)
    paths = [output / "channels.csv", output / "videos.csv"]
    _legacy_csv(paths[0], CHANNEL_FIELDS, channels)
    _legacy_csv(paths[1], VIDEO_FIELDS, [_public_row(row) for row in videos])
    status = output / "status"
    collection_status = [
        {"CHANNEL_ID": row["CHANNEL_ID"], "CHANNEL_NAME": "", "STATUS": "RESOLVED"}
        for row in channels
    ]
    collection_status.extend(
        {"CHANNEL_ID": row["CHANNEL_ID"], "CHANNEL_NAME": row["CHANNEL_NAME"], "STATUS": "COLLECTED"}
        for row in channels
    )
    _legacy_csv(status / "collection_status.csv", ["CHANNEL_ID", "CHANNEL_NAME", "STATUS"], collection_status)
    thumbnail_status = [{
        "VIDEO_ID": row["VIDEO_ID"], "THUMBNAIL_FILENAME": row["THUMBNAIL_FILENAME"],
        "STATUS": row["THUMBNAIL_STATUS"], "SELECTION_REASON": row["THUMBNAIL_SELECTION_REASON"],
    } for row in videos if row["THUMBNAIL_SELECTION_REASON"]]
    thumbnail_fields = list(thumbnail_status[0]) if thumbnail_status else ["VIDEO_ID", "STATUS"]
    _legacy_csv(status / "thumbnail_status.csv", thumbnail_fields, thumbnail_status)
    transcript_status = [{
        "VIDEO_ID": row["VIDEO_ID"], "TRANSCRIPT_FILENAME": row["TRANSCRIPT_FILENAME"],
        "STATUS": row["TRANSCRIPT_STATUS"], "SELECTION_REASON": row["TRANSCRIPT_SELECTION_REASON"],
    } for row in videos if row["TRANSCRIPT_SELECTION_REASON"]]
    transcript_fields = list(transcript_status[0]) if transcript_status else ["VIDEO_ID", "STATUS"]
    _legacy_csv(status / "transcript_status.csv", transcript_fields, transcript_status)
    channel_errors = [
        {"timestamp": anchor.isoformat(timespec="seconds"), "channel_id": "", "video_id": "",
         "stage": "collection", "error_type": "CollectionPartial", "retryable": False,
         "message": warning, "channel_name": ""}
        for warning in warnings
    ]
    _legacy_json(status / "channel_errors.json", channel_errors)
    _legacy_json(status / "run_summary.json", {
        "collected_at": anchor.isoformat(timespec="seconds"), "channel_count": len(channels),
        "video_count": len(videos), "channel_error_count": len(warnings),
        "api_request_count": api_request_count,
    })
    manifest = output / "dataset_manifest.md"
    atomic_write_native_text(manifest, "\n".join([
        "# Dataset Manifest: competitor_dataset", "",
        f"- Collected at: {anchor.isoformat(timespec='seconds')}",
        f"- Channel count: {len(channels)}", f"- Video count: {len(videos)}",
        f"- Transcript candidates: {len(transcript_status)}",
        f"- API request count: {api_request_count}", f"- Channel error count: {len(warnings)}",
        "", "## Measurement notes", "",
        "- Public competitor metrics are proxies, not YouTube Studio CTR or retention.",
        "- Transcript retrieval is best-effort and may be unavailable for some videos.", "",
    ]))
    snapshots = output / "snapshots"
    history_path = snapshots / "snapshot_history.csv"
    prior = _read_csv(history_path)
    current = _snapshot_rows(videos, anchor.isoformat(timespec="seconds"))
    growth = _growth_rows(prior, current)
    snapshot_path = snapshots / f"snapshot_{anchor.strftime('%Y%m%dT%H%M%SZ')}.csv"
    _legacy_csv(snapshot_path, SNAPSHOT_FIELDS, current)
    _legacy_csv(history_path, SNAPSHOT_FIELDS, [*prior, *current])
    _legacy_csv(snapshots / "growth.csv", GROWTH_FIELDS, growth)
    checkpoint_dir = output / "checkpoints"
    _legacy_csv(checkpoint_dir / "channels.partial.csv", CHANNEL_FIELDS, channels)
    partial_videos = []
    for row in videos:
        partial = _public_row(row)
        for field in (
            "RECENT_MEDIAN_VIEWS", "RECENT_MEDIAN_VIEWS_PER_DAY", "OUTLIER_SCORE",
            "VELOCITY_OUTLIER_SCORE", "OPPORTUNITY_SCORE", "THUMBNAIL_FILENAME",
            "THUMBNAIL_SELECTION_REASON", "THUMBNAIL_STATUS", "TRANSCRIPT_FILENAME",
            "TRANSCRIPT_SELECTION_REASON", "TRANSCRIPT_STATUS",
        ):
            partial[field] = ""
        partial_videos.append(partial)
    _legacy_csv(checkpoint_dir / "videos.partial.csv", VIDEO_FIELDS, partial_videos)
    checkpoint_paths: list[Path] = []
    raw_by_id = {str(channel.get("id", "")): channel for channel in raw_channels}
    for channel in channels:
        channel_id = str(channel["CHANNEL_ID"])
        normalized_videos = [
            partial for partial in partial_videos if partial["CHANNEL_ID"] == channel_id
        ]
        raw_videos = [
            row["_RAW"] for row in videos if row["CHANNEL_ID"] == channel_id
        ]
        checkpoint_path = checkpoint_dir / f"{_slugify(str(channel['CHANNEL_NAME']))}_{channel_id}.json"
        _legacy_json(checkpoint_path, {
            "collected_at": anchor.isoformat(timespec="seconds"),
            "channel": raw_by_id[channel_id],
            "raw_videos": raw_videos,
            "normalized_channel": channel,
            "normalized_videos": normalized_videos,
        })
        checkpoint_paths.append(checkpoint_path)
    paths.extend([
        status / "collection_status.csv", status / "thumbnail_status.csv",
        status / "transcript_status.csv", status / "channel_errors.json",
        status / "run_summary.json", manifest, snapshot_path, history_path, snapshots / "growth.csv",
        checkpoint_dir / "channels.partial.csv", checkpoint_dir / "videos.partial.csv",
        *checkpoint_paths,
    ])
    return paths


def _materialize_assets(
    output: Path,
    rows: list[dict[str, Any]],
    options: DatasetOptions,
    thumbnail_fetcher: ThumbnailFetcher | None,
    transcript_fetcher: TranscriptFetcher | None,
    anchor: datetime,
    legacy_output: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    thumbnails: list[dict[str, Any]] = []
    transcripts: list[dict[str, Any]] = []
    thumb_selected = select_thumbnails(rows) if options.download_thumbnails else {}
    transcript_selected = select_transcripts(rows) if (options.download_transcripts or legacy_output) else {}
    for row in rows:
        video_id = str(row["VIDEO_ID"])
        thumb_id = deterministic_id("thumbnail", video_id)
        reasons = thumb_selected.get(video_id, set())
        source_url = str(row["THUMBNAIL_URL"])
        if legacy_output and not reasons:
            row["THUMBNAIL_STATUS"] = ""
        elif legacy_output and not thumbnail_fetcher:
            row["THUMBNAIL_FILENAME"] = f"{_slugify(str(row['CHANNEL_NAME']))}_{video_id}.jpg"
            row["THUMBNAIL_SELECTION_REASON"] = " | ".join(sorted(reasons))
            row["THUMBNAIL_STATUS"] = "FAILED"
        else:
            if reasons and thumbnail_fetcher:
                try:
                    data, location, status = thumbnail_fetcher(source_url), f"thumbnails/{video_id}.jpg", "DOWNLOADED"
                except Exception:
                    data, location, status = (
                        (source_url + "\n").encode("utf-8"),
                        f"thumbnails/{video_id}.url",
                        "FAILED_REFERENCE_ONLY",
                    )
            else:
                data, location = (source_url + "\n").encode("utf-8"), f"thumbnails/{video_id}.url"
                status = "REFERENCE_ONLY" if reasons else "NOT_SELECTED"
            atomic_write_bytes(output / location, data)
            row["THUMBNAIL_FILENAME"] = Path(location).name
            row["THUMBNAIL_SELECTION_REASON"] = " | ".join(sorted(reasons))
            row["THUMBNAIL_STATUS"] = status
            thumbnails.append({
                "schema_name": "thumbnail_reference", "schema_version": "1.0.0", "created_at": to_utc_iso(anchor),
                "thumbnail_reference_id": thumb_id, "video_id": video_id, "storage_location": location,
                "source_url": source_url, "width": row["_THUMBNAIL_WIDTH"], "height": row["_THUMBNAIL_HEIGHT"],
                "checksum": sha256_bytes(data), "collected_at": to_utc_iso(anchor),
            })
        reasons_t = transcript_selected.get(video_id, set())
        row["TRANSCRIPT_SELECTION_REASON"] = " | ".join(sorted(reasons_t))
        if legacy_output and reasons_t and not options.download_transcripts:
            row["TRANSCRIPT_FILENAME"] = f"{_slugify(str(row['CHANNEL_NAME']))}_{video_id}.txt"
            row["TRANSCRIPT_STATUS"] = "NOT_REQUESTED"
        elif reasons_t and transcript_fetcher:
            try:
                text, source, language, timestamped = transcript_fetcher(video_id)
                location_t = f"transcripts/{video_id}.txt"
                atomic_write_text(output / location_t, text)
                row["TRANSCRIPT_FILENAME"], row["TRANSCRIPT_STATUS"] = Path(location_t).name, "DOWNLOADED"
                transcripts.append({
                    "schema_name": "transcript_reference", "schema_version": "1.0.0", "created_at": to_utc_iso(anchor),
                    "transcript_reference_id": deterministic_id("transcript", video_id), "video_id": video_id,
                    "storage_location": location_t, "transcript_source": source, "language": language,
                    "collected_at": to_utc_iso(anchor), "timestamped": timestamped,
                    "checksum": sha256_file(output / location_t), "word_count": len(text.split()),
                })
            except Exception:
                row["TRANSCRIPT_STATUS"] = "FAILED"
        else:
            row["TRANSCRIPT_STATUS"] = "NOT_REQUESTED" if not reasons_t else "UNAVAILABLE"
    return thumbnails, transcripts


def _canonical(
    client: ApiClient,
    output: Path,
    channel_rows: list[dict[str, Any]],
    video_rows: list[dict[str, Any]],
    thumbnails: list[dict[str, Any]],
    transcripts: list[dict[str, Any]],
    options: DatasetOptions,
    anchor: datetime,
    collection_warnings: list[str],
) -> list[Path]:
    output.mkdir(parents=True, exist_ok=True)
    created = to_utc_iso(anchor)
    run_id = deterministic_id("run_dataset", created, *(row["CHANNEL_ID"] for row in channel_rows))
    registry = SchemaRegistry.from_repository()
    transcript_by_video = {item["video_id"]: item["transcript_reference_id"] for item in transcripts}
    thumbnail_by_video = {item["video_id"]: item["thumbnail_reference_id"] for item in thumbnails}
    competitor_ids = {
        row["CHANNEL_ID"]: deterministic_id("competitor", row["CHANNEL_ID"]) for row in channel_rows
    }
    channel_records = [{
        "schema_name": "competitor_channel_record", "schema_version": "1.0.0", "created_at": created,
        "competitor_id": competitor_ids[row["CHANNEL_ID"]], "youtube_channel_id": row["CHANNEL_ID"],
        "channel_name": row["CHANNEL_NAME"], "channel_url": row["CHANNEL_URL"], "collected_at": created,
        "subscriber_count": row["SUBSCRIBERS"] if row["SUBSCRIBERS"] != "" else None,
        "hidden_subscriber_count": row["HIDDEN_SUBSCRIBERS"] == "true",
        "total_video_count": row["VIDEO_COUNT"], "research_run_id": run_id,
        "legacy_extra_fields": {"competitor_group": row["COMPETITOR_GROUP"], "notes": row["NOTES"]},
    } for row in channel_rows]
    baselines: list[dict[str, Any]] = []
    for channel in channel_rows:
        group = [row for row in video_rows if row["CHANNEL_ID"] == channel["CHANNEL_ID"]]
        if not group:
            continue
        ids = [row["VIDEO_ID"] for row in group]
        durations = [row["DURATION_SECONDS"] for row in group]
        baselines.append({
            "schema_name": "channel_baseline", "schema_version": "1.0.0", "created_at": created,
            "baseline_id": deterministic_id("baseline", channel["CHANNEL_ID"], *ids),
            "youtube_channel_id": channel["CHANNEL_ID"], "target_video_id": ids[0],
            "format_rule": "recent_longform_excluding_shorts_livestreams",
            "duration_band": {"min_seconds": min(durations), "max_seconds": max(durations)},
            "baseline_video_ids": ids, "baseline_video_count": len(ids),
            "median_views": channel["MEDIAN_LONGFORM_VIEWS"], "computed_at": created,
            "metric_method_version": "1.1.2", "confidence_level": "HIGH" if len(ids) >= 10 else "MEDIUM" if len(ids) >= 5 else "LOW",
            "research_run_id": run_id,
        })
    video_records = []
    for row in video_rows:
        record = {
            "schema_name": "competitor_video_record", "schema_version": "1.0.0", "created_at": created,
            "competitor_video_record_id": deterministic_id("competitor_video", row["VIDEO_ID"]),
            "video_id": row["VIDEO_ID"], "youtube_channel_id": row["CHANNEL_ID"], "title": row["TITLE"],
            "published_at": to_utc_iso(parse_utc(row["PUBLISHED_AT"])), "duration_seconds": row["DURATION_SECONDS"],
            "public_metrics": {
                "views": row["VIEWS"], "likes": row["LIKES"], "comments": row["COMMENTS"],
                "subscriber_count": row["CHANNEL_SUBSCRIBERS"] if row["CHANNEL_SUBSCRIBERS"] != "" else None,
                "age_days": row["AGE_DAYS"], "views_per_day": row["VIEWS_PER_DAY"],
            },
            "thumbnail_reference": thumbnail_by_video[row["VIDEO_ID"]], "collected_at": created,
            "raw_fields": {
                "caption_available": row["CAPTION_AVAILABLE"], "description": row["DESCRIPTION"],
                "recent_median_views": row["RECENT_MEDIAN_VIEWS"],
                "outlier_score": row["OUTLIER_SCORE"], "opportunity_score": row["OPPORTUNITY_SCORE"],
            },
            "human_annotations": {key.lower(): row[key] for key in (
                "TOPIC", "HISTORICAL_EVENT", "TITLE_PATTERN", "THUMBNAIL_TEXT",
                "THUMBNAIL_CONCEPT", "OPENING_TYPE", "VIDEO_FORMAT", "NOTES",
            )},
            "ai_annotations": {}, "competitor_id": competitor_ids[row["CHANNEL_ID"]],
            "research_run_id": run_id, "description": row["DESCRIPTION"],
        }
        if row["VIDEO_ID"] in transcript_by_video:
            record["transcript_reference"] = transcript_by_video[row["VIDEO_ID"]]
        video_records.append(record)
    for name, records in (
        ("competitor_channel_record", channel_records), ("competitor_video_record", video_records),
        ("channel_baseline", baselines), ("thumbnail_reference", thumbnails),
        ("transcript_reference", transcripts),
    ):
        for record in records:
            record["research_run_id"] = run_id
            validate_instance(registry, name, record)
    paths: list[Path] = []
    for name, records in (
        ("competitor_channels.json", channel_records), ("competitor_videos.json", video_records),
        ("channel_baselines.json", baselines), ("thumbnail_references.json", thumbnails),
        ("transcript_references.json", transcripts),
    ):
        path = output / name
        atomic_write_json(path, records)
        paths.append(path)
    artifacts = [
        artifact_entry(
            artifact_id=f"artifact_{path.stem}", artifact_type=path.stem, storage_location=path.name,
            checksum=sha256_file(path), created_at=created,
            producer="research_system.competitor_research.dataset",
        ) for path in paths
    ]
    by_stem = {path.stem: artifact for path, artifact in zip(paths, artifacts)}
    missing_data = list(collection_warnings)
    for row in video_rows:
        if row["TRANSCRIPT_STATUS"] in {"UNAVAILABLE", "FAILED"}:
            missing_data.append(f"transcript:{row['VIDEO_ID']}:{row['TRANSCRIPT_STATUS']}")
        if str(row["THUMBNAIL_STATUS"]).startswith("FAILED"):
            missing_data.append(f"thumbnail:{row['VIDEO_ID']}:{row['THUMBNAIL_STATUS']}")
    manifest = {
        "schema_name": "competitor_dataset_manifest", "schema_version": "1.0.0", "created_at": created,
        "competitor_dataset_id": deterministic_id("competitor_dataset", run_id),
        "channel_id": options.operator_channel_id, "research_run_id": run_id, "collected_at": created,
        "channel_records": [by_stem["competitor_channels"]],
        "video_records": [by_stem["competitor_videos"]],
        "thumbnail_references": [by_stem["thumbnail_references"]],
        "transcript_references": [by_stem["transcript_references"]],
        "dataset_version": "1.1.2",
        "collection_policy": {
            "long_form_definition": f"duration >= {options.min_duration_seconds} seconds",
            "shorts_exclusion": "Exclude videos below the configured long-form duration.",
            "livestream_exclusion": "Exclude live, upcoming, and archived live broadcasts.",
            "date_range_start": options.date_range_start or to_utc_iso(anchor - timedelta(days=3650)),
            "date_range_end": created, "snapshot_policy": "One immutable collection snapshot per run.",
            "source_restrictions": ["YouTube public Data API fields only"],
        },
        "exclusion_policy": {"rules": ["short_form", "livestream", "upcoming", "unavailable"]},
        "missing_data": missing_data,
        "public_data_only_disclaimer": "Contains public YouTube data only; private analytics are unavailable.",
        "legacy_extra_fields": {
            "tool_version": f"research-system/{__version__}",
            "schema_versions": {
                "competitor_channel_record": "1.0.0", "competitor_video_record": "1.0.0",
                "channel_baseline": "1.0.0", "thumbnail_reference": "1.0.0",
                "transcript_reference": "1.0.0",
            },
            "collection_limit_per_channel": options.videos_per_channel,
            "warnings": missing_data,
        },
    }
    validate_instance(registry, "competitor_dataset_manifest", manifest)
    dataset_manifest_path = output / "competitor_dataset_manifest.json"
    atomic_write_json(dataset_manifest_path, manifest)
    paths.append(dataset_manifest_path)

    probe_paths: list[str] = []
    for channel in channel_rows:
        target = next((row for row in video_rows if row["CHANNEL_ID"] == channel["CHANNEL_ID"]), None)
        if target:
            probe_dir = output / "video_probes" / target["VIDEO_ID"]
            try:
                run_video_probe(client, VideoProbeOptions(video_id=target["VIDEO_ID"], recent=min(options.videos_per_channel, 50)), probe_dir, anchor=anchor)
                probe_paths.append(str(probe_dir.relative_to(output)).replace("\\", "/"))
            except Exception as exc:
                missing_data.append(
                    f"video_probe:{target['VIDEO_ID']}:{type(exc).__name__}:{exc}"
                )
    validate_instance(registry, "competitor_dataset_manifest", manifest)
    atomic_write_json(dataset_manifest_path, manifest)
    run_artifacts = [
        artifact_entry(
            artifact_id=f"artifact_{path.stem}", artifact_type=path.stem, storage_location=path.name,
            checksum=sha256_file(path), created_at=created,
            producer="research_system.competitor_research.dataset",
        ) for path in paths
    ]
    research_manifest = build_research_run_manifest(
        created_at=created, research_run_id=run_id, channel_id=options.operator_channel_id,
        domain_profile=options.domain_profile or {"domain_profile_id": "general_default", "domain_profile_version": "1.0.0", "domain_type": "general", "profile_location": "domain_profiles/general_default/domain_profile.json"},
        run_type="DATASET_BUILD", started_at=created, completed_at=created, workflow_version="1.0.0",
        input_parameters={"videos_per_channel": options.videos_per_channel, "min_duration_seconds": options.min_duration_seconds},
        source_queries=[], output_artifacts=run_artifacts, run_status="PARTIAL" if missing_data else "COMPLETED", deterministic_anchor_time=created,
        tool_version=f"research-system/{__version__}", schema_versions={
            "competitor_dataset_manifest": "1.0.0", "competitor_channel_record": "1.0.0",
            "competitor_video_record": "1.0.0", "channel_baseline": "1.0.0",
            "thumbnail_reference": "1.0.0", "transcript_reference": "1.0.0",
        },
        warnings=missing_data, cache_policy={"mode": "READ_WRITE"},
        source_lineage=[{"source_id": f"youtube_channel_{row['CHANNEL_ID']}", "source_type": "youtube_data_api", "observed_at": created} for row in channel_rows],
        source_module="Competitor Research", error_summary=None,
    )
    validate_instance(registry, "research_run_manifest", research_manifest)
    run_path = output / "research_run_manifest.json"
    atomic_write_json(run_path, research_manifest)
    paths.append(run_path)
    atomic_write_json(output / "integration_services.json", {
        "video_probe": probe_paths, "topic_scan_input_bridge": "topic-scan CSV channel references accepted by CLI",
    })
    paths.append(output / "integration_services.json")
    return paths


def _write_failed_manifest(
    output: Path, options: DatasetOptions, anchor: datetime, warnings: list[str]
) -> Path:
    output.mkdir(parents=True, exist_ok=True)
    created = to_utc_iso(anchor)
    run_id = deterministic_id(
        "run_dataset", created, *(request.value for request in options.channels)
    )
    manifest = build_research_run_manifest(
        created_at=created, research_run_id=run_id, channel_id=options.operator_channel_id,
        domain_profile=options.domain_profile or {"domain_profile_id": "general_default", "domain_profile_version": "1.0.0", "domain_type": "general", "profile_location": "domain_profiles/general_default/domain_profile.json"},
        run_type="DATASET_BUILD", started_at=created, completed_at=created, workflow_version="1.0.0",
        input_parameters={"videos_per_channel": options.videos_per_channel, "min_duration_seconds": options.min_duration_seconds},
        source_queries=[], output_artifacts=[], run_status="FAILED", deterministic_anchor_time=created,
        tool_version=f"research-system/{__version__}", schema_versions={
            "competitor_dataset_manifest": "1.0.0", "competitor_channel_record": "1.0.0",
            "competitor_video_record": "1.0.0", "channel_baseline": "1.0.0",
            "thumbnail_reference": "1.0.0", "transcript_reference": "1.0.0",
        },
        warnings=warnings, cache_policy={"mode": "READ_WRITE"}, source_lineage=[],
        source_module="Competitor Research",
        error_summary={"error_type": "CollectionFailed", "message": "No usable channel/video data was collected."},
    )
    registry = SchemaRegistry.from_repository()
    validate_instance(registry, "research_run_manifest", manifest)
    path = output / "research_run_manifest.json"
    atomic_write_json(path, manifest)
    return path


def run_dataset_build(
    client: ApiClient,
    options: DatasetOptions,
    output_dir: Path | str,
    *,
    anchor: datetime | None = None,
    legacy_output: bool = False,
    thumbnail_fetcher: ThumbnailFetcher | None = None,
    transcript_fetcher: TranscriptFetcher | None = None,
) -> list[Path]:
    options.validate()
    output = Path(output_dir)
    metered_client = _MeteredClient(client)
    checkpoint = output / "cache" / "checkpoint.json"
    resume_identity = deterministic_id(
        "dataset_resume", __version__, options.operator_channel_id,
        *(request.value for request in options.channels),
        str(options.videos_per_channel), str(options.min_duration_seconds),
        str(options.max_duration_seconds), str(options.max_uploads_scanned_per_channel),
    )
    if options.resume and checkpoint.exists():
        state = json.loads(checkpoint.read_text(encoding="utf-8"))
        if state.get("resume_identity") != resume_identity:
            raise ValueError("Resume checkpoint does not match this tool version, target identity, or run parameters.")
        completed = [output / value for value in state.get("artifacts", [])]
        if state.get("status") == "COMPLETED" and all(path.exists() for path in completed):
            return completed
    anchor = (anchor or datetime.now(timezone.utc)).astimezone(timezone.utc)
    resolved: list[dict[str, Any]] = []
    seen: set[str] = set()
    collection_warnings: list[str] = []
    for request in options.channels:
        try:
            channel = _resolve_channel(metered_client, request)
        except Exception as exc:
            collection_warnings.append(
                f"channel_resolve:{request.value}:{type(exc).__name__}:{exc}"
            )
            continue
        if channel["id"] not in seen:
            seen.add(channel["id"])
            resolved.append(channel)
    channel_rows: list[dict[str, Any]] = []
    video_rows: list[dict[str, Any]] = []
    for channel in resolved:
        try:
            uploads = channel.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", "")
            if not uploads:
                raise RuntimeError("missing uploads playlist")
            raw_videos = _recent_longform(metered_client, uploads, options)
            normalized = [_video_row(item, channel, anchor) for item in raw_videos]
            if not normalized:
                raise RuntimeError("no eligible long-form videos")
            channel_rows.append(_channel_row(channel, normalized, anchor))
            video_rows.extend(normalized)
        except Exception as exc:
            collection_warnings.append(
                f"channel_collect:{channel.get('id', 'unknown')}:{type(exc).__name__}:{exc}"
            )
    if not video_rows:
        if not legacy_output:
            _write_failed_manifest(output, options, anchor, collection_warnings)
        raise RuntimeError("No usable channel/video data was collected.")
    add_channel_baselines(video_rows, options.min_baseline_age_days)
    if legacy_output:
        legacy_collected_at = anchor.isoformat(timespec="seconds")
        for row in channel_rows:
            row["COLLECTED_AT"] = legacy_collected_at
        for row in video_rows:
            row["COLLECTED_AT"] = legacy_collected_at
    thumbnails, transcripts = _materialize_assets(
        output, video_rows, options, thumbnail_fetcher, transcript_fetcher, anchor, legacy_output
    )
    channel_rows.sort(key=lambda row: str(row["CHANNEL_NAME"]).lower())
    video_rows.sort(key=lambda row: (str(row["CHANNEL_NAME"]).lower(), str(row["PUBLISHED_AT"])), reverse=True)
    try:
        paths = (
            _write_legacy(
                output, channel_rows, video_rows, anchor, collection_warnings,
                metered_client.request_count, resolved,
            )
            if legacy_output
            else _canonical(
                metered_client, output, channel_rows, video_rows, thumbnails, transcripts,
                options, anchor, collection_warnings,
            )
        )
    except Exception as exc:
        if not legacy_output:
            _write_failed_manifest(
                output, options, anchor,
                [*collection_warnings, f"dataset_finalize:{type(exc).__name__}:{exc}"],
            )
        raise
    atomic_write_json(checkpoint, {
        "status": "COMPLETED", "completed_at": to_utc_iso(anchor),
        "resume_identity": resume_identity, "tool_version": __version__, "schema_version": "1.0.0",
        "artifacts": [str(path.relative_to(output)).replace("\\", "/") for path in paths],
    })
    return paths

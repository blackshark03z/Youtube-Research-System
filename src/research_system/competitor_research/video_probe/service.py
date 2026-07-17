from __future__ import annotations

import csv
import io
import json
import re
import statistics
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from ...shared.identity.ids import deterministic_id
from ...shared.manifests import artifact_entry, build_research_run_manifest
from ...shared.parsing.common import legacy_duration_to_seconds, legacy_format_duration, safe_int
from ...shared.schemas import SchemaRegistry
from ...shared.storage.atomic import atomic_write_bytes, atomic_write_json, atomic_write_native_text, atomic_write_text, sha256_file
from ...shared.time.utc import parse_utc, to_utc_iso
from ...shared.validation.policies import validate_instance
from ...version import __version__


class ApiClient(Protocol):
    def get(self, resource: str, **params: Any) -> dict[str, Any]: ...


@dataclass(frozen=True)
class VideoProbeOptions:
    query: str | None = None
    video_id: str | None = None
    recent: int = 12

    def __post_init__(self) -> None:
        if bool(self.query) == bool(self.video_id):
            raise ValueError("exactly one of query or video_id is required")


def extract_video_id(value: str) -> str:
    value = value.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", value):
        return value
    parsed = urllib.parse.urlparse(value)
    host = parsed.netloc.lower()
    path = parsed.path.strip("/")
    if "youtu.be" in host and path:
        return path.split("/")[0]
    if "youtube.com" in host or "youtube-nocookie.com" in host:
        query = urllib.parse.parse_qs(parsed.query)
        if query.get("v"):
            return query["v"][0]
        parts = path.split("/")
        if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live"}:
            return parts[1]
    raise ValueError(f"Không nhận diện được video ID từ: {value}")


def _slugify(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_").lower()
    return value[:60] or "channel"


def _find_video(client: ApiClient, query: str) -> tuple[str, list[dict[str, Any]]]:
    payload = client.get("search", part="snippet", q=query, type="video", maxResults=5, order="relevance")
    items = payload.get("items", [])
    if not items:
        raise RuntimeError("Không tìm thấy video phù hợp với query.")
    return items[0]["id"]["videoId"], items


def _one(client: ApiClient, resource: str, item_id: str) -> dict[str, Any]:
    payload = client.get(resource, part="snippet,contentDetails,statistics", id=item_id, maxResults=1)
    items = payload.get("items", [])
    if not items:
        noun = "video" if resource == "videos" else "channel"
        raise RuntimeError(f"Không tìm thấy {noun} ID {item_id}.")
    return items[0]


def _recent_ids(client: ApiClient, playlist_id: str, count: int) -> list[str]:
    payload = client.get("playlistItems", part="snippet,contentDetails", playlistId=playlist_id, maxResults=min(max(count, 1), 50))
    output: list[str] = []
    for item in payload.get("items", []):
        video_id = item.get("contentDetails", {}).get("videoId") or item.get("snippet", {}).get("resourceId", {}).get("videoId")
        if video_id:
            output.append(video_id)
    return output[:count]


def _videos(client: ApiClient, ids: list[str]) -> list[dict[str, Any]]:
    if not ids:
        return []
    payload = client.get("videos", part="snippet,contentDetails,statistics", id=",".join(ids), maxResults=len(ids))
    by_id = {item["id"]: item for item in payload.get("items", [])}
    return [by_id[item_id] for item_id in ids if item_id in by_id]


def _normalize(item: dict[str, Any], anchor: datetime) -> dict[str, Any]:
    snippet = item.get("snippet", {})
    stats = item.get("statistics", {})
    published_at = snippet.get("publishedAt", "")
    published_dt = parse_utc(published_at) if published_at else anchor
    age_hours = max((anchor - published_dt).total_seconds() / 3600, 0.0)
    duration_seconds = legacy_duration_to_seconds(item.get("contentDetails", {}).get("duration", ""))
    views = safe_int(stats.get("viewCount"))
    return {
        "video_id": item.get("id", ""), "title": snippet.get("title", ""), "published_at": published_at,
        "age_hours": round(age_hours, 2), "age_days": round(age_hours / 24, 2),
        "duration": legacy_format_duration(duration_seconds), "duration_seconds": duration_seconds,
        "views": views, "views_per_day": round(views / max(age_hours / 24, 1 / 24), 2),
        "likes": safe_int(stats.get("likeCount")), "comments": safe_int(stats.get("commentCount")),
        "url": f"https://www.youtube.com/watch?v={item.get('id', '')}",
    }


def collect_probe(client: ApiClient, options: VideoProbeOptions, anchor: datetime) -> dict[str, Any]:
    search_items: list[dict[str, Any]] = []
    if options.query:
        video_id, search_items = _find_video(client, options.query)
    else:
        video_id = extract_video_id(options.video_id or "")
    target_raw = _one(client, "videos", video_id)
    channel_id = target_raw.get("snippet", {}).get("channelId", "")
    channel_raw = _one(client, "channels", channel_id)
    uploads_id = channel_raw.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", "")
    if not uploads_id:
        raise RuntimeError("Không lấy được uploads playlist của channel.")
    recent_ids = _recent_ids(client, uploads_id, options.recent)
    recent_raw = _videos(client, recent_ids)
    target = _normalize(target_raw, anchor)
    recent = [_normalize(item, anchor) for item in recent_raw]
    baseline_rows = [row for row in recent if row["video_id"] != target["video_id"]]
    baseline_views = [row["views"] for row in baseline_rows if row["views"] >= 0]
    median_views = statistics.median(baseline_views) if baseline_views else 0
    outlier = round(target["views"] / median_views, 2) if median_views > 0 else None
    channel_snippet = channel_raw.get("snippet", {})
    channel_stats = channel_raw.get("statistics", {})
    hidden = bool(channel_stats.get("hiddenSubscriberCount", False))
    subscribers = None if hidden else safe_int(channel_stats.get("subscriberCount"))
    return {
        "collected_at": anchor.isoformat(), "target_video": target,
        "channel": {"channel_id": channel_id, "title": channel_snippet.get("title", ""), "published_at": channel_snippet.get("publishedAt", ""), "subscriber_count": subscribers, "hidden_subscriber_count": hidden, "total_views": safe_int(channel_stats.get("viewCount")), "video_count": safe_int(channel_stats.get("videoCount")), "uploads_playlist_id": uploads_id, "url": f"https://www.youtube.com/channel/{channel_id}"},
        "baseline": {"recent_count_requested": options.recent, "recent_count_received": len(recent), "median_views_excluding_target": median_views, "target_outlier_score": outlier},
        "recent_videos": recent, "_baseline_rows": baseline_rows, "_raw_target_stats": target_raw.get("statistics", {}), "_search_items": search_items,
    }


def _public_summary(summary: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in summary.items() if not key.startswith("_")}


def write_legacy_outputs(summary: dict[str, Any], output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    public = _public_summary(summary)
    prefix = _slugify(public["channel"]["title"])
    json_path = output_dir / f"{prefix}_probe.json"
    csv_path = output_dir / f"{prefix}_recent_videos.csv"
    text_path = output_dir / f"{prefix}_summary.txt"
    atomic_write_native_text(json_path, json.dumps(public, ensure_ascii=False, indent=2))
    fields = ["video_id", "title", "published_at", "age_hours", "age_days", "duration", "duration_seconds", "views", "views_per_day", "likes", "comments", "url"]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    writer.writerows(public["recent_videos"])
    atomic_write_bytes(csv_path, buffer.getvalue().encode("utf-8-sig"))
    target = public["target_video"]
    hidden = public["channel"]["hidden_subscriber_count"]
    subscriber_text = "Ẩn" if hidden else f"{public['channel']['subscriber_count']:,}"
    score = public["baseline"]["target_outlier_score"]
    outlier_text = "N/A" if score is None else f"{score:.2f}x"
    text = "\n".join([
        f"TARGET VIDEO: {target['title']}", f"VIDEO ID: {target['video_id']}", f"VIDEO URL: {target['url']}",
        f"VIEWS: {target['views']:,}", f"PUBLISHED: {target['published_at']}", f"AGE DAYS: {target['age_days']}", f"DURATION: {target['duration']}", "",
        f"CHANNEL: {public['channel']['title']}", f"CHANNEL ID: {public['channel']['channel_id']}", f"SUBSCRIBERS: {subscriber_text}", f"CHANNEL VIDEO COUNT: {public['channel']['video_count']:,}", "",
        f"RECENT VIDEOS RECEIVED: {len(public['recent_videos'])}", f"MEDIAN RECENT VIEWS EXCLUDING TARGET: {public['baseline']['median_views_excluding_target']:,.1f}", f"TARGET OUTLIER SCORE: {outlier_text}", "",
        f"JSON: {json_path}", f"CSV: {csv_path}",
    ])
    atomic_write_native_text(text_path, text)
    return [json_path, csv_path, text_path]


def write_canonical_outputs(summary: dict[str, Any], options: VideoProbeOptions, output_dir: Path, anchor: datetime) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    created_at = to_utc_iso(anchor)
    target = summary["target_video"]
    channel = summary["channel"]
    run_id = deterministic_id("run_video_probe", created_at, target["video_id"])
    baseline_id = deterministic_id("baseline", channel["channel_id"], target["video_id"], *(row["video_id"] for row in summary["_baseline_rows"]))
    count = len(summary["_baseline_rows"])
    confidence = "NONE" if count == 0 else "LOW" if count < 5 else "MEDIUM" if count < 10 else "HIGH"
    warnings = [] if count else ["No baseline videos were available; outlier score is unavailable."]
    baseline_payload: dict[str, Any] | None = None
    if count:
        durations = [row["duration_seconds"] for row in summary["_baseline_rows"]]
        baseline_payload = {
            "schema_name": "channel_baseline", "schema_version": "1.0.0", "created_at": created_at,
            "baseline_id": baseline_id, "youtube_channel_id": channel["channel_id"], "target_video_id": target["video_id"],
            "format_rule": "all_recent_uploads_excluding_target", "duration_band": {"min_seconds": min(durations), "max_seconds": max(durations)},
            "baseline_video_ids": [row["video_id"] for row in summary["_baseline_rows"]], "baseline_video_count": count,
            "median_views": summary["baseline"]["median_views_excluding_target"], "computed_at": created_at, "metric_method_version": "1.0.0",
            "confidence_level": confidence, "hidden_subscriber_count": channel["hidden_subscriber_count"], "research_run_id": run_id,
        }
    subscribers = channel["subscriber_count"]
    views_per_subscriber = target["views"] / subscribers if subscribers and subscribers > 0 else None
    probe = {
        "schema_name": "video_probe", "schema_version": "1.0.0", "created_at": created_at,
        "video_probe_id": deterministic_id("video_probe", run_id, target["video_id"]),
        "video_candidate_id": deterministic_id("video_candidate", target["video_id"]),
        "target_video": {"video_id": target["video_id"], "youtube_channel_id": channel["channel_id"], "title": target["title"]},
        "channel_baseline": baseline_id, "observed_metrics": {"views": target["views"], "views_per_day": target["views_per_day"], "age_days": target["age_days"], "likes": target["likes"], "comments": target["comments"], "subscriber_count": subscribers},
        "derived_metrics": {"median_recent_views": summary["baseline"]["median_views_excluding_target"], "baseline_video_count": count},
        "probe_status": "COMPLETE" if count else "INSUFFICIENT_BASELINE", "raw_target_metrics": {key: value for key, value in summary["_raw_target_stats"].items() if key in {"viewCount", "likeCount", "commentCount"}},
        "baseline_reference": baseline_id, "outlier_score": summary["baseline"]["target_outlier_score"], "views_per_day": target["views_per_day"], "views_per_subscriber": round(views_per_subscriber, 2) if views_per_subscriber is not None else None,
        "confidence": confidence, "warnings": warnings, "source_lineage": [{"source_id": f"youtube_video_{target['video_id']}", "source_type": "youtube_data_api", "observed_at": created_at}],
        "research_run_id": run_id,
    }
    registry = SchemaRegistry.from_repository()
    if baseline_payload:
        validate_instance(registry, "channel_baseline", baseline_payload)
    validate_instance(registry, "video_probe", probe)
    baseline_path = output_dir / "channel_baseline.json"
    probe_path = output_dir / "video_probe.json"
    reference_path = output_dir / "competitor_reference.md"
    atomic_write_json(baseline_path, baseline_payload)
    atomic_write_json(probe_path, probe)
    atomic_write_text(reference_path, "\n".join([f"# {target['title']}", "", f"- Video: {target['url']}", f"- Channel: {channel['title']} ({channel['channel_id']})", f"- Views: {target['views']}", f"- Outlier score: {summary['baseline']['target_outlier_score'] if summary['baseline']['target_outlier_score'] is not None else 'N/A'}", f"- Baseline videos: {count}", ""]))
    artifact_paths = [baseline_path, probe_path, reference_path]
    artifacts = [artifact_entry(artifact_id=f"artifact_{path.stem}", artifact_type=path.stem, storage_location=path.name, checksum=sha256_file(path), created_at=created_at, producer="research_system.competitor_research.video_probe") for path in artifact_paths]
    manifest = build_research_run_manifest(
        created_at=created_at, research_run_id=run_id, channel_id=channel["channel_id"],
        domain_profile={"domain_profile_id": "general_default", "domain_profile_version": "1.0.0", "domain_type": "general", "profile_location": "domain_profiles/general_default/domain_profile.json"},
        run_type="VIDEO_PROBE", started_at=created_at, completed_at=created_at, workflow_version="1.0.0",
        input_parameters={"query": options.query, "video_id": options.video_id, "recent": options.recent}, source_queries=[options.query] if options.query else [],
        output_artifacts=artifacts, run_status="COMPLETED" if count else "PARTIAL", deterministic_anchor_time=created_at,
        tool_version=f"research-system/{__version__}", schema_versions={"channel_baseline": "1.0.0", "video_probe": "1.0.0"}, warnings=warnings,
        cache_policy={"mode": "DISABLED"}, source_lineage=[{"source_id": f"youtube_video_{target['video_id']}", "source_type": "youtube_data_api", "observed_at": created_at}], source_module="Competitor Research", video_id=target["video_id"], error_summary=None,
    )
    validate_instance(registry, "research_run_manifest", manifest)
    manifest_path = output_dir / "research_run_manifest.json"
    atomic_write_json(manifest_path, manifest)
    return [manifest_path, *artifact_paths]


def _write_failed_manifest(options: VideoProbeOptions, output_dir: Path, anchor: datetime, error: Exception) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    created_at = to_utc_iso(anchor)
    identity = options.video_id or options.query or "unknown"
    manifest = build_research_run_manifest(
        created_at=created_at, research_run_id=deterministic_id("run_video_probe", created_at, identity), channel_id="unknown_channel",
        domain_profile={"domain_profile_id": "general_default", "domain_profile_version": "1.0.0", "domain_type": "general", "profile_location": "domain_profiles/general_default/domain_profile.json"},
        run_type="VIDEO_PROBE", started_at=created_at, completed_at=created_at, workflow_version="1.0.0",
        input_parameters={"query": options.query, "video_id": options.video_id, "recent": options.recent}, source_queries=[options.query] if options.query else [],
        output_artifacts=[], run_status="FAILED", deterministic_anchor_time=created_at, tool_version=f"research-system/{__version__}",
        schema_versions={"channel_baseline": "1.0.0", "video_probe": "1.0.0"}, warnings=[], cache_policy={"mode": "DISABLED"},
        source_lineage=[], source_module="Competitor Research", error_summary={"error_type": type(error).__name__, "message": str(error)},
    )
    registry = SchemaRegistry.from_repository()
    validate_instance(registry, "research_run_manifest", manifest)
    path = output_dir / "research_run_manifest.json"
    atomic_write_json(path, manifest)
    return path


def run_video_probe(client: ApiClient, options: VideoProbeOptions, output_dir: Path | str, *, anchor: datetime | None = None, legacy_output: bool = False) -> list[Path]:
    anchor = (anchor or datetime.now(timezone.utc)).astimezone(timezone.utc)
    try:
        summary = collect_probe(client, options, anchor)
    except Exception as exc:
        if not legacy_output:
            _write_failed_manifest(options, Path(output_dir), anchor, exc)
        raise
    if legacy_output:
        paths = write_legacy_outputs(summary, Path(output_dir))
        print("\n" + paths[2].read_text(encoding="utf-8"))
        print(f"SUMMARY: {paths[2]}")
        return paths
    return write_canonical_outputs(summary, options, Path(output_dir), anchor)

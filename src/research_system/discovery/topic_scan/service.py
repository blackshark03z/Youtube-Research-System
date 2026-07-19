from __future__ import annotations

import csv
import io
import json
import math
import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol

from ...shared.identity.ids import deterministic_id, validate_stable_id
from ...shared.manifests import artifact_entry, build_research_run_manifest
from ...shared.parsing.common import legacy_duration_to_seconds, legacy_format_duration, safe_int
from ...shared.schemas import SchemaRegistry
from ...shared.storage.atomic import atomic_write_bytes, atomic_write_json, atomic_write_native_text, atomic_write_text, sha256_file
from ...shared.time.utc import parse_utc, to_utc_iso
from ...shared.validation.policies import validate_instance
from ...topic_decision.feasibility import default_long_form_feasibility
from ...version import __version__


class ApiClient(Protocol):
    def get(self, resource: str, **params: Any) -> dict[str, Any]: ...


@dataclass(frozen=True)
class TopicScanOptions:
    queries: tuple[str, ...]
    results: int = 8
    recent: int = 12
    published_days: int = 365
    min_duration: int = 300


def _chunks(values: list[str], size: int = 50) -> list[list[str]]:
    return [values[index:index + size] for index in range(0, len(values), size)]


def _batch_videos(client: ApiClient, video_ids: list[str]) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    for batch in _chunks(list(dict.fromkeys(video_ids))):
        payload = client.get(
            "videos",
            part="snippet,contentDetails,statistics",
            id=",".join(batch),
            maxResults=len(batch),
        )
        output.update({item["id"]: item for item in payload.get("items", [])})
    return output


def _batch_channels(client: ApiClient, channel_ids: list[str]) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}
    for batch in _chunks(list(dict.fromkeys(channel_ids))):
        payload = client.get(
            "channels",
            part="snippet,contentDetails,statistics",
            id=",".join(batch),
            maxResults=len(batch),
        )
        output.update({item["id"]: item for item in payload.get("items", [])})
    return output


def _recent_ids(client: ApiClient, playlist_id: str, count: int) -> list[str]:
    payload = client.get(
        "playlistItems",
        part="contentDetails",
        playlistId=playlist_id,
        maxResults=min(max(count, 1), 50),
    )
    return [
        item.get("contentDetails", {}).get("videoId", "")
        for item in payload.get("items", [])
        if item.get("contentDetails", {}).get("videoId")
    ][:count]


def _format(duration_seconds: int) -> str:
    return "SHORT" if duration_seconds < 180 else "LONG"


def collect_topic_rows(client: ApiClient, options: TopicScanOptions, anchor: datetime) -> list[dict[str, Any]]:
    published_after = (anchor - timedelta(days=max(options.published_days, 1))).isoformat().replace("+00:00", "Z")
    search_rows: list[dict[str, str]] = []
    for query in options.queries:
        payload = client.get(
            "search",
            part="snippet",
            q=query,
            type="video",
            order="relevance",
            maxResults=min(max(options.results, 1), 50),
            publishedAfter=published_after,
        )
        for rank, item in enumerate(payload.get("items", []), start=1):
            video_id = item.get("id", {}).get("videoId", "")
            if video_id:
                search_rows.append({"query": query, "search_rank": str(rank), "video_id": video_id})

    candidate_ids = list(dict.fromkeys(row["video_id"] for row in search_rows))
    candidate_videos = _batch_videos(client, candidate_ids)
    eligible_ids = [
        video_id
        for video_id in candidate_ids
        if video_id in candidate_videos
        and legacy_duration_to_seconds(candidate_videos[video_id].get("contentDetails", {}).get("duration", "")) >= options.min_duration
    ]
    channel_ids = [candidate_videos[video_id].get("snippet", {}).get("channelId", "") for video_id in eligible_ids]
    channel_ids = [channel_id for channel_id in channel_ids if channel_id]
    channels = _batch_channels(client, channel_ids)

    channel_recent_ids: dict[str, list[str]] = {}
    all_recent_ids: list[str] = []
    for channel_id in dict.fromkeys(channel_ids):
        uploads = channels.get(channel_id, {}).get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", "")
        ids = _recent_ids(client, uploads, options.recent) if uploads else []
        channel_recent_ids[channel_id] = ids
        all_recent_ids.extend(ids)
    recent_videos = _batch_videos(client, all_recent_ids)

    query_by_video: dict[str, list[tuple[str, str]]] = {}
    for row in search_rows:
        query_by_video.setdefault(row["video_id"], []).append((row["query"], row["search_rank"]))

    rows: list[dict[str, Any]] = []
    for video_id in eligible_ids:
        item = candidate_videos[video_id]
        snippet = item.get("snippet", {})
        stats = item.get("statistics", {})
        channel_id = snippet.get("channelId", "")
        channel_stats = channels.get(channel_id, {}).get("statistics", {})
        duration_seconds = legacy_duration_to_seconds(item.get("contentDetails", {}).get("duration", ""))
        published_at = snippet.get("publishedAt", "")
        age_days = max((anchor - parse_utc(published_at)).total_seconds() / 86400, 1 / 24)
        views = safe_int(stats.get("viewCount"))
        subscribers = None if channel_stats.get("hiddenSubscriberCount", False) else safe_int(channel_stats.get("subscriberCount"))

        baseline_ids: list[str] = []
        baseline_views: list[int] = []
        for recent_id in channel_recent_ids.get(channel_id, []):
            recent = recent_videos.get(recent_id)
            if recent_id == video_id or not recent:
                continue
            if _format(legacy_duration_to_seconds(recent.get("contentDetails", {}).get("duration", ""))) != _format(duration_seconds):
                continue
            baseline_ids.append(recent_id)
            baseline_views.append(safe_int(recent.get("statistics", {}).get("viewCount")))
        median_views = float(statistics.median(baseline_views)) if baseline_views else 0.0
        outlier_score = views / median_views if median_views > 0 else None
        views_per_day = views / age_days
        views_per_subscriber = views / subscribers if subscribers and subscribers > 0 else None

        score = 0.0
        if outlier_score is not None:
            score += min(math.log2(max(outlier_score, 1)) * 20, 60)
        score += min(math.log10(max(views_per_day, 1)) * 8, 30)
        if views_per_subscriber is not None:
            score += min(math.log2(max(views_per_subscriber, 1)) * 3, 10)
        hits = query_by_video.get(video_id, [])
        rows.append({
            "opportunity_score": round(score, 2),
            "outlier_score": round(outlier_score, 2) if outlier_score is not None else "",
            "views": views,
            "views_per_day": round(views_per_day, 2),
            "views_per_subscriber": round(views_per_subscriber, 2) if views_per_subscriber is not None else "",
            "median_recent_same_format": round(median_views, 2),
            "baseline_video_count": len(baseline_views),
            "video_id": video_id,
            "title": snippet.get("title", ""),
            "channel": snippet.get("channelTitle", ""),
            "channel_id": channel_id,
            "subscribers": subscribers if subscribers is not None else "",
            "channel_video_count": safe_int(channel_stats.get("videoCount")),
            "published_at": published_at,
            "age_days": round(age_days, 2),
            "duration": legacy_format_duration(duration_seconds),
            "duration_seconds": duration_seconds,
            "likes": safe_int(stats.get("likeCount")),
            "comments": safe_int(stats.get("commentCount")),
            "search_queries": " | ".join(hit[0] for hit in hits),
            "best_search_rank": min(int(hit[1]) for hit in hits),
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "_baseline_ids": baseline_ids,
        })
    rows.sort(key=lambda row: (row["opportunity_score"], row["outlier_score"] if row["outlier_score"] != "" else -1, row["views_per_day"]), reverse=True)
    return rows


def _public_row(row: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in row.items() if not key.startswith("_")}


def write_legacy_outputs(rows: list[dict[str, Any]], options: TopicScanOptions, output_dir: Path, anchor: datetime) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    public_rows = [_public_row(row) for row in rows]
    csv_path = output_dir / "topic_opportunities.csv"
    json_path = output_dir / "topic_opportunities.json"
    summary_path = output_dir / "top_opportunities.txt"
    buffer = io.StringIO(newline="")
    if public_rows:
        writer = csv.DictWriter(buffer, fieldnames=list(public_rows[0].keys()))
        writer.writeheader()
        writer.writerows(public_rows)
    atomic_write_bytes(csv_path, buffer.getvalue().encode("utf-8-sig"))
    payload = {
        "collected_at": anchor.isoformat(),
        "queries": list(options.queries),
        "published_days": options.published_days,
        "minimum_duration_seconds": options.min_duration,
        "result_count": len(public_rows),
        "results": public_rows,
    }
    atomic_write_native_text(json_path, json.dumps(payload, ensure_ascii=False, indent=2))
    lines = ["TOP YOUTUBE TOPIC OPPORTUNITIES", f"Collected: {anchor.isoformat()}", f"Candidates: {len(public_rows)}", ""]
    for index, row in enumerate(public_rows[:15], start=1):
        lines.extend([
            f"{index}. {row['title']}",
            f"   Channel: {row['channel']} | Subs: {row['subscribers']}",
            f"   Views: {row['views']:,} | Age: {row['age_days']} days | VPD: {row['views_per_day']:,.1f}",
            f"   Outlier: {row['outlier_score']}x | Same-format median: {row['median_recent_same_format']:,.1f}",
            f"   URL: {row['url']}", "",
        ])
    atomic_write_native_text(summary_path, "\n".join(lines))
    return [csv_path, json_path, summary_path]


_ASSESSMENT_KEYS = (
    "cold_audience_comprehension", "concrete_action_or_consequence", "first_15_second_deliverability",
    "human_consequence", "mobile_readability_hypothesis", "one_image_conflict", "originality_room",
    "production_complexity", "researchability", "specific_information_gap",
)


def _video_candidate(row: dict[str, Any], run_id: str, created_at: str) -> dict[str, Any]:
    baseline_id = deterministic_id("baseline", row["channel_id"], row["video_id"], *row["_baseline_ids"])
    count = row["baseline_video_count"]
    confidence = "NONE" if count == 0 else "LOW" if count < 5 else "MEDIUM" if count < 10 else "HIGH"
    queries = row["search_queries"].split(" | ")
    return {
        "schema_name": "video_candidate", "schema_version": "1.0.0", "created_at": created_at,
        "video_candidate_id": deterministic_id("video_candidate", run_id, row["video_id"]),
        "video_id": row["video_id"], "channel_id": row["channel_id"], "title": row["title"], "url": row["url"],
        "published_at": to_utc_iso(parse_utc(row["published_at"])), "duration_seconds": row["duration_seconds"],
        "observed_metrics": {"views": row["views"], "views_per_day": row["views_per_day"], "age_days": row["age_days"], "likes": row["likes"], "comments": row["comments"], "subscriber_count": row["subscribers"] if row["subscribers"] != "" else None},
        "derived_metrics": {"outlier_score": row["outlier_score"] if row["outlier_score"] != "" else None, "views_per_subscriber": row["views_per_subscriber"] if row["views_per_subscriber"] != "" else None, "opportunity_score": row["opportunity_score"], "baseline_reference": baseline_id if count else None},
        "query_lineage": queries, "observed_at": created_at, "metric_method_version": "1.0.0",
        "baseline_confidence": confidence, "same_format_rule": "SHORT_lt_180_else_LONG",
        "source_query": queries[0], "search_rank": row["best_search_rank"], "research_run_id": run_id,
        "legacy_extra_fields": {"channel": row["channel"], "channel_video_count": row["channel_video_count"], "median_recent_same_format": row["median_recent_same_format"], "baseline_video_count": count},
    }


def _topic_candidate(row: dict[str, Any], video: dict[str, Any], run_id: str, created_at: str) -> dict[str, Any]:
    anchor = video["source_query"]
    return {
        "schema_name": "topic_candidate", "schema_version": "1.0.0", "created_at": created_at,
        "topic_candidate_id": deterministic_id("topic_candidate", run_id, row["video_id"]),
        "channel_id": row["channel_id"],
        "domain_profile": {"domain_profile_id": "general_default", "domain_profile_version": "1.0.0", "domain_type": "general", "profile_location": "domain_profiles/general_default/domain_profile.json"},
        "topic_label": row["title"], "one_sentence_premise": f"Investigate the audience opportunity represented by {row['title']}.",
        "demand_anchor": anchor, "evidence_summary": f"YouTube result with opportunity score {row['opportunity_score']} and {row['baseline_video_count']} same-format baseline videos.",
        "candidate_status": "SHORTLIST", "observed_evidence": {"cross_channel_count": 1, "public_demand_metrics": {"opportunity_score": row["opportunity_score"], "outlier_score": row["outlier_score"] if row["outlier_score"] != "" else None}, "supporting_channels": [row["channel_id"]], "supporting_video_candidates": [video["video_candidate_id"]]},
        "strategic_assessment": {key: {"rating": "UNKNOWN"} for key in _ASSESSMENT_KEYS},
        "demand_anchor_audit": {"demand_anchor": anchor, "replacement_anchor": None, "thumbnail_keeps_anchor": True, "title_keeps_anchor": True, "why_replacement_is_stronger": None},
        "decision_state": {"machine_recommendation": "HOLD", "operator_verdict": None, "operator_reason": None, "decided_at": None},
        "hard_gate_failures": [], "research_run_id": run_id, "video_id": row["video_id"],
        "extensions": {
            "topic_scan_rank": row["best_search_rank"],
            "long_form_feasibility": default_long_form_feasibility(),
        },
    }


def write_canonical_outputs(rows: list[dict[str, Any]], options: TopicScanOptions, output_dir: Path, anchor: datetime) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    created_at = to_utc_iso(anchor)
    run_id = deterministic_id("run_topic_scan", created_at, *options.queries)
    accepted_rows: list[dict[str, Any]] = []
    warnings: list[str] = []
    for row in rows:
        try:
            validate_stable_id(row["video_id"])
        except ValueError:
            warnings.append(f"VIDEO_ID_OUTSIDE_SCHEMA_1_0_0:{row['video_id']}")
            continue
        accepted_rows.append(row)
    videos = [_video_candidate(row, run_id, created_at) for row in accepted_rows]
    topics = [_topic_candidate(row, video, run_id, created_at) for row, video in zip(accepted_rows, videos)]
    registry = SchemaRegistry.from_repository()
    for video in videos:
        validate_instance(registry, "video_candidate", video)
    for topic in topics:
        validate_instance(registry, "topic_candidate", topic)
    video_path = output_dir / "video_candidates.json"
    topic_path = output_dir / "topic_candidates.json"
    atomic_write_json(video_path, videos)
    atomic_write_json(topic_path, topics)
    artifacts = [
        artifact_entry(artifact_id="artifact_video_candidates", artifact_type="video_candidate_collection", storage_location=video_path.name, checksum=sha256_file(video_path), created_at=created_at, producer="research_system.discovery.topic_scan"),
        artifact_entry(artifact_id="artifact_topic_candidates", artifact_type="topic_candidate_collection", storage_location=topic_path.name, checksum=sha256_file(topic_path), created_at=created_at, producer="research_system.discovery.topic_scan"),
    ]
    manifest = build_research_run_manifest(
        created_at=created_at, research_run_id=run_id, channel_id="multi_channel",
        domain_profile={"domain_profile_id": "general_default", "domain_profile_version": "1.0.0", "domain_type": "general", "profile_location": "domain_profiles/general_default/domain_profile.json"},
        run_type="TOPIC_SCAN", started_at=created_at, completed_at=created_at, workflow_version="1.0.0",
        input_parameters={"results": options.results, "recent": options.recent, "published_days": options.published_days, "min_duration": options.min_duration},
        source_queries=list(options.queries), output_artifacts=artifacts, run_status="PARTIAL" if warnings else "COMPLETED", deterministic_anchor_time=created_at,
        tool_version=f"research-system/{__version__}", schema_versions={"video_candidate": "1.0.0", "topic_candidate": "1.0.0"}, warnings=warnings,
        cache_policy={"mode": "DISABLED"}, source_lineage=[{"source_id": deterministic_id("query", query), "source_type": "youtube_search"} for query in options.queries],
        source_module="Market Discovery", error_summary=None,
    )
    validate_instance(registry, "research_run_manifest", manifest)
    manifest_path = output_dir / "research_run_manifest.json"
    atomic_write_json(manifest_path, manifest)
    return [manifest_path, video_path, topic_path]


def _write_failed_manifest(options: TopicScanOptions, output_dir: Path, anchor: datetime, error: Exception) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    created_at = to_utc_iso(anchor)
    manifest = build_research_run_manifest(
        created_at=created_at, research_run_id=deterministic_id("run_topic_scan", created_at, *options.queries), channel_id="multi_channel",
        domain_profile={"domain_profile_id": "general_default", "domain_profile_version": "1.0.0", "domain_type": "general", "profile_location": "domain_profiles/general_default/domain_profile.json"},
        run_type="TOPIC_SCAN", started_at=created_at, completed_at=created_at, workflow_version="1.0.0",
        input_parameters={"results": options.results, "recent": options.recent, "published_days": options.published_days, "min_duration": options.min_duration},
        source_queries=list(options.queries), output_artifacts=[], run_status="FAILED", deterministic_anchor_time=created_at,
        tool_version=f"research-system/{__version__}", schema_versions={"video_candidate": "1.0.0", "topic_candidate": "1.0.0"},
        warnings=[], cache_policy={"mode": "DISABLED"}, source_lineage=[{"source_id": deterministic_id("query", query), "source_type": "youtube_search"} for query in options.queries],
        source_module="Market Discovery", error_summary={"error_type": type(error).__name__, "message": str(error)},
    )
    registry = SchemaRegistry.from_repository()
    validate_instance(registry, "research_run_manifest", manifest)
    path = output_dir / "research_run_manifest.json"
    atomic_write_json(path, manifest)
    return path


def run_topic_scan(client: ApiClient, options: TopicScanOptions, output_dir: Path | str, *, anchor: datetime | None = None, legacy_output: bool = False) -> list[Path]:
    anchor = (anchor or datetime.now(timezone.utc)).astimezone(timezone.utc)
    try:
        rows = collect_topic_rows(client, options, anchor)
    except Exception as exc:
        if not legacy_output:
            _write_failed_manifest(options, Path(output_dir), anchor, exc)
        raise
    if legacy_output:
        paths = write_legacy_outputs(rows, options, Path(output_dir), anchor)
        print(f"\nScan complete. Candidates: {len(rows)}")
        print(f"CSV: {paths[0]}")
        print(f"JSON: {paths[1]}")
        print(f"SUMMARY: {paths[2]}")
        if rows:
            print("\nTop 5:")
            for index, row in enumerate(rows[:5], start=1):
                print(f"{index}. {row['title']} | {row['channel']} | {row['views']:,} views | outlier {row['outlier_score']}x")
        return paths
    return write_canonical_outputs(rows, options, Path(output_dir), anchor)

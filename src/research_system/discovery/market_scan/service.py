from __future__ import annotations

import csv
import io
import json
import math
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from ...shared.identity.ids import deterministic_id, validate_stable_id
from ...shared.manifests import artifact_entry, build_research_run_manifest
from ...shared.parsing.common import legacy_duration_to_seconds, legacy_format_duration, safe_int
from ...shared.schemas import SchemaRegistry
from ...shared.storage.atomic import atomic_write_bytes, atomic_write_json, atomic_write_native_text, sha256_file
from ...shared.time.utc import parse_utc, to_utc_iso
from ...shared.validation.policies import validate_instance
from ...version import __version__
from ..topic_scan import TopicScanOptions, run_topic_scan


class ApiClient(Protocol):
    def get(self, resource: str, **params: Any) -> dict[str, Any]: ...


@dataclass(frozen=True)
class QuerySpec:
    cluster: str
    query: str


@dataclass(frozen=True)
class MarketScanOptions:
    queries: tuple[QuerySpec, ...]
    published_after: str
    published_before: str
    orders: tuple[str, ...] = ("viewCount", "date")
    pages_per_order: int = 1
    region_code: str = "US"
    relevance_language: str = "en"
    min_duration_seconds: int = 240
    max_duration_seconds: int = 7200
    channel_snapshot_limit: int = 40
    channel_history_uploads: int = 30
    history_max_age_days: int = 730
    queries_file: str | None = None
    domain_profile: dict[str, str] | None = None

    def validate(self) -> None:
        if not self.queries:
            raise ValueError("At least one market query is required.")
        valid_orders = {"viewCount", "videoCount", "date", "relevance", "rating", "title"}
        if not self.orders or any(order not in valid_orders for order in self.orders):
            raise ValueError("orders contains an unsupported YouTube search order.")
        if self.pages_per_order < 1 or self.pages_per_order > 5:
            raise ValueError("pages_per_order must be between 1 and 5.")
        if self.min_duration_seconds < 0:
            raise ValueError("min_duration_seconds cannot be negative.")
        if self.max_duration_seconds and self.max_duration_seconds < self.min_duration_seconds:
            raise ValueError("max_duration_seconds must be zero or at least min_duration_seconds.")
        if self.channel_snapshot_limit < 0 or self.channel_history_uploads < 0:
            raise ValueError("channel snapshot/history limits cannot be negative.")
        if self.history_max_age_days < 1:
            raise ValueError("history_max_age_days must be at least 1.")
        if parse_utc(self.published_after) >= parse_utc(self.published_before):
            raise ValueError("published_after must be earlier than published_before.")


def read_query_specs(path: Path | str) -> list[QuerySpec]:
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"Query file not found: {source}")
    specs: list[QuerySpec] = []
    if source.suffix.lower() == ".csv":
        with source.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames or not {"cluster", "query"}.issubset(reader.fieldnames):
                raise ValueError("CSV query file must contain columns: cluster,query")
            for row in reader:
                query = (row.get("query") or "").strip()
                if query and not query.startswith("#"):
                    specs.append(QuerySpec((row.get("cluster") or "unclustered").strip() or "unclustered", query))
    else:
        for raw in source.read_text(encoding="utf-8-sig").splitlines():
            query = raw.strip()
            if query and not query.startswith("#"):
                specs.append(QuerySpec("unclustered", query))
    output: list[QuerySpec] = []
    seen: set[tuple[str, str]] = set()
    for spec in specs:
        key = (spec.cluster.casefold(), spec.query.casefold())
        if key not in seen:
            seen.add(key)
            output.append(spec)
    if not output:
        raise ValueError("No usable queries found.")
    return output


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
        return number if math.isfinite(number) else default
    except (TypeError, ValueError):
        return default


def _dedupe(values):
    return list(dict.fromkeys(value for value in values if value))


def _median(values) -> float:
    clean = [float(value) for value in values if value is not None and math.isfinite(float(value))]
    return float(statistics.median(clean)) if clean else 0.0


class _Api:
    def __init__(self, client: ApiClient):
        self.client = client
        self.calls: Counter[str] = Counter()

    def get(self, resource: str, **params: Any) -> dict[str, Any]:
        self.calls[resource] += 1
        return self.client.get(resource, **params)

    def search(self, spec: QuerySpec, options: MarketScanOptions, order: str) -> list[dict[str, Any]]:
        rows, token = [], ""
        for page in range(options.pages_per_order):
            params = {"part": "snippet", "type": "video", "q": spec.query, "order": order, "maxResults": 50, "publishedAfter": options.published_after, "publishedBefore": options.published_before, "regionCode": options.region_code, "relevanceLanguage": options.relevance_language, "safeSearch": "none"}
            if token:
                params["pageToken"] = token
            payload = self.get("search", **params)
            for rank, item in enumerate(payload.get("items", []), 1):
                video_id = item.get("id", {}).get("videoId", "")
                if video_id:
                    snippet = item.get("snippet", {})
                    rows.append({"video_id": video_id, "search_query": spec.query, "search_cluster": spec.cluster, "search_order": order, "search_page": page + 1, "search_rank": rank, "search_title": snippet.get("title", ""), "search_channel_id": snippet.get("channelId", ""), "search_channel_title": snippet.get("channelTitle", ""), "search_published_at": snippet.get("publishedAt", "")})
            token = payload.get("nextPageToken", "")
            if not token:
                break
        return rows

    def videos(self, ids: list[str]) -> dict[str, dict[str, Any]]:
        output = {}
        unique = _dedupe(ids)
        for index in range(0, len(unique), 50):
            batch = unique[index:index + 50]
            payload = self.get("videos", part="snippet,contentDetails,statistics,status", id=",".join(batch), maxResults=50)
            output.update({item["id"]: item for item in payload.get("items", [])})
        return output

    def channels(self, ids: list[str]) -> dict[str, dict[str, Any]]:
        output = {}
        unique = _dedupe(ids)
        for index in range(0, len(unique), 50):
            batch = unique[index:index + 50]
            payload = self.get("channels", part="snippet,statistics,contentDetails", id=",".join(batch), maxResults=50)
            output.update({item["id"]: item for item in payload.get("items", [])})
        return output

    def uploads(self, playlist: str, limit: int) -> list[str]:
        output, token = [], ""
        while len(output) < limit:
            params = {"part": "contentDetails", "playlistId": playlist, "maxResults": min(50, limit - len(output))}
            if token:
                params["pageToken"] = token
            payload = self.get("playlistItems", **params)
            output.extend(item.get("contentDetails", {}).get("videoId", "") for item in payload.get("items", []))
            token = payload.get("nextPageToken", "")
            if not token:
                break
        return _dedupe(output)


def _hits(search_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    grouped = {}
    for row in search_rows:
        record = grouped.setdefault(row["video_id"], {"queries": [], "clusters": [], "orders": [], "best_search_rank": 10**9, "search_hits": 0})
        record["queries"].append(row["search_query"]); record["clusters"].append(row["search_cluster"]); record["orders"].append(row["search_order"])
        record["best_search_rank"] = min(record["best_search_rank"], safe_int(row["search_rank"], 10**9)); record["search_hits"] += 1
    for record in grouped.values():
        record["queries"] = _dedupe(record["queries"]); record["clusters"] = _dedupe(record["clusters"]); record["orders"] = _dedupe(record["orders"])
    return grouped


def _video_row(video_id: str, item: dict[str, Any], hit: dict[str, Any], channel: dict[str, Any], anchor: datetime) -> dict[str, Any]:
    snippet, details, stats = item.get("snippet", {}), item.get("contentDetails", {}), item.get("statistics", {})
    channel_stats, channel_snippet = channel.get("statistics", {}), channel.get("snippet", {})
    duration = legacy_duration_to_seconds(details.get("duration", "")); published = parse_utc(snippet.get("publishedAt", "")); age = max((anchor - published).total_seconds() / 86400, .25)
    views, likes, comments = safe_int(stats.get("viewCount")), safe_int(stats.get("likeCount")), safe_int(stats.get("commentCount"))
    hidden = bool(channel_stats.get("hiddenSubscriberCount", False)); subs = 0 if hidden else safe_int(channel_stats.get("subscriberCount"))
    return {"video_id": video_id, "url": f"https://www.youtube.com/watch?v={video_id}", "title": snippet.get("title", ""), "description": snippet.get("description", ""), "channel_id": snippet.get("channelId", ""), "channel_title": snippet.get("channelTitle", channel_snippet.get("title", "")), "published_at": published.isoformat(), "age_days": round(age, 3), "duration_seconds": duration, "duration_hms": legacy_format_duration(duration), "views": views, "likes": likes, "comments": comments, "views_per_day": round(views / age, 3), "like_rate": round(likes / views, 6) if views else 0.0, "comment_rate": round(comments / views, 6) if views else 0.0, "subscribers": subs, "subscribers_hidden": hidden, "views_per_subscriber": round(views / subs, 4) if subs else 0.0, "channel_total_views": safe_int(channel_stats.get("viewCount")), "channel_video_count": safe_int(channel_stats.get("videoCount")), "channel_created_at": channel_snippet.get("publishedAt", ""), "category_id": snippet.get("categoryId", ""), "default_language": snippet.get("defaultLanguage", ""), "default_audio_language": snippet.get("defaultAudioLanguage", ""), "made_for_kids": item.get("status", {}).get("madeForKids", ""), "self_declared_made_for_kids": item.get("status", {}).get("selfDeclaredMadeForKids", ""), "search_queries": " | ".join(hit["queries"]), "search_clusters": " | ".join(hit["clusters"]), "search_orders": " | ".join(hit["orders"]), "search_hits": hit["search_hits"], "best_search_rank": hit["best_search_rank"]}


def _label(row: dict[str, Any]) -> str:
    subs, views, vps, outlier, count = safe_int(row.get("subscribers")), safe_int(row.get("views")), _safe_float(row.get("views_per_subscriber")), _safe_float(row.get("outlier_vs_channel_median")), safe_int(row.get("history_longform_count"))
    if subs and subs <= 150000 and views >= 100000 and vps >= 1.5 and outlier >= 3 and count >= 8: return "SMALL_CHANNEL_OUTLIER_CANDIDATE"
    if subs and subs <= 500000 and views >= 100000 and vps >= 1 and outlier >= 2.5 and count >= 8: return "EMERGING_OUTLIER_CANDIDATE"
    if subs >= 500000 and views >= 250000 and outlier >= 1.2: return "ESTABLISHED_BENCHMARK_CANDIDATE"
    if outlier >= 5 and count >= 8: return "VIRAL_ONE_OFF_RISK"
    return "REVIEW" if views >= 100000 else ""


def _collect(client: ApiClient, options: MarketScanOptions, anchor: datetime) -> dict[str, Any]:
    api = _Api(client); search_rows = []
    for spec in options.queries:
        for order in options.orders: search_rows.extend(api.search(spec, options, order))
    hits = _hits(search_rows); items = api.videos(list(hits)); channels = api.channels([item.get("snippet", {}).get("channelId", "") for item in items.values()])
    rows = []
    for video_id, hit in hits.items():
        item = items.get(video_id)
        if not item: continue
        row = _video_row(video_id, item, hit, channels.get(item.get("snippet", {}).get("channelId", ""), {}), anchor); duration = row["duration_seconds"]
        if duration >= options.min_duration_seconds and (not options.max_duration_seconds or duration <= options.max_duration_seconds): rows.append(row)
    by_channel = defaultdict(list)
    for row in rows: by_channel[row["channel_id"]].append(row)
    scored = []
    for channel_id, videos in by_channel.items():
        if not channel_id: continue
        subs = max(safe_int(v["subscribers"]) for v in videos); bonus = 2 if 1000 <= subs <= 250000 else 1.4 if subs <= 1000000 else 1
        score = (math.log10(max(max(safe_int(v["views"]) for v in videos), 1))*.8 + math.log10(max(max(_safe_float(v["views_per_day"]) for v in videos),1))*1.2 + min(max(_safe_float(v["views_per_subscriber"]) for v in videos),20)*.15 + len(videos)*.8)*bonus
        scored.append((score, channel_id))
    selected = [cid for _, cid in sorted(scored, reverse=True)[:options.channel_snapshot_limit]]
    history_rows, metrics = [], {}
    all_ids, channel_ids = [], {}
    for cid in selected:
        playlist = channels.get(cid, {}).get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", "")
        if playlist: channel_ids[cid] = api.uploads(playlist, options.channel_history_uploads); all_ids.extend(channel_ids[cid])
    history_items = api.videos(all_ids)
    for cid, ids in channel_ids.items():
        eligible = []
        for vid in ids:
            item = history_items.get(vid)
            if not item: continue
            duration = legacy_duration_to_seconds(item.get("contentDetails", {}).get("duration", ""))
            if duration < options.min_duration_seconds: continue
            try: published = parse_utc(item.get("snippet", {}).get("publishedAt", ""))
            except ValueError: continue
            age = max((anchor-published).total_seconds()/86400,.25)
            if age > options.history_max_age_days: continue
            views=safe_int(item.get("statistics",{}).get("viewCount")); h={"channel_id":cid,"video_id":vid,"url":f"https://www.youtube.com/watch?v={vid}","title":item.get("snippet",{}).get("title",""),"published_at":published.isoformat(),"age_days":round(age,3),"duration_seconds":duration,"duration_hms":legacy_format_duration(duration),"views":views,"views_per_day":round(views/age,3),"likes":safe_int(item.get("statistics",{}).get("likeCount")),"comments":safe_int(item.get("statistics",{}).get("commentCount"))}; eligible.append(h); history_rows.append(h)
        metrics[cid]={"history_longform_count":len(eligible),"channel_median_views":round(_median(r["views"] for r in eligible),3),"channel_mean_views":round(sum(r["views"] for r in eligible)/len(eligible),3) if eligible else 0,"channel_median_views_per_day":round(_median(r["views_per_day"] for r in eligible),3),"channel_mean_views_per_day":round(sum(r["views_per_day"] for r in eligible)/len(eligible),3) if eligible else 0}
    for row in rows:
        row.update(metrics.get(row["channel_id"], {"history_longform_count":0,"channel_median_views":0,"channel_mean_views":0,"channel_median_views_per_day":0,"channel_mean_views_per_day":0})); mv=_safe_float(row["channel_median_views"]); mpd=_safe_float(row["channel_median_views_per_day"]); row["outlier_vs_channel_median"]=round(row["views"]/mv,4) if mv else 0.; row["vpd_vs_channel_median"]=round(row["views_per_day"]/mpd,4) if mpd else 0.; row["candidate_label"]=_label(row)
    rows.sort(key=lambda r:(_safe_float(r["outlier_vs_channel_median"]),_safe_float(r["views_per_day"]),safe_int(r["views"])),reverse=True)
    return {"api":api,"raw":search_rows,"rows":rows,"history":history_rows,"channels_raw":channels}


def _channel_summary(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped=defaultdict(list)
    for row in rows: grouped[row["channel_id"]].append(row)
    output=[]
    for cid, group in grouped.items():
        rep=max(group,key=lambda r:safe_int(r["views"])); labels=Counter(r["candidate_label"] for r in group if r["candidate_label"]); strong=sum(1 for r in group if _safe_float(r["outlier_vs_channel_median"])>=1.5 and safe_int(r["views"])>=50000)
        output.append({"channel_id":cid,"channel_title":rep["channel_title"],"channel_url":f"https://www.youtube.com/channel/{cid}","subscribers":rep["subscribers"],"subscribers_hidden":rep["subscribers_hidden"],"matched_video_count":len(group),"strong_matched_video_count":strong,"repeated_winner_candidate":strong>=2,"max_views":max(safe_int(r["views"]) for r in group),"median_matched_views":round(_median(safe_int(r["views"]) for r in group),3),"max_views_per_day":round(max(_safe_float(r["views_per_day"]) for r in group),3),"max_views_per_subscriber":round(max(_safe_float(r["views_per_subscriber"]) for r in group),4),"max_outlier_vs_channel":round(max(_safe_float(r["outlier_vs_channel_median"]) for r in group),4),"history_longform_count":rep["history_longform_count"],"channel_median_views":rep["channel_median_views"],"small_channel_outlier_candidates":labels["SMALL_CHANNEL_OUTLIER_CANDIDATE"],"emerging_outlier_candidates":labels["EMERGING_OUTLIER_CANDIDATE"],"established_benchmark_candidates":labels["ESTABLISHED_BENCHMARK_CANDIDATE"],"search_clusters":" | ".join(_dedupe(c.strip() for r in group for c in r["search_clusters"].split("|") if c.strip()))})
    output.sort(key=lambda r:(r["repeated_winner_candidate"],r["small_channel_outlier_candidates"],r["emerging_outlier_candidates"],r["max_views_per_day"]),reverse=True); return output


def _group_summary(rows: list[dict[str, Any]], group_field: str) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        for value in (part.strip() for part in str(row.get(group_field, "")).split("|")):
            if value:
                groups[value].append(row)
    output: list[dict[str, Any]] = []
    for name, group in groups.items():
        unique = list({row["video_id"]: row for row in group}.values())
        labels = Counter(row.get("candidate_label", "") for row in unique if row.get("candidate_label"))
        output.append({
            "group": name,
            "video_count": len(unique),
            "channel_count": len({row["channel_id"] for row in unique}),
            "median_views": round(_median(safe_int(row["views"]) for row in unique), 3),
            "median_views_per_day": round(_median(_safe_float(row["views_per_day"]) for row in unique), 3),
            "median_views_per_subscriber": round(_median(
                _safe_float(row["views_per_subscriber"]) for row in unique if safe_int(row["subscribers"]) > 0
            ), 4),
            "median_outlier_vs_channel": round(_median(
                _safe_float(row["outlier_vs_channel_median"])
                for row in unique if _safe_float(row["outlier_vs_channel_median"]) > 0
            ), 4),
            "small_channel_outlier_candidates": labels["SMALL_CHANNEL_OUTLIER_CANDIDATE"],
            "emerging_outlier_candidates": labels["EMERGING_OUTLIER_CANDIDATE"],
            "established_benchmark_candidates": labels["ESTABLISHED_BENCHMARK_CANDIDATE"],
            "viral_one_off_risks": labels["VIRAL_ONE_OFF_RISK"],
        })
    output.sort(
        key=lambda row: (
            row["small_channel_outlier_candidates"],
            row["emerging_outlier_candidates"],
            row["median_views_per_day"],
        ),
        reverse=True,
    )
    return output


def _csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields=[]
    for row in rows:
        for key in row:
            if key not in fields: fields.append(key)
    buffer=io.StringIO(newline=""); writer=csv.DictWriter(buffer,fieldnames=fields,extrasaction="ignore"); writer.writeheader(); writer.writerows(rows); atomic_write_bytes(path,buffer.getvalue().encode("utf-8-sig"))


def _legacy(result: dict[str, Any], options: MarketScanOptions, output: Path, anchor: datetime) -> list[Path]:
    output.mkdir(parents=True, exist_ok=True)
    rows = result["rows"]
    channels = _channel_summary(rows)
    query_summary = _group_summary(rows, "search_queries")
    cluster_summary = _group_summary(rows, "search_clusters")
    top = [
        row for row in rows
        if row["candidate_label"] in {
            "SMALL_CHANNEL_OUTLIER_CANDIDATE", "EMERGING_OUTLIER_CANDIDATE",
            "ESTABLISHED_BENCHMARK_CANDIDATE", "VIRAL_ONE_OFF_RISK", "REVIEW",
        }
    ]
    config = {
        "run_id": anchor.strftime("%Y%m%d_%H%M%S"),
        "queries_file": str(Path(options.queries_file).resolve()) if options.queries_file else None,
        "query_count": len(options.queries),
        "published_after": options.published_after,
        "published_before": options.published_before,
        "orders": list(options.orders),
        "pages_per_order": options.pages_per_order,
        "estimated_search_calls": len(options.queries) * len(options.orders) * options.pages_per_order,
        "region_code": options.region_code,
        "relevance_language": options.relevance_language,
        "min_duration_seconds": options.min_duration_seconds,
        "max_duration_seconds": options.max_duration_seconds,
        "channel_snapshot_limit": options.channel_snapshot_limit,
        "channel_history_uploads": options.channel_history_uploads,
        "history_max_age_days": options.history_max_age_days,
    }
    paths: list[Path] = []
    for name, data in (
        ("raw_search_hits.csv", result["raw"]), ("videos.csv", rows),
        ("channel_history.csv", result["history"]), ("channels.csv", channels),
        ("query_summary.csv", query_summary), ("cluster_summary.csv", cluster_summary),
        ("top_candidates.csv", top),
    ):
        path = output / name
        _csv(path, data)
        paths.append(path)
    for name, data in (
        ("run_config.json", config), ("raw_search_hits.json", result["raw"]),
        ("videos.json", rows), ("api_call_counts.json", dict(result["api"].calls)),
    ):
        path = output / name
        atomic_write_native_text(path, json.dumps(data, indent=2, ensure_ascii=False))
        paths.append(path)

    labels = Counter(row.get("candidate_label", "") for row in rows if row.get("candidate_label"))
    lines = [
        "YOUTUBE MARKET SCAN — SUMMARY", "=" * 80,
        f"Generated UTC: {anchor.isoformat()}",
        f"Date window: {options.published_after} -> {options.published_before}",
        f"Queries: {len(options.queries)}", f"Orders: {', '.join(options.orders)}",
        f"Eligible long-form videos: {len(rows)}",
        f"Unique matched channels: {len({row['channel_id'] for row in rows})}",
        f"API calls by endpoint: {dict(result['api'].calls)}", "",
        "CANDIDATE LABEL COUNTS", "-" * 80,
    ]
    for label in (
        "SMALL_CHANNEL_OUTLIER_CANDIDATE", "EMERGING_OUTLIER_CANDIDATE",
        "ESTABLISHED_BENCHMARK_CANDIDATE", "VIRAL_ONE_OFF_RISK", "REVIEW",
    ):
        lines.append(f"{label}: {labels[label]}")
    lines.extend(["", "TOP CLUSTERS", "-" * 80])
    for row in cluster_summary[:15]:
        lines.append(
            f"{row['group']} | videos={row['video_count']} | channels={row['channel_count']} "
            f"| median_views={int(row['median_views'])} | median_vpd={int(row['median_views_per_day'])} "
            f"| small_outliers={row['small_channel_outlier_candidates']} "
            f"| established={row['established_benchmark_candidates']}"
        )
    lines.extend(["", "TOP VIDEO CANDIDATES", "-" * 80])
    for row in rows[:20]:
        lines.append(
            f"[{row.get('candidate_label') or 'UNLABELED'}] {row['title']} — {row['channel_title']} "
            f"| views={row['views']} | vpd={int(_safe_float(row['views_per_day']))} "
            f"| subs={row['subscribers']} | view/sub={row['views_per_subscriber']} "
            f"| outlier={row.get('outlier_vs_channel_median', 0)} | {row['url']}"
        )
    lines.extend(["", "TOP CHANNEL CANDIDATES", "-" * 80])
    for row in channels[:20]:
        lines.append(
            f"{row['channel_title']} | subs={row['subscribers']} "
            f"| matched={row['matched_video_count']} | strong={row['strong_matched_video_count']} "
            f"| repeated={row['repeated_winner_candidate']} "
            f"| max_outlier={row['max_outlier_vs_channel']} | {row['channel_url']}"
        )
    lines.extend([
        "", "INTERPRETATION WARNING", "-" * 80,
        "This scan cannot see competitor CTR, retention, RPM, audience age, audience country, "
        "traffic sources, or private monetization data. Treat all labels as candidates requiring "
        "manual title/thumbnail/format review before PRODUCE / RESEARCH_MORE / REJECT decisions.",
    ])
    summary = output / "summary.txt"
    atomic_write_native_text(summary, "\n".join(lines) + "\n")
    paths.append(summary)
    return paths


def _canonical(result: dict[str, Any], options: MarketScanOptions, output: Path, anchor: datetime, client: ApiClient) -> list[Path]:
    output.mkdir(parents=True,exist_ok=True); created=to_utc_iso(anchor); run_id=deterministic_id("run_market_scan",created,*(q.query for q in options.queries)); registry=SchemaRegistry.from_repository()
    rows=[]; warnings=[]
    for row in result["rows"]:
        try:
            validate_stable_id(row["video_id"])
        except ValueError:
            warnings.append(f"VIDEO_ID_OUTSIDE_SCHEMA_1_0_0:{row['video_id']}")
            continue
        rows.append(row)
    channel_summary=_channel_summary(rows)
    markets=[]
    for cluster in _dedupe(q.cluster for q in options.queries):
        group=[r for r in rows if cluster in r["search_clusters"].split(" | ")]; market_id=deterministic_id("market",cluster)
        record={"schema_name":"market_candidate","schema_version":"1.0.0","created_at":created,"market_candidate_id":deterministic_id("market_candidate",run_id,cluster),"market_id":market_id,"label":cluster,"seed_queries":[q.query for q in options.queries if q.cluster==cluster],"target_language":options.relevance_language,"target_country":options.region_code,"public_demand_evidence":[{"reference_id":deterministic_id("evidence",run_id,cluster),"reference_type":"youtube_market_scan"}],"status":"SHORTLIST","observed_metrics":{"video_count":len(group),"channel_count":len({r['channel_id'] for r in group})},"derived_metrics":{"median_views_per_day":round(_median(r['views_per_day'] for r in group),3)},"analyst_notes":"Research candidate only; no production decision.","operator_verdict":None,"research_run_id":run_id};validate_instance(registry,"market_candidate",record);markets.append(record)
    channel_records=[]
    for row in channel_summary:
        record={"schema_name":"channel_candidate","schema_version":"1.0.0","created_at":created,"channel_candidate_id":deterministic_id("channel_candidate",row["channel_id"]),"youtube_channel_id":row["channel_id"],"channel_name":row["channel_title"] or row["channel_id"],"channel_url":row["channel_url"],"subscriber_count":None if row["subscribers_hidden"] else row["subscribers"],"video_count":next((r["channel_video_count"] for r in rows if r["channel_id"]==row["channel_id"]),0),"candidate_reason":"Legacy Market Scanner public-demand candidate.","observed_at":created,"hidden_subscriber_count":row["subscribers_hidden"],"recent_long_form_count":row["history_longform_count"],"topic_clusters":row["search_clusters"].split(" | "),"baseline_summary":{"median_views":row["channel_median_views"]},"research_run_id":run_id};validate_instance(registry,"channel_candidate",record);channel_records.append(record)
    videos=[]
    for row in rows:
        baseline=deterministic_id("baseline",row["channel_id"],created); count=row["history_longform_count"]
        record={"schema_name":"video_candidate","schema_version":"1.0.0","created_at":created,"video_candidate_id":deterministic_id("video_candidate",run_id,row["video_id"]),"video_id":row["video_id"],"channel_id":row["channel_id"],"title":row["title"] or row["video_id"],"url":row["url"],"published_at":to_utc_iso(parse_utc(row["published_at"])),"duration_seconds":row["duration_seconds"],"observed_metrics":{"views":row["views"],"views_per_day":row["views_per_day"],"age_days":row["age_days"],"likes":row["likes"],"comments":row["comments"],"subscriber_count":None if row["subscribers_hidden"] else row["subscribers"]},"derived_metrics":{"outlier_score":row["outlier_vs_channel_median"] if count else None,"views_per_subscriber":row["views_per_subscriber"] if row["subscribers"] else None,"opportunity_score":None,"baseline_reference":baseline if count else None},"query_lineage":row["search_queries"].split(" | "),"observed_at":created,"metric_method_version":"1.0.0","baseline_confidence":"HIGH" if count>=10 else "MEDIUM" if count>=5 else "LOW" if count else "NONE","same_format_rule":"legacy_market_longform_minimum_duration","source_query":row["search_queries"].split(" | ")[0],"search_rank":row["best_search_rank"],"research_run_id":run_id,"legacy_extra_fields":{"candidate_label":row["candidate_label"],"vpd_vs_channel_median":row["vpd_vs_channel_median"]}};validate_instance(registry,"video_candidate",record);videos.append(record)
    paths=[]
    for name,data in (("market_candidates.json",markets),("channel_candidates.json",channel_records),("video_candidates.json",videos)):
        path=output/name;atomic_write_json(path,data);paths.append(path)
    topic_dir=output/"topic_scan_internal";run_topic_scan(client,TopicScanOptions(tuple(q.query for q in options.queries),results=8,recent=12,published_days=max(1,(anchor-parse_utc(options.published_after)).days),min_duration=options.min_duration_seconds),topic_dir,anchor=anchor);topics=json.loads((topic_dir/"topic_candidates.json").read_text(encoding="utf-8"));topic_manifest=json.loads((topic_dir/"research_run_manifest.json").read_text(encoding="utf-8"));warnings.extend(warning for warning in topic_manifest["warnings"] if warning not in warnings);topic_path=output/"topic_candidates.json";atomic_write_json(topic_path,topics);paths.append(topic_path)
    artifacts=[artifact_entry(artifact_id=f"artifact_{p.stem}",artifact_type=p.stem,storage_location=p.name,checksum=sha256_file(p),created_at=created,producer="research_system.discovery.market_scan") for p in paths]
    manifest=build_research_run_manifest(created_at=created,research_run_id=run_id,channel_id="multi_channel",domain_profile=options.domain_profile or {"domain_profile_id":"general_default","domain_profile_version":"1.0.0","domain_type":"general","profile_location":"domain_profiles/general_default/domain_profile.json"},run_type="MARKET_SCAN",started_at=created,completed_at=created,workflow_version="1.0.0",input_parameters={"orders":list(options.orders),"pages_per_order":options.pages_per_order,"min_duration_seconds":options.min_duration_seconds},source_queries=[q.query for q in options.queries],output_artifacts=artifacts,run_status="PARTIAL" if warnings else "COMPLETED",deterministic_anchor_time=created,tool_version=f"research-system/{__version__}",schema_versions={"market_candidate":"1.0.0","channel_candidate":"1.0.0","video_candidate":"1.0.0","topic_candidate":"1.0.0"},warnings=warnings,cache_policy={"mode":"DISABLED"},source_lineage=[{"source_id":deterministic_id("query",q.query),"source_type":"youtube_search"} for q in options.queries],source_module="Market Discovery",error_summary=None);validate_instance(registry,"research_run_manifest",manifest);mp=output/"research_run_manifest.json";atomic_write_json(mp,manifest);return [mp,*paths]


def _failed_manifest(options: MarketScanOptions, output: Path, anchor: datetime, error: Exception) -> Path:
    output.mkdir(parents=True, exist_ok=True)
    created = to_utc_iso(anchor)
    manifest = build_research_run_manifest(
        created_at=created,
        research_run_id=deterministic_id("run_market_scan", created, *(query.query for query in options.queries)),
        channel_id="multi_channel",
        domain_profile=options.domain_profile or {"domain_profile_id": "general_default", "domain_profile_version": "1.0.0", "domain_type": "general", "profile_location": "domain_profiles/general_default/domain_profile.json"},
        run_type="MARKET_SCAN", started_at=created, completed_at=created, workflow_version="1.0.0",
        input_parameters={"orders": list(options.orders), "pages_per_order": options.pages_per_order, "min_duration_seconds": options.min_duration_seconds},
        source_queries=[query.query for query in options.queries], output_artifacts=[],
        run_status="FAILED", deterministic_anchor_time=created, tool_version=f"research-system/{__version__}",
        schema_versions={"market_candidate": "1.0.0", "channel_candidate": "1.0.0", "video_candidate": "1.0.0", "topic_candidate": "1.0.0"},
        warnings=[], cache_policy={"mode": "DISABLED"},
        source_lineage=[{"source_id": deterministic_id("query", query.query), "source_type": "youtube_search"} for query in options.queries],
        source_module="Market Discovery",
        error_summary={"error_type": type(error).__name__, "message": str(error)},
    )
    registry = SchemaRegistry.from_repository()
    validate_instance(registry, "research_run_manifest", manifest)
    path = output / "research_run_manifest.json"
    atomic_write_json(path, manifest)
    return path


def run_market_scan(client: ApiClient, options: MarketScanOptions, output_dir: Path | str, *, anchor: datetime | None=None, legacy_output: bool=False) -> list[Path]:
    options.validate()
    anchor=(anchor or datetime.now(timezone.utc)).astimezone(timezone.utc)
    try:
        result=_collect(client,options,anchor)
        return _legacy(result,options,Path(output_dir),anchor) if legacy_output else _canonical(result,options,Path(output_dir),anchor,client)
    except Exception as exc:
        if not legacy_output:
            _failed_manifest(options, Path(output_dir), anchor, exc)
        raise

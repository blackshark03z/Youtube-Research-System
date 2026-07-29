from __future__ import annotations

import hashlib
import json
import math
import re
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any, Callable, Mapping, Sequence

from ..shared.identity.ids import deterministic_id
from ..shared.serialization.json_codec import deterministic_json_bytes
from ..shared.storage.atomic import atomic_write_json
from ..shared.validation.policies import validate_no_secret_fields


SCOPE_SCHEMA = "niche_radar_scope"
SNAPSHOT_SCHEMA = "niche_radar_snapshot"
CANDIDATE_SCHEMA = "niche_radar_candidate"
COMPARISON_SCHEMA = "niche_radar_comparison"
WATCHLIST_SCHEMA = "niche_watchlist"
COMPETITOR_WATCHLIST_SCHEMA = "competitor_watchlist"
METRIC_SCHEMA = "public_video_momentum_metrics"
SCHEMA_VERSION = "1.0.0"
METRIC_VERSION = "public_video_momentum_metrics/1.0.0"
GROUPING_VERSION = "deterministic_niche_grouping/1.0.0"
CONFIRMATION = "AUTHORIZE_NICHE_RADAR_SCAN"

SUPPORTED_MARKETS = {
    "US": {
        "owner_label": "My - noi dung tieng Anh",
        "owner_label_vi": "Mỹ - nội dung tiếng Anh",
        "regionCode": "US",
        "relevanceLanguage": "en",
        "language_family": "ENGLISH",
        "observation_wording": "Quan sát được trong snapshot có bối cảnh thị trường Mỹ",
    },
    "KR": {
        "owner_label": "Han Quoc - noi dung tieng Han",
        "owner_label_vi": "Hàn Quốc - nội dung tiếng Hàn",
        "regionCode": "KR",
        "relevanceLanguage": "ko",
        "language_family": "KOREAN",
        "observation_wording": "Quan sát được trong snapshot có bối cảnh thị trường Hàn Quốc",
    },
}

SCOPE_MODES = {"REGIONAL_POPULAR", "QUERY", "COMBINED"}
DURATION_FILTERS = {"ANY", "UNDER_8_MIN", "BETWEEN_8_AND_30_MIN", "OVER_30_MIN"}
WINDOWS = {7, 30, 90}
OWNER_CHANNEL_ROLES = {
    "DIRECT_COMPETITOR_CANDIDATE": "Đối thủ trực tiếp ứng viên",
    "PACKAGING_REFERENCE": "Tham khảo cách đóng gói",
    "TOPIC_REFERENCE": "Tham khảo chủ đề",
    "NOT_RELEVANT": "Không liên quan",
    "INSUFFICIENT_INFORMATION": "Chưa đủ thông tin",
}

EN_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "how",
    "in",
    "is",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
    "why",
    "you",
}
KR_STOPWORDS = {"그리고", "그러나", "대한", "있는", "하는", "에서", "으로", "영상", "채널"}


class NicheRadarError(RuntimeError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _json_copy(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False))


def _sha(value: Any) -> str:
    return hashlib.sha256(deterministic_json_bytes(value)).hexdigest()


def _text(value: Any, field: str, *, maximum: int = 240, minimum: int = 1) -> str:
    if not isinstance(value, str):
        raise NicheRadarError("NICHE_RADAR_INPUT_INVALID", f"{field} must be text.")
    result = value.strip()
    if len(result) < minimum or len(result) > maximum or "\x00" in result:
        raise NicheRadarError("NICHE_RADAR_INPUT_INVALID", f"{field} is outside the supported boundary.")
    return result


def _int(value: Any, field: str, *, minimum: int, maximum: int) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise NicheRadarError("NICHE_RADAR_INPUT_INVALID", f"{field} must be a whole number.") from exc
    if not minimum <= result <= maximum:
        raise NicheRadarError("NICHE_RADAR_INPUT_INVALID", f"{field} is outside the supported boundary.")
    return result


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def _duration_bucket(seconds: int | None) -> str:
    if seconds is None:
        return "UNKNOWN"
    if seconds < 8 * 60:
        return "UNDER_8_MIN"
    if seconds <= 30 * 60:
        return "BETWEEN_8_AND_30_MIN"
    return "OVER_30_MIN"


def _matches_duration(seconds: int | None, duration_filter: str) -> bool:
    if duration_filter == "ANY":
        return True
    return _duration_bucket(seconds) == duration_filter


def _percentile(values: Sequence[float], percentile: float) -> float | None:
    clean = sorted(float(value) for value in values)
    if not clean:
        return None
    index = max(0, min(len(clean) - 1, math.ceil(percentile * len(clean)) - 1))
    return round(clean[index], 4)


def _median(values: Sequence[float]) -> float | None:
    clean = [float(value) for value in values]
    return round(float(median(clean)), 4) if clean else None


def normalize_scope(payload: Mapping[str, Any]) -> dict[str, Any]:
    market_value = payload.get("market")
    if isinstance(market_value, Mapping):
        market_value = market_value.get("code")
    market_code = str(market_value or payload.get("market_code") or "").strip().upper()
    if market_code not in SUPPORTED_MARKETS:
        raise NicheRadarError("NICHE_RADAR_MARKET_UNSUPPORTED", "Choose US or KR.")
    mode = str(payload.get("scope_mode") or "QUERY").strip().upper()
    if mode not in SCOPE_MODES:
        raise NicheRadarError("NICHE_RADAR_SCOPE_UNSUPPORTED", "Choose a supported scope mode.")
    window = _int(payload.get("observation_window_days", 30), "Observation window", minimum=7, maximum=90)
    if window not in WINDOWS:
        raise NicheRadarError("NICHE_RADAR_WINDOW_UNSUPPORTED", "Observation window must be 7, 30 or 90 days.")
    duration_filter = str(payload.get("duration_filter") or "ANY").strip().upper()
    if duration_filter not in DURATION_FILTERS:
        raise NicheRadarError("NICHE_RADAR_DURATION_UNSUPPORTED", "Choose a supported duration filter.")
    include_shorts = bool(payload.get("include_shorts", False))
    max_boundary = _int(payload.get("max_results_boundary", 125), "Maximum result boundary", minimum=1, maximum=125)
    search_results_per_query = _int(payload.get("search_results_per_query", 25), "Results per query", minimum=1, maximum=25)
    popular_candidate_limit = _int(payload.get("regional_popular_candidates", 50), "Regional popular candidates", minimum=1, maximum=50)
    raw_queries = payload.get("query_families") or payload.get("queries") or []
    if mode in {"QUERY", "COMBINED"}:
        if not isinstance(raw_queries, list) or not raw_queries:
            raise NicheRadarError("NICHE_RADAR_QUERIES_REQUIRED", "Enter one to five broad query families.")
        if len(raw_queries) > 5:
            raise NicheRadarError("NICHE_RADAR_TOO_MANY_QUERIES", "At most five query families are supported.")
    else:
        raw_queries = []
    seen: set[str] = set()
    queries: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_queries, 1):
        item = raw if isinstance(raw, Mapping) else {"query": raw}
        query = _text(item.get("query") or item.get("phrase"), "Query family", maximum=120, minimum=2)
        normalized = re.sub(r"\s+", " ", query.casefold()).strip()
        if normalized in seen:
            raise NicheRadarError("NICHE_RADAR_DUPLICATE_QUERY", "Duplicate query families are not allowed.")
        seen.add(normalized)
        queries.append(
            {
                "query_index": index,
                "query": query,
                "query_family_id": deterministic_id("niche_query_family", market_code, query),
                "maximum_results": search_results_per_query,
            }
        )
    market = SUPPORTED_MARKETS[market_code]
    scope_identity = {
        "market": market_code,
        "regionCode": market["regionCode"],
        "relevanceLanguage": market["relevanceLanguage"],
        "scope_mode": mode,
        "query_families": [item["query"] for item in queries],
        "observation_window_days": window,
        "duration_filter": duration_filter,
        "include_shorts": include_shorts,
        "max_results_boundary": max_boundary,
        "metric_version": METRIC_VERSION,
        "grouping_version": GROUPING_VERSION,
    }
    expected_search = len(queries)
    expected_standard = min(20, 2 + (1 if mode in {"REGIONAL_POPULAR", "COMBINED"} else 0) + max(1, math.ceil(max_boundary / 50)))
    scope = {
        "schema_name": SCOPE_SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "scope_id": deterministic_id("niche_radar_scope", _sha(scope_identity)),
        "market": {
            "code": market_code,
            "owner_label": market["owner_label_vi"],
            "regionCode": market["regionCode"],
            "relevanceLanguage": market["relevanceLanguage"],
            "collection_context_only": True,
            "viewer_country_claim": False,
            "monetization_claim": False,
        },
        "scope_mode": mode,
        "query_families": queries,
        "chart_scope": "REGIONAL_POPULAR" if mode in {"REGIONAL_POPULAR", "COMBINED"} else "NONE",
        "observation_window_days": window,
        "duration_filter": duration_filter,
        "include_shorts": include_shorts,
        "max_results_boundary": max_boundary,
        "quota_boundary": {
            "expected_search_query_calls": expected_search,
            "expected_search_query_quota_units": expected_search,
            "expected_standard_api_calls": expected_standard,
            "expected_standard_quota_units": expected_standard,
            "maximum_search_query_calls": min(5, expected_search),
            "maximum_standard_api_calls": 20,
        },
        "expected_output": "Immutable radar snapshot with deterministic niche and channel candidates.",
        "no_analysis_declaration": {
            "ai_model_called": False,
            "recommendation_generated": False,
            "monetization_estimated": False,
            "pack_created": False,
            "workspace_created": False,
        },
        "scope_checksum": _sha(scope_identity),
        "metric_version": METRIC_VERSION,
        "grouping_version": GROUPING_VERSION,
        "product_limitation": "Radar là một mẫu quan sát có phạm vi, không phải toàn bộ thị trường YouTube.",
    }
    validate_niche_record(scope)
    return scope


def _tokens(text: str, language_family: str) -> list[str]:
    if language_family == "KOREAN":
        tokens = re.findall(r"[가-힣]{2,}", text)
        return [token for token in tokens if token not in KR_STOPWORDS]
    tokens = re.findall(r"[a-z0-9]{2,}", text.casefold())
    return [token for token in tokens if token not in EN_STOPWORDS]


def _candidate_terms(video: Mapping[str, Any], language_family: str) -> list[str]:
    raw = [str(video.get("title") or "")]
    tags = video.get("tags")
    if isinstance(tags, list):
        raw.extend(str(tag) for tag in tags if isinstance(tag, str))
    tokens = _tokens(" ".join(raw), language_family)
    terms = list(tokens)
    for index in range(len(tokens) - 1):
        terms.append(f"{tokens[index]} {tokens[index + 1]}")
    for index in range(len(tokens) - 2):
        terms.append(f"{tokens[index]} {tokens[index + 1]} {tokens[index + 2]}")
    return list(dict.fromkeys(terms))


def _video_origins(video: Mapping[str, Any]) -> list[str]:
    origins = video.get("origins")
    if isinstance(origins, list):
        return [str(item) for item in origins if str(item)]
    origin = video.get("origin")
    return [str(origin)] if origin else []


def _metric_record(video: Mapping[str, Any], snapshot_time: datetime) -> dict[str, Any]:
    published = _parse_time(video.get("published_at"))
    views = video.get("view_count")
    invalid_reason = None
    if published is None:
        invalid_reason = "PUBLISHED_AT_INVALID"
    elif published > snapshot_time:
        invalid_reason = "FUTURE_PUBLISHED_AT"
    try:
        views_int = None if views is None or views == "" else int(views)
    except (TypeError, ValueError):
        views_int = None
    if views_int is None or views_int < 0:
        invalid_reason = invalid_reason or "PUBLIC_VIEW_COUNT_MISSING"
    if invalid_reason:
        return {
            "schema_name": METRIC_SCHEMA,
            "schema_version": SCHEMA_VERSION,
            "metric_version": METRIC_VERSION,
            "video_id": str(video.get("video_id") or ""),
            "raw_public_view_count": views_int,
            "published_at": str(video.get("published_at") or ""),
            "snapshot_time": iso(snapshot_time),
            "age_hours": None,
            "views_per_24h": None,
            "valid_for_aggregates": False,
            "invalid_reason": invalid_reason,
        }
    age_hours = max((snapshot_time - published).total_seconds() / 3600, 1)
    return {
        "schema_name": METRIC_SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "metric_version": METRIC_VERSION,
        "video_id": str(video.get("video_id") or ""),
        "raw_public_view_count": views_int,
        "published_at": iso(published),
        "snapshot_time": iso(snapshot_time),
        "age_hours": round(age_hours, 4),
        "views_per_24h": round(views_int / age_hours * 24, 4),
        "valid_for_aggregates": True,
        "invalid_reason": None,
    }


def _aggregate(videos: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    valid = [item for item in videos if item.get("momentum_metrics", {}).get("valid_for_aggregates")]
    values = [float(item["momentum_metrics"]["views_per_24h"]) for item in valid]
    total_views = sum(int(item["momentum_metrics"]["raw_public_view_count"] or 0) for item in valid)
    channel_views: dict[str, int] = {}
    for item in valid:
        channel = str(item.get("channel_id") or "")
        channel_views[channel] = channel_views.get(channel, 0) + int(item["momentum_metrics"]["raw_public_view_count"] or 0)
    largest_channel = max(channel_views.values(), default=0)
    largest_video = max((int(item["momentum_metrics"]["raw_public_view_count"] or 0) for item in valid), default=0)
    durations = [int(item.get("duration_seconds") or 0) for item in videos if item.get("duration_seconds") is not None]
    return {
        "recent_video_count": len(videos),
        "valid_metric_video_count": len(valid),
        "distinct_channel_count": len({str(item.get("channel_id") or "") for item in videos if item.get("channel_id")}),
        "median_views_per_24h": _median(values),
        "p75_views_per_24h": _percentile(values, 0.75),
        "p90_views_per_24h": _percentile(values, 0.90),
        "largest_channel_view_share": round(largest_channel / total_views, 4) if total_views else None,
        "largest_video_view_share": round(largest_video / total_views, 4) if total_views else None,
        "common_observed_duration_range_seconds": {
            "min": min(durations) if durations else None,
            "max": max(durations) if durations else None,
        },
    }


def _signal_label(metrics: Mapping[str, Any]) -> tuple[str, str]:
    videos = int(metrics.get("recent_video_count") or 0)
    channels = int(metrics.get("distinct_channel_count") or 0)
    channel_share = metrics.get("largest_channel_view_share")
    video_share = metrics.get("largest_video_view_share")
    p90 = metrics.get("p90_views_per_24h") or 0
    if isinstance(video_share, (int, float)) and video_share >= 0.65 and p90 >= 50000:
        return "SINGLE_VIDEO_SPIKE", "Đột biến ở một số video"
    if isinstance(channel_share, (int, float)) and channel_share >= 0.65 and p90 >= 50000:
        return "CONCENTRATED_CHANNEL_SIGNAL", "Nhiều lượt xem nhưng tập trung"
    if videos < 3 or channels < 2:
        return "SMALL_SAMPLE", "Mẫu còn nhỏ"
    return "RECENT_SIGNAL_ONLY", "Có tín hiệu gần đây"


def _channels_for_group(videos: Sequence[Mapping[str, Any]], channel_details: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for video in videos:
        channel_id = str(video.get("channel_id") or "")
        if channel_id:
            grouped.setdefault(channel_id, []).append(video)
    result = []
    for channel_id, items in sorted(grouped.items()):
        origins = sorted({origin for video in items for origin in _video_origins(video)})
        aggregate = _aggregate(items)
        details = channel_details.get(channel_id, {})
        repeated = len(items) >= 2 or len(origins) >= 2
        result.append(
            {
                "channel_id": channel_id,
                "channel_name": str(details.get("title") or items[0].get("channel_title") or channel_id),
                "observed_language": details.get("language") or items[0].get("language"),
                "public_channel_metadata": {
                    "published_at": details.get("published_at"),
                    "subscriber_count_public": details.get("subscriber_count"),
                    "video_count_public": details.get("video_count"),
                    "view_count_public": details.get("view_count"),
                },
                "related_video_count": len(items),
                "distinct_origin_count": len(origins),
                "latest_related_publication": max(str(item.get("published_at") or "") for item in items),
                "recent_publishing_cadence": "REPEATED_IN_SNAPSHOT" if len(items) >= 2 else "SINGLE_OBSERVED_VIDEO",
                "median_public_views_per_24h": aggregate["median_views_per_24h"],
                "observed_duration_range_seconds": aggregate["common_observed_duration_range_seconds"],
                "relevant_recent_videos": [str(item.get("video_id")) for item in items],
                "relation_evidence": {
                    "repeated_relevance": repeated,
                    "origins": origins,
                    "minimum_evidence_met": repeated,
                    "subscriber_only_classification": False,
                },
                "system_label": "Kênh liên quan cần owner xem xét",
                "owner_classification": None,
                "data_limitations": [
                    "Public metadata only.",
                    "The system does not finalize competitor role automatically.",
                ],
            }
        )
    return result


def _group_candidates(scope: Mapping[str, Any], videos: Sequence[Mapping[str, Any]], channel_details: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    market = scope["market"]["code"]
    language_family = SUPPORTED_MARKETS[market]["language_family"]
    candidates: list[dict[str, Any]] = []
    by_query: dict[str, list[Mapping[str, Any]]] = {}
    for video in videos:
        for origin in _video_origins(video):
            if origin.startswith("query:"):
                by_query.setdefault(origin.removeprefix("query:"), []).append(video)
    query_display = {item["query"]: item for item in scope.get("query_families", [])}
    for query, items in sorted(by_query.items()):
        candidates.append(_candidate_from_group(scope, f"query:{query}", query, "OWNER_CONFIRMED_QUERY_FAMILY", [query], items, channel_details, query_display.get(query, {})))
    term_index: dict[str, list[Mapping[str, Any]]] = {}
    for video in videos:
        for term in _candidate_terms(video, language_family):
            term_index.setdefault(term, []).append(video)
    for term, items in sorted(term_index.items()):
        unique_videos = {str(item.get("video_id")) for item in items}
        unique_channels = {str(item.get("channel_id")) for item in items if item.get("channel_id")}
        if len(unique_videos) >= 3 and len(unique_channels) >= 2:
            candidates.append(_candidate_from_group(scope, f"term:{term}", term, "DETERMINISTIC_TITLE_TAG_TERM_GROUP", [term], items, channel_details, {}))
    seen: set[str] = set()
    unique = []
    for candidate in candidates:
        if candidate["candidate_id"] in seen:
            continue
        seen.add(candidate["candidate_id"])
        unique.append(candidate)
    return sorted(unique, key=lambda item: (-item["metrics"]["recent_video_count"], item["provisional_label"]))


def _candidate_from_group(
    scope: Mapping[str, Any],
    key: str,
    label: str,
    rule: str,
    terms: Sequence[str],
    raw_items: Sequence[Mapping[str, Any]],
    channel_details: Mapping[str, Mapping[str, Any]],
    query_record: Mapping[str, Any],
) -> dict[str, Any]:
    videos = list({str(item.get("video_id")): item for item in raw_items if item.get("video_id")}.values())
    metrics = _aggregate(videos)
    signal_key, signal_label = _signal_label(metrics)
    origins = sorted({origin for item in videos for origin in _video_origins(item)})
    candidate_id = deterministic_id("niche_radar_candidate", scope["scope_checksum"], key)
    candidate = {
        "schema_name": CANDIDATE_SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "candidate_id": candidate_id,
        "provisional_label": label,
        "market": scope["market"],
        "observation_window_days": scope["observation_window_days"],
        "metrics": metrics,
        "query_or_chart_origin_count": len(origins),
        "query_or_chart_origins": origins,
        "evidence_confidence": {
            "key": signal_key,
            "owner_label": signal_label,
            "based_only_on_sample_coverage": True,
        },
        "radar_reason": f"{rule} with {metrics['recent_video_count']} observed videos and {metrics['distinct_channel_count']} channels.",
        "sample_limitation": "Radar là một mẫu quan sát có phạm vi, không phải toàn bộ thị trường YouTube.",
        "grouping_rule": rule,
        "supporting_terms": list(terms),
        "supporting_videos": [str(item.get("video_id")) for item in videos],
        "supporting_channels": sorted({str(item.get("channel_id")) for item in videos if item.get("channel_id")}),
        "source_query_family": query_record.get("query"),
        "channel_candidates": _channels_for_group(videos, channel_details),
        "recommendation": None,
        "opportunity_score": None,
    }
    validate_niche_record(candidate)
    return candidate


class OfficialYouTubeNicheRadarAdapter:
    """Bounded official YouTube Data API adapter used only after owner confirmation."""

    def __init__(self, client: Any):
        self.client = client
        self.search_query_requests = 0
        self.standard_requests = 0
        self.retries = 0

    def collect(self, scope: Mapping[str, Any]) -> dict[str, Any]:
        market = scope["market"]
        videos_by_id: dict[str, dict[str, Any]] = {}
        if scope["scope_mode"] in {"REGIONAL_POPULAR", "COMBINED"}:
            payload = self.client.get(
                "videos",
                part="snippet,contentDetails,statistics",
                chart="mostPopular",
                regionCode=market["regionCode"],
                maxResults=min(50, int(scope["max_results_boundary"])),
            )
            self.standard_requests += 1
            for item in payload.get("items", []):
                video = _video_from_youtube_item(item, ["chart:regional_popular"])
                videos_by_id[video["video_id"]] = video
        for query in scope.get("query_families", []):
            payload = self.client.get(
                "search",
                part="snippet",
                type="video",
                q=query["query"],
                maxResults=query["maximum_results"],
                regionCode=market["regionCode"],
                relevanceLanguage=market["relevanceLanguage"],
            )
            self.search_query_requests += 1
            ids = [
                item.get("id", {}).get("videoId")
                for item in payload.get("items", [])
                if isinstance(item, Mapping) and isinstance(item.get("id"), Mapping)
            ]
            ids = [str(item) for item in ids if item]
            if ids:
                detail = self.client.get(
                    "videos",
                    part="snippet,contentDetails,statistics",
                    id=",".join(ids[:50]),
                    maxResults=len(ids[:50]),
                )
                self.standard_requests += 1
                for item in detail.get("items", []):
                    video = _video_from_youtube_item(item, [f"query:{query['query']}"])
                    if video["video_id"] in videos_by_id:
                        videos_by_id[video["video_id"]]["origins"].append(f"query:{query['query']}")
                    else:
                        videos_by_id[video["video_id"]] = video
        channel_ids = sorted({item["channel_id"] for item in videos_by_id.values() if item.get("channel_id")})
        channels: dict[str, dict[str, Any]] = {}
        if channel_ids:
            payload = self.client.get(
                "channels",
                part="snippet,statistics",
                id=",".join(channel_ids[:50]),
                maxResults=len(channel_ids[:50]),
            )
            self.standard_requests += 1
            for item in payload.get("items", []):
                channels[str(item.get("id") or "")] = _channel_from_youtube_item(item)
        return {
            "videos": list(videos_by_id.values()),
            "channels": channels,
            "counters": {
                "search_query_requests": self.search_query_requests,
                "search_query_quota_units": self.search_query_requests,
                "standard_requests": self.standard_requests,
                "standard_quota_units": self.standard_requests,
                "retries": self.retries,
            },
        }


def _video_from_youtube_item(item: Mapping[str, Any], origins: Sequence[str]) -> dict[str, Any]:
    snippet = item.get("snippet") if isinstance(item.get("snippet"), Mapping) else {}
    stats = item.get("statistics") if isinstance(item.get("statistics"), Mapping) else {}
    details = item.get("contentDetails") if isinstance(item.get("contentDetails"), Mapping) else {}
    duration_seconds = _duration_from_iso8601(str(details.get("duration") or ""))
    tags = snippet.get("tags") if isinstance(snippet.get("tags"), list) else []
    return {
        "video_id": str(item.get("id") or ""),
        "title": str(snippet.get("title") or ""),
        "channel_id": str(snippet.get("channelId") or ""),
        "channel_title": str(snippet.get("channelTitle") or ""),
        "published_at": str(snippet.get("publishedAt") or ""),
        "view_count": stats.get("viewCount"),
        "duration_seconds": duration_seconds,
        "tags": [str(tag) for tag in tags],
        "category_id": str(snippet.get("categoryId") or ""),
        "language": snippet.get("defaultLanguage") or snippet.get("defaultAudioLanguage"),
        "origins": list(origins),
    }


def _channel_from_youtube_item(item: Mapping[str, Any]) -> dict[str, Any]:
    snippet = item.get("snippet") if isinstance(item.get("snippet"), Mapping) else {}
    stats = item.get("statistics") if isinstance(item.get("statistics"), Mapping) else {}
    return {
        "title": str(snippet.get("title") or ""),
        "published_at": snippet.get("publishedAt"),
        "subscriber_count": stats.get("subscriberCount"),
        "video_count": stats.get("videoCount"),
        "view_count": stats.get("viewCount"),
        "language": snippet.get("defaultLanguage"),
    }


def _duration_from_iso8601(value: str) -> int | None:
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value)
    if not match:
        return None
    hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


class NicheRadarService:
    def __init__(self, root: Path | str, *, clock: Callable[[], datetime] = utc_now):
        self.root = Path(root)
        self.clock = clock

    @property
    def snapshot_root(self) -> Path:
        return self.root / "niche_radar" / "snapshots"

    @property
    def watchlist_root(self) -> Path:
        return self.root / "niche_radar" / "watchlists"

    def preview_scope(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        scope = normalize_scope(payload)
        return {
            "scope": scope,
            "authorization": {
                "confirmation_required": True,
                "confirmation_phrase": CONFIRMATION,
                "provider_dispatch_default": "DISABLED",
                "no_analysis_declaration": scope["no_analysis_declaration"],
            },
        }

    def create_snapshot(
        self,
        payload: Mapping[str, Any],
        *,
        provider: Any,
        confirmation: str,
    ) -> dict[str, Any]:
        if confirmation != CONFIRMATION:
            raise NicheRadarError("NICHE_RADAR_CONFIRMATION_REQUIRED", f"Type exactly {CONFIRMATION}.", 409)
        scope = normalize_scope(payload)
        collected = provider.collect(scope)
        snapshot = self._snapshot_from_collection(scope, collected)
        path = self._snapshot_path(snapshot["snapshot_id"])
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
        atomic_write_json(path, snapshot, fsync=True)
        return snapshot

    def _snapshot_from_collection(self, scope: Mapping[str, Any], collected: Mapping[str, Any]) -> dict[str, Any]:
        snapshot_time = self.clock().astimezone(timezone.utc)
        cutoff = snapshot_time - timedelta(days=int(scope["observation_window_days"]))
        include_shorts = bool(scope["include_shorts"])
        duration_filter = str(scope["duration_filter"])
        videos = []
        excluded = []
        seen: set[str] = set()
        for raw in collected.get("videos", []):
            if not isinstance(raw, Mapping):
                continue
            video_id = str(raw.get("video_id") or "")
            if not video_id or video_id in seen:
                continue
            seen.add(video_id)
            published = _parse_time(raw.get("published_at"))
            seconds = raw.get("duration_seconds")
            seconds_int = int(seconds) if isinstance(seconds, (int, float)) else None
            if seconds_int is not None and seconds_int <= 60 and not include_shorts:
                excluded.append({"video_id": video_id, "reason": "SHORTS_EXCLUDED"})
                continue
            if seconds_int is not None and not _matches_duration(seconds_int, duration_filter):
                excluded.append({"video_id": video_id, "reason": "DURATION_FILTER_EXCLUDED"})
                continue
            if published is not None and published < cutoff:
                excluded.append({"video_id": video_id, "reason": "OUTSIDE_OBSERVATION_WINDOW"})
                continue
            video = {
                "video_id": video_id,
                "title": str(raw.get("title") or ""),
                "channel_id": str(raw.get("channel_id") or ""),
                "channel_title": str(raw.get("channel_title") or ""),
                "published_at": str(raw.get("published_at") or ""),
                "view_count": raw.get("view_count"),
                "duration_seconds": seconds_int,
                "duration_bucket": _duration_bucket(seconds_int),
                "tags": [str(tag) for tag in raw.get("tags", [])] if isinstance(raw.get("tags"), list) else [],
                "category_id": str(raw.get("category_id") or ""),
                "language": raw.get("language"),
                "origins": _video_origins(raw),
            }
            video["momentum_metrics"] = _metric_record(video, snapshot_time)
            videos.append(video)
            if len(videos) >= int(scope["max_results_boundary"]):
                break
        channels = collected.get("channels") if isinstance(collected.get("channels"), Mapping) else {}
        channel_details = {str(key): value for key, value in channels.items() if isinstance(value, Mapping)}
        candidates = _group_candidates(scope, videos, channel_details)
        counters = collected.get("counters") if isinstance(collected.get("counters"), Mapping) else {}
        identity = {
            "scope_checksum": scope["scope_checksum"],
            "snapshot_time": iso(snapshot_time),
            "videos": [video["video_id"] for video in videos],
            "candidates": [candidate["candidate_id"] for candidate in candidates],
        }
        snapshot = {
            "schema_name": SNAPSHOT_SCHEMA,
            "schema_version": SCHEMA_VERSION,
            "snapshot_id": deterministic_id("niche_radar_snapshot", _sha(identity)),
            "scope": _json_copy(scope),
            "scope_checksum": scope["scope_checksum"],
            "market": scope["market"],
            "snapshot_time": iso(snapshot_time),
            "official_request_count": int(counters.get("search_query_requests", 0) or 0) + int(counters.get("standard_requests", 0) or 0),
            "quota": {
                "search_query_requests": int(counters.get("search_query_requests", 0) or 0),
                "search_query_quota_units": int(counters.get("search_query_quota_units", counters.get("search_query_requests", 0)) or 0),
                "standard_requests": int(counters.get("standard_requests", 0) or 0),
                "standard_quota_units": int(counters.get("standard_quota_units", counters.get("standard_requests", 0)) or 0),
                "retries": int(counters.get("retries", 0) or 0),
                "connection_lifetime_counters_excluded": True,
            },
            "videos": videos,
            "excluded_videos": excluded,
            "channels": channel_details,
            "candidates": candidates,
            "candidate_count": len(candidates),
            "comparison_state": "RECENT_SIGNAL_ONLY",
            "comparison_owner_label": "Có tín hiệu gần đây",
            "no_analysis_declaration": {
                "ai_model_called": False,
                "embedding_called": False,
                "llm_clustering": False,
                "recommendation_generated": False,
                "monetization_estimated": False,
                "pack_created": False,
                "workspace_created": False,
                "chatgpt_handoff_created": False,
                "production_package_created": False,
            },
            "limitations": [
                "Radar là một mẫu quan sát có phạm vi, không phải toàn bộ thị trường YouTube.",
                "regionCode and relevanceLanguage are collection context only.",
                "Views per 24h is derived from public view count and video age at snapshot time, not true historical velocity.",
            ],
            "immutable": True,
        }
        validate_niche_record(snapshot)
        return snapshot

    def _snapshot_path(self, snapshot_id: str) -> Path:
        return self.snapshot_root / f"{snapshot_id.replace(':', '_')}.json"

    def get_snapshot(self, snapshot_id: str) -> dict[str, Any]:
        path = self._snapshot_path(snapshot_id)
        if not path.is_file():
            raise NicheRadarError("NICHE_RADAR_SNAPSHOT_NOT_FOUND", "Snapshot was not found.", 404)
        return json.loads(path.read_text(encoding="utf-8"))

    def compare_snapshots(self, snapshots: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        if not snapshots:
            raise NicheRadarError("NICHE_RADAR_COMPARISON_EMPTY", "At least one snapshot is required.")
        checksums = [str(item.get("scope_checksum") or "") for item in snapshots]
        comparable = len(set(checksums)) == 1
        if not comparable:
            comparison = {
                "schema_name": COMPARISON_SCHEMA,
                "schema_version": SCHEMA_VERSION,
                "comparison_id": deterministic_id("niche_radar_comparison", *checksums),
                "scope_checksum": None,
                "comparable": False,
                "comparison_state": "INCOMPATIBLE_SCOPE_NEW_SERIES",
                "owner_label": "Chưa đủ snapshot có cùng phạm vi",
                "series_reset_visible": True,
                "reason": "Important collection dimensions differ; a new comparison series begins.",
                "snapshot_ids": [str(item.get("snapshot_id")) for item in snapshots],
            }
            validate_niche_record(comparison)
            return comparison
        state, label = self._comparison_label(snapshots)
        comparison = {
            "schema_name": COMPARISON_SCHEMA,
            "schema_version": SCHEMA_VERSION,
            "comparison_id": deterministic_id("niche_radar_comparison", checksums[0], len(snapshots), *(str(item.get("snapshot_id")) for item in snapshots)),
            "scope_checksum": checksums[0],
            "comparable": True,
            "comparison_state": state,
            "owner_label": label,
            "series_reset_visible": False,
            "reason": "Descriptive comparable-snapshot label only; not a prediction.",
            "snapshot_ids": [str(item.get("snapshot_id")) for item in snapshots],
        }
        validate_niche_record(comparison)
        return comparison

    @staticmethod
    def _comparison_label(snapshots: Sequence[Mapping[str, Any]]) -> tuple[str, str]:
        if len(snapshots) == 1:
            return "RECENT_SIGNAL_ONLY", "Có tín hiệu gần đây"
        if len(snapshots) == 2:
            return "COMPARISON_AVAILABLE_DIRECTION_UNCONFIRMED", "Đã có thay đổi để so sánh, chưa đủ lịch sử để kết luận xu hướng"
        medians = []
        for snapshot in snapshots:
            candidate_medians = [
                item.get("metrics", {}).get("median_views_per_24h")
                for item in snapshot.get("candidates", [])
                if isinstance(item, Mapping) and item.get("metrics", {}).get("median_views_per_24h") is not None
            ]
            medians.append(max(candidate_medians) if candidate_medians else 0)
        first, last = medians[0], medians[-1]
        if last > first * 1.10:
            return "RISING_OBSERVED", "Tín hiệu quan sát đang tăng"
        if last < first * 0.90:
            return "DECLINING_OBSERVED", "Tín hiệu quan sát đang giảm"
        return "STABLE_OBSERVED", "Tín hiệu quan sát tương đối ổn định"

    def save_watchlist(
        self,
        snapshot: Mapping[str, Any],
        *,
        candidate_id: str,
        owner_label: str,
        channel_decisions: Sequence[Mapping[str, Any]],
    ) -> dict[str, Any]:
        candidate = next((item for item in snapshot.get("candidates", []) if item.get("candidate_id") == candidate_id), None)
        if not isinstance(candidate, Mapping):
            raise NicheRadarError("NICHE_RADAR_CANDIDATE_NOT_FOUND", "Candidate was not found.", 404)
        decisions = []
        for raw in channel_decisions:
            role = str(raw.get("role") or "")
            if role not in OWNER_CHANNEL_ROLES:
                raise NicheRadarError("NICHE_RADAR_OWNER_ROLE_INVALID", "Owner channel role is invalid.")
            rationale = _text(raw.get("rationale"), "Classification rationale", maximum=500, minimum=4)
            decisions.append(
                {
                    "channel_id": _text(raw.get("channel_id"), "Channel ID", maximum=80),
                    "role": role,
                    "owner_label": OWNER_CHANNEL_ROLES[role],
                    "rationale": rationale,
                    "recorded_at": iso(self.clock()),
                }
            )
        now = iso(self.clock())
        record = {
            "schema_name": WATCHLIST_SCHEMA,
            "schema_version": SCHEMA_VERSION,
            "watchlist_id": deterministic_id("niche_watchlist", str(snapshot.get("snapshot_id")), candidate_id, owner_label),
            "snapshot_id": snapshot.get("snapshot_id"),
            "scope_checksum": snapshot.get("scope_checksum"),
            "market": snapshot.get("market"),
            "candidate_id": candidate_id,
            "owner_confirmed_label": _text(owner_label, "Owner label", maximum=120),
            "source_queries": candidate.get("query_or_chart_origins", []),
            "channel_decisions": decisions,
            "competitor_watchlist": {
                "schema_name": COMPETITOR_WATCHLIST_SCHEMA,
                "schema_version": SCHEMA_VERSION,
                "channels": [item for item in decisions if item["role"] != "NOT_RELEVANT"],
                "automatic_competitor_classification": False,
            },
            "audit_history": [
                {
                    "event": "OWNER_WATCHLIST_SAVED",
                    "recorded_at": now,
                    "snapshot_mutated": False,
                }
            ],
            "created_at": now,
            "updated_at": now,
        }
        validate_niche_record(record)
        path = self.watchlist_root / f"{record['watchlist_id'].replace(':', '_')}.json"
        atomic_write_json(path, record, fsync=True)
        return record


def owner_organization_event(snapshot: Mapping[str, Any], action: str, candidate_ids: Sequence[str], *, label: str | None = None) -> dict[str, Any]:
    allowed = {"RENAME", "MERGE", "SPLIT", "EXCLUDE"}
    if action not in allowed:
        raise NicheRadarError("NICHE_RADAR_OWNER_ORGANIZATION_INVALID", "Owner organization action is invalid.")
    return {
        "schema_name": "niche_radar_owner_organization_event",
        "schema_version": SCHEMA_VERSION,
        "event_id": deterministic_id("niche_owner_event", str(snapshot.get("snapshot_id")), action, *candidate_ids, label or ""),
        "snapshot_id": snapshot.get("snapshot_id"),
        "candidate_ids": list(candidate_ids),
        "action": action,
        "owner_label": label,
        "snapshot_mutated": False,
        "changes_immutable_source_snapshot": False,
    }


def validate_niche_record(record: Mapping[str, Any]) -> None:
    validate_no_secret_fields(record)
    schema = record.get("schema_name")
    if schema in {
        SCOPE_SCHEMA,
        SNAPSHOT_SCHEMA,
        CANDIDATE_SCHEMA,
        COMPARISON_SCHEMA,
        WATCHLIST_SCHEMA,
        COMPETITOR_WATCHLIST_SCHEMA,
        METRIC_SCHEMA,
        "niche_radar_owner_organization_event",
    }:
        if record.get("schema_version") != SCHEMA_VERSION:
            raise NicheRadarError("NICHE_RADAR_SCHEMA_INVALID", "Unsupported Niche Radar schema version.", 500)
        return
    raise NicheRadarError("NICHE_RADAR_SCHEMA_INVALID", "Unsupported Niche Radar schema.", 500)


def synthetic_provider_fixture(market: str, *, multiplier: float = 1.0, scope_tag: str = "base") -> Any:
    class FixtureProvider:
        def __init__(self) -> None:
            self.request_count = 0

        def collect(self, scope: Mapping[str, Any]) -> dict[str, Any]:
            self.request_count += 1
            videos, channels = _synthetic_inventory(market, multiplier=multiplier, scope_tag=scope_tag)
            search_queries = len(scope.get("query_families", []))
            standard = 2 + (1 if scope["scope_mode"] in {"REGIONAL_POPULAR", "COMBINED"} else 0)
            return {
                "videos": videos,
                "channels": channels,
                "counters": {
                    "search_query_requests": search_queries,
                    "search_query_quota_units": search_queries,
                    "standard_requests": standard,
                    "standard_quota_units": standard,
                    "retries": 0,
                },
            }

    return FixtureProvider()


def _synthetic_inventory(market: str, *, multiplier: float, scope_tag: str) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    if market.upper() == "KR":
        channels = {
            "UCKR001": {"title": "역사 다큐랩", "language": "ko", "video_count": 80, "subscriber_count": 50000, "view_count": 8000000},
            "UCKR002": {"title": "경제초고수", "language": None, "video_count": 120, "subscriber_count": 90000, "view_count": 15000000},
            "UCKR003": {"title": "미스터리 기록관", "language": "ko", "video_count": 40, "subscriber_count": 15000, "view_count": 1200000},
            "UCKR004": {"title": "건강 노트", "language": "ko", "video_count": 60, "subscriber_count": 22000, "view_count": 1800000},
        }
        videos = [
            _v("kr01", "전쟁 역사 다큐 전략 분석", "UCKR001", "역사 다큐랩", 120000, 900, 2, ["역사", "다큐", "전략"], ["query:역사 다큐멘터리", "chart:regional_popular"], multiplier),
            _v("kr02", "고대 왕국 역사 다큐 이야기", "UCKR003", "미스터리 기록관", 62000, 1300, 5, ["역사", "다큐"], ["query:역사 다큐멘터리"], multiplier),
            _v("kr03", "한국 전쟁 역사 해설", "UCKR001", "역사 다큐랩", 98000, 1100, 8, ["역사", "전쟁"], ["query:역사 다큐멘터리"], multiplier),
            _v("kr04", "AI 투자 재테크 실험", "UCKR002", "경제초고수", 240000, 700, 3, ["재테크", "인공지능"], ["query:재테크", "chart:regional_popular"], multiplier),
            _v("kr05", "재테크 인공지능 뉴스", "UCKR002", "경제초고수", 210000, 600, 4, ["재테크", "인공지능"], ["query:재테크"], multiplier),
            _v("kr06", "미스터리 사건 기록", "UCKR003", "미스터리 기록관", 180000, 60, 1, ["미스터리"], ["query:미스터리"], multiplier),
            _v("kr07", "건강 루틴 짧은 영상", "UCKR004", "건강 노트", 20000, 45, 2, [], ["query:건강"], multiplier),
            _v("kr_future", "미래 공개 예정 역사", "UCKR001", "역사 다큐랩", 50000, 800, -2, ["역사"], ["query:역사 다큐멘터리"], multiplier),
        ]
        return videos, channels
    channels = {
        "UCUS001": {"title": "Archive Mechanics", "language": "en", "video_count": 95, "subscriber_count": 120000, "view_count": 20000000},
        "UCUS002": {"title": "War Room Maps", "language": "en", "video_count": 60, "subscriber_count": 80000, "view_count": 9000000},
        "UCUS003": {"title": "Finance Signal Lab", "language": "en", "video_count": 110, "subscriber_count": 140000, "view_count": 25000000},
        "UCUS004": {"title": "Mystery Briefs", "language": "en", "video_count": 35, "subscriber_count": 26000, "view_count": 3100000},
        "UCUS005": {"title": "Small Sample Studio", "language": "en", "video_count": 12, "subscriber_count": 5000, "view_count": 200000},
    }
    videos = [
        _v("us01", "Military history documentary logistics", "UCUS001", "Archive Mechanics", 125000, 1400, 3, ["history", "documentary", "logistics"], ["query:history documentary", "chart:regional_popular"], multiplier),
        _v("us02", "Ancient engineering history documentary", "UCUS002", "War Room Maps", 91000, 1700, 4, ["history", "engineering"], ["query:history documentary"], multiplier),
        _v("us03", "Forgotten war logistics explained", "UCUS001", "Archive Mechanics", 88000, 1200, 6, [], ["query:history documentary"], multiplier),
        _v("us04", "Battle maps military history", "UCUS002", "War Room Maps", 77000, 950, 8, ["military", "history"], ["query:history documentary"], multiplier),
        _v("us05", "AI personal finance automation", "UCUS003", "Finance Signal Lab", 310000, 420, 2, ["finance", "artificial intelligence"], ["query:personal finance"], multiplier),
        _v("us06", "Personal finance AI tools", "UCUS003", "Finance Signal Lab", 290000, 440, 5, ["finance", "AI"], ["query:personal finance"], multiplier),
        _v("us07", "One mystery story explodes", "UCUS004", "Mystery Briefs", 420000, 430, 1, ["mystery"], ["query:true crime"], multiplier),
        _v("us08", "Tiny wellness observation", "UCUS005", "Small Sample Studio", 9000, 450, 2, ["wellness"], ["query:wellness"], multiplier),
        _v("us09", "Short history burst", "UCUS001", "Archive Mechanics", 50000, 45, 2, ["history"], ["query:history documentary"], multiplier),
    ]
    if scope_tag != "base":
        videos.append(_v(f"us_extra_{scope_tag}", "Different scope technology review", "UCUS005", "Small Sample Studio", 40000, 1000, 2, ["technology"], [f"query:{scope_tag}"], multiplier))
    return videos, channels


def _v(
    video_id: str,
    title: str,
    channel_id: str,
    channel_title: str,
    views: int,
    duration_seconds: int,
    age_days: int,
    tags: Sequence[str],
    origins: Sequence[str],
    multiplier: float,
) -> dict[str, Any]:
    published = datetime(2026, 7, 29, 12, 0, tzinfo=timezone.utc) - timedelta(days=age_days)
    return {
        "video_id": video_id,
        "title": title,
        "channel_id": channel_id,
        "channel_title": channel_title,
        "published_at": iso(published),
        "view_count": int(views * multiplier),
        "duration_seconds": duration_seconds,
        "tags": list(tags),
        "language": "ko" if channel_id.startswith("UCKR") else "en",
        "origins": list(origins),
    }

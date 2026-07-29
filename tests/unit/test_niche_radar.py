from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from research_system.content_development.legacy import ui_server
from research_system.public_data import MemoryCredentialStore, PublicDataManager
from research_system.public_data.niche_radar import (
    CONFIRMATION,
    NicheRadarError,
    NicheRadarService,
    OfficialYouTubeNicheRadarAdapter,
    normalize_scope,
    owner_organization_event,
    synthetic_provider_fixture,
)


NOW = datetime(2026, 7, 29, 12, 0, tzinfo=timezone.utc)


def service(tmp_path: Path) -> NicheRadarService:
    return NicheRadarService(tmp_path / "radar", clock=lambda: NOW)


def scope_payload(
    market: str = "US",
    *,
    mode: str = "COMBINED",
    queries: list[str] | None = None,
    window: int = 30,
    duration_filter: str = "ANY",
    include_shorts: bool = False,
    max_results: int = 125,
) -> dict:
    return {
        "market": market,
        "scope_mode": mode,
        "query_families": queries if queries is not None else ["history documentary", "personal finance"],
        "observation_window_days": window,
        "duration_filter": duration_filter,
        "include_shorts": include_shorts,
        "max_results_boundary": max_results,
        "search_results_per_query": 25,
        "regional_popular_candidates": 50,
    }


def snapshot(
    tmp_path: Path,
    *,
    market: str = "US",
    multiplier: float = 1.0,
    payload: dict | None = None,
):
    svc = service(tmp_path)
    request = payload or scope_payload(market)
    return svc.create_snapshot(
        request,
        provider=synthetic_provider_fixture(market, multiplier=multiplier),
        confirmation=CONFIRMATION,
    )


@pytest.mark.parametrize(
    ("market", "region", "language", "label"),
    [
        ("US", "US", "en", "Mỹ - nội dung tiếng Anh"),
        ("KR", "KR", "ko", "Hàn Quốc - nội dung tiếng Hàn"),
    ],
)
def test_us_kr_market_scope_isolated_and_owner_labeled(market: str, region: str, language: str, label: str) -> None:
    scope = normalize_scope(scope_payload(market))

    assert scope["market"]["regionCode"] == region
    assert scope["market"]["relevanceLanguage"] == language
    assert scope["market"]["owner_label"] == label
    assert scope["market"]["collection_context_only"] is True
    assert scope["market"]["viewer_country_claim"] is False
    assert scope["market"]["monetization_claim"] is False


@pytest.mark.parametrize(
    ("mode", "queries", "expected_search", "chart"),
    [
        ("REGIONAL_POPULAR", [], 0, "REGIONAL_POPULAR"),
        ("QUERY", ["history documentary"], 1, "NONE"),
        ("COMBINED", ["history documentary", "personal finance"], 2, "REGIONAL_POPULAR"),
    ],
)
def test_scope_modes_keep_query_and_chart_boundaries(mode: str, queries: list[str], expected_search: int, chart: str) -> None:
    scope = normalize_scope(scope_payload("US", mode=mode, queries=queries))

    assert scope["scope_mode"] == mode
    assert scope["chart_scope"] == chart
    assert scope["quota_boundary"]["expected_search_query_calls"] == expected_search
    assert [item["query"] for item in scope["query_families"]] == queries


@pytest.mark.parametrize("window", [7, 30, 90])
def test_publication_windows_are_bounded(window: int) -> None:
    scope = normalize_scope(scope_payload("US", window=window))

    assert scope["observation_window_days"] == window


@pytest.mark.parametrize("duration_filter", ["ANY", "UNDER_8_MIN", "BETWEEN_8_AND_30_MIN", "OVER_30_MIN"])
def test_duration_filters_are_supported(duration_filter: str) -> None:
    scope = normalize_scope(scope_payload("US", duration_filter=duration_filter))

    assert scope["duration_filter"] == duration_filter


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("market", "GB"),
        ("scope_mode", "ALL_MARKET"),
        ("observation_window_days", 14),
        ("duration_filter", "TRENDING"),
        ("max_results_boundary", 0),
        ("max_results_boundary", 126),
        ("search_results_per_query", 0),
        ("search_results_per_query", 26),
        ("regional_popular_candidates", 0),
        ("regional_popular_candidates", 51),
    ],
)
def test_invalid_scope_inputs_are_rejected(field: str, value: object) -> None:
    payload = scope_payload("US")
    payload[field] = value

    with pytest.raises(NicheRadarError):
        normalize_scope(payload)


@pytest.mark.parametrize(
    "queries",
    [
        [],
        ["history", "history"],
        ["one", "two", "three", "four", "five", "six"],
    ],
)
def test_query_confirmation_boundary(queries: list[str]) -> None:
    with pytest.raises(NicheRadarError):
        normalize_scope(scope_payload("US", mode="QUERY", queries=queries))


def test_preview_does_not_dispatch_provider(tmp_path: Path) -> None:
    provider = synthetic_provider_fixture("US")
    preview = service(tmp_path).preview_scope(scope_payload("US"))

    assert provider.request_count == 0
    assert preview["authorization"]["provider_dispatch_default"] == "DISABLED"
    assert preview["authorization"]["confirmation_phrase"] == CONFIRMATION


def test_dispatch_requires_exact_authorization(tmp_path: Path) -> None:
    with pytest.raises(NicheRadarError):
        service(tmp_path).create_snapshot(
            scope_payload("US"),
            provider=synthetic_provider_fixture("US"),
            confirmation="YES",
        )


def test_us_snapshot_contains_broad_concentrated_spike_and_small_sample(tmp_path: Path) -> None:
    result = snapshot(tmp_path, market="US")
    labels = {item["evidence_confidence"]["owner_label"] for item in result["candidates"]}

    assert "Có tín hiệu gần đây" in labels
    assert "Nhiều lượt xem nhưng tập trung" in labels
    assert "Đột biến ở một số video" in labels
    assert "Mẫu còn nhỏ" in labels
    assert result["no_analysis_declaration"]["recommendation_generated"] is False
    assert result["no_analysis_declaration"]["monetization_estimated"] is False
    assert result["no_analysis_declaration"]["pack_created"] is False
    assert result["no_analysis_declaration"]["workspace_created"] is False


def test_kr_snapshot_preserves_hangul_terms_and_unicode_channel_names(tmp_path: Path) -> None:
    result = snapshot(tmp_path, market="KR", payload=scope_payload("KR", queries=["역사 다큐멘터리", "재테크"]))
    text = "\n".join(item["provisional_label"] for item in result["candidates"])
    channel_names = "\n".join(item["channel_name"] for c in result["candidates"] for item in c["channel_candidates"])

    assert "역사" in text or "역사 다큐멘터리" in text
    assert "경제초고수" in channel_names
    assert all(item["market"]["code"] == "KR" for item in result["candidates"])


def test_include_shorts_filter_changes_snapshot_video_set(tmp_path: Path) -> None:
    without_shorts = snapshot(tmp_path, payload=scope_payload("US", include_shorts=False))
    with_shorts = snapshot(tmp_path / "with", payload=scope_payload("US", include_shorts=True))

    assert "us09" not in {item["video_id"] for item in without_shorts["videos"]}
    assert "us09" in {item["video_id"] for item in with_shorts["videos"]}


@pytest.mark.parametrize(
    ("duration_filter", "expected"),
    [
        ("UNDER_8_MIN", {"us05", "us06", "us07", "us08"}),
        ("BETWEEN_8_AND_30_MIN", {"us01", "us02", "us03", "us04"}),
        ("OVER_30_MIN", set()),
    ],
)
def test_duration_filtering(duration_filter: str, expected: set[str], tmp_path: Path) -> None:
    result = snapshot(tmp_path, payload=scope_payload("US", duration_filter=duration_filter, include_shorts=False))

    assert {item["video_id"] for item in result["videos"]} == expected


def test_video_age_calculation_uses_minimum_one_hour(tmp_path: Path) -> None:
    class Provider:
        def collect(self, scope):
            return {
                "videos": [{
                    "video_id": "one_hour",
                    "title": "history documentary",
                    "channel_id": "UC1",
                    "channel_title": "A",
                    "published_at": "2026-07-29T12:00:00Z",
                    "view_count": 100,
                    "duration_seconds": 600,
                    "tags": ["history"],
                    "origins": ["query:history documentary"],
                }],
                "channels": {"UC1": {"title": "A"}},
                "counters": {"search_query_requests": 1, "standard_requests": 1},
            }

    result = service(tmp_path).create_snapshot(scope_payload("US", mode="QUERY", queries=["history documentary"]), provider=Provider(), confirmation=CONFIRMATION)
    metrics = result["videos"][0]["momentum_metrics"]

    assert metrics["age_hours"] == 1
    assert metrics["views_per_24h"] == 2400


def test_future_publication_is_invalid_not_zero(tmp_path: Path) -> None:
    result = snapshot(tmp_path, market="KR", payload=scope_payload("KR", queries=["역사 다큐멘터리"], include_shorts=True))
    future = next(item for item in result["videos"] if item["video_id"] == "kr_future")

    assert future["momentum_metrics"]["valid_for_aggregates"] is False
    assert future["momentum_metrics"]["invalid_reason"] == "FUTURE_PUBLISHED_AT"


def test_missing_view_count_is_invalid_not_zero(tmp_path: Path) -> None:
    class Provider:
        def collect(self, scope):
            return {
                "videos": [{
                    "video_id": "missing_views",
                    "title": "history documentary",
                    "channel_id": "UC1",
                    "channel_title": "A",
                    "published_at": "2026-07-28T12:00:00Z",
                    "view_count": None,
                    "duration_seconds": 600,
                    "tags": ["history"],
                    "origins": ["query:history documentary"],
                }],
                "channels": {"UC1": {"title": "A"}},
                "counters": {"search_query_requests": 1, "standard_requests": 1},
            }

    result = service(tmp_path).create_snapshot(scope_payload("US", mode="QUERY", queries=["history documentary"]), provider=Provider(), confirmation=CONFIRMATION)

    assert result["videos"][0]["momentum_metrics"]["invalid_reason"] == "PUBLIC_VIEW_COUNT_MISSING"


def test_median_p75_p90_are_robust_statistics(tmp_path: Path) -> None:
    result = snapshot(tmp_path, payload=scope_payload("US", mode="QUERY", queries=["history documentary"], include_shorts=False))
    candidate = next(item for item in result["candidates"] if item["source_query_family"] == "history documentary")

    assert candidate["metrics"]["median_views_per_24h"] is not None
    assert candidate["metrics"]["p75_views_per_24h"] >= candidate["metrics"]["median_views_per_24h"]
    assert candidate["metrics"]["p90_views_per_24h"] >= candidate["metrics"]["p75_views_per_24h"]
    assert "mean_views_per_24h" not in candidate["metrics"]


@pytest.mark.parametrize(
    ("candidate_label", "expected_key"),
    [
        ("personal finance", "CONCENTRATED_CHANNEL_SIGNAL"),
        ("true crime", "SINGLE_VIDEO_SPIKE"),
        ("wellness", "SMALL_SAMPLE"),
    ],
)
def test_concentration_and_sample_labels(candidate_label: str, expected_key: str, tmp_path: Path) -> None:
    result = snapshot(tmp_path, payload=scope_payload("US", queries=["history documentary", "personal finance", "true crime", "wellness"], include_shorts=False))
    candidate = next(item for item in result["candidates"] if item["source_query_family"] == candidate_label)

    assert candidate["evidence_confidence"]["key"] == expected_key
    assert candidate["opportunity_score"] is None
    assert candidate["recommendation"] is None


def test_query_family_candidate_can_exist_with_small_support(tmp_path: Path) -> None:
    result = snapshot(tmp_path, payload=scope_payload("US", queries=["wellness"]))
    candidate = next(item for item in result["candidates"] if item["source_query_family"] == "wellness")

    assert candidate["grouping_rule"] == "OWNER_CONFIRMED_QUERY_FAMILY"
    assert candidate["metrics"]["recent_video_count"] == 1


def test_automatic_term_group_requires_video_and_channel_support(tmp_path: Path) -> None:
    result = snapshot(tmp_path, payload=scope_payload("US", queries=["history documentary"]))
    term_candidates = [item for item in result["candidates"] if item["grouping_rule"] == "DETERMINISTIC_TITLE_TAG_TERM_GROUP"]

    assert term_candidates
    assert all(item["metrics"]["recent_video_count"] >= 3 for item in term_candidates)
    assert all(item["metrics"]["distinct_channel_count"] >= 2 for item in term_candidates)


def test_candidate_provenance_keeps_origins_terms_videos_channels(tmp_path: Path) -> None:
    result = snapshot(tmp_path, payload=scope_payload("US", queries=["history documentary"]))
    candidate = next(item for item in result["candidates"] if item["source_query_family"] == "history documentary")

    assert candidate["query_or_chart_origins"]
    assert candidate["supporting_videos"]
    assert candidate["supporting_channels"]
    assert candidate["sample_limitation"].startswith("Radar là một mẫu")


def test_channel_candidates_need_repeated_relevance_not_subscribers(tmp_path: Path) -> None:
    result = snapshot(tmp_path, payload=scope_payload("US", queries=["history documentary"]))
    candidate = next(item for item in result["candidates"] if item["source_query_family"] == "history documentary")
    channel = next(item for item in candidate["channel_candidates"] if item["channel_id"] == "UCUS001")

    assert channel["relation_evidence"]["minimum_evidence_met"] is True
    assert channel["relation_evidence"]["subscriber_only_classification"] is False
    assert channel["system_label"] == "Kênh liên quan cần owner xem xét"
    assert channel["owner_classification"] is None


@pytest.mark.parametrize(
    "role",
    [
        "DIRECT_COMPETITOR_CANDIDATE",
        "PACKAGING_REFERENCE",
        "TOPIC_REFERENCE",
        "NOT_RELEVANT",
        "INSUFFICIENT_INFORMATION",
    ],
)
def test_owner_channel_classification_requires_role_and_rationale(role: str, tmp_path: Path) -> None:
    result = snapshot(tmp_path, payload=scope_payload("US", queries=["history documentary"]))
    candidate = next(item for item in result["candidates"] if item["source_query_family"] == "history documentary")
    watchlist = service(tmp_path / role).save_watchlist(
        result,
        candidate_id=candidate["candidate_id"],
        owner_label="Owner confirmed history niche",
        channel_decisions=[{"channel_id": "UCUS001", "role": role, "rationale": "Owner reviewed repeated relevance."}],
    )

    assert watchlist["schema_name"] == "niche_watchlist"
    assert watchlist["competitor_watchlist"]["automatic_competitor_classification"] is False
    assert watchlist["audit_history"][0]["snapshot_mutated"] is False


def test_watchlist_rejects_missing_rationale(tmp_path: Path) -> None:
    result = snapshot(tmp_path, payload=scope_payload("US", queries=["history documentary"]))
    candidate = result["candidates"][0]

    with pytest.raises(NicheRadarError):
        service(tmp_path / "watch").save_watchlist(
            result,
            candidate_id=candidate["candidate_id"],
            owner_label="History",
            channel_decisions=[{"channel_id": "UCUS001", "role": "TOPIC_REFERENCE", "rationale": ""}],
        )


@pytest.mark.parametrize("action", ["RENAME", "MERGE", "SPLIT", "EXCLUDE"])
def test_owner_organization_events_do_not_mutate_snapshot(action: str, tmp_path: Path) -> None:
    result = snapshot(tmp_path)
    before = result["snapshot_id"]
    event = owner_organization_event(result, action, [result["candidates"][0]["candidate_id"]], label="Owner label")

    assert event["snapshot_mutated"] is False
    assert event["changes_immutable_source_snapshot"] is False
    assert result["snapshot_id"] == before


def test_identical_retry_returns_same_snapshot_bytes(tmp_path: Path) -> None:
    svc = service(tmp_path)
    provider = synthetic_provider_fixture("US")
    first = svc.create_snapshot(scope_payload("US"), provider=provider, confirmation=CONFIRMATION)
    second = svc.create_snapshot(scope_payload("US"), provider=synthetic_provider_fixture("US"), confirmation=CONFIRMATION)

    assert first == second
    assert provider.request_count == 1


@pytest.mark.parametrize(
    ("snapshots_count", "state"),
    [
        (1, "RECENT_SIGNAL_ONLY"),
        (2, "COMPARISON_AVAILABLE_DIRECTION_UNCONFIRMED"),
        (3, "RISING_OBSERVED"),
    ],
)
def test_comparable_snapshot_labels(snapshots_count: int, state: str, tmp_path: Path) -> None:
    payload = scope_payload("US", queries=["history documentary"])
    snaps = [
        snapshot(tmp_path / str(index), multiplier=1.0 + (index * 0.25), payload=payload)
        for index in range(snapshots_count)
    ]
    comparison = service(tmp_path / "compare").compare_snapshots(snaps)

    assert comparison["comparison_state"] == state
    assert comparison["comparable"] is True


@pytest.mark.parametrize(
    ("multipliers", "state"),
    [
        ([1.0, 1.0, 1.0], "STABLE_OBSERVED"),
        ([1.5, 1.2, 0.8], "DECLINING_OBSERVED"),
    ],
)
def test_stable_and_declining_comparison_labels(multipliers: list[float], state: str, tmp_path: Path) -> None:
    payload = scope_payload("US", queries=["history documentary"])
    snaps = [snapshot(tmp_path / str(i), multiplier=value, payload=payload) for i, value in enumerate(multipliers)]

    assert service(tmp_path / "compare").compare_snapshots(snaps)["comparison_state"] == state


def test_incompatible_scope_starts_new_series(tmp_path: Path) -> None:
    first = snapshot(tmp_path / "a", payload=scope_payload("US", queries=["history documentary"]))
    second = snapshot(tmp_path / "b", payload=scope_payload("US", queries=["different technology"], include_shorts=True))

    comparison = service(tmp_path / "compare").compare_snapshots([first, second])

    assert comparison["comparable"] is False
    assert comparison["series_reset_visible"] is True
    assert comparison["comparison_state"] == "INCOMPATIBLE_SCOPE_NEW_SERIES"


def test_market_isolation_never_combines_us_and_kr(tmp_path: Path) -> None:
    us = snapshot(tmp_path / "us", market="US")
    kr = snapshot(tmp_path / "kr", market="KR", payload=scope_payload("KR", queries=["역사 다큐멘터리"]))

    assert us["market"]["code"] == "US"
    assert kr["market"]["code"] == "KR"
    assert us["scope_checksum"] != kr["scope_checksum"]
    assert service(tmp_path / "compare").compare_snapshots([us, kr])["comparable"] is False


def test_lifetime_counters_are_separated_from_scan_cost(tmp_path: Path) -> None:
    result = snapshot(tmp_path, payload=scope_payload("US", queries=["history documentary", "personal finance"]))

    assert result["quota"]["search_query_requests"] == 2
    assert result["quota"]["standard_requests"] >= 2
    assert result["quota"]["connection_lifetime_counters_excluded"] is True


def test_no_pack_workspace_or_chatgpt_handoff_created(tmp_path: Path) -> None:
    result = snapshot(tmp_path)

    assert result["no_analysis_declaration"]["pack_created"] is False
    assert result["no_analysis_declaration"]["workspace_created"] is False
    assert result["no_analysis_declaration"]["chatgpt_handoff_created"] is False
    assert not (tmp_path / "radar" / "market_discovery_packs").exists()
    assert not (tmp_path / "radar" / "research_workspaces").exists()


def test_research_route_preview_and_fake_dispatch_have_no_external_request(tmp_path: Path) -> None:
    manager = PublicDataManager(
        tmp_path / "public",
        credential_store=MemoryCredentialStore("fake"),
        client_factory=lambda _: None,
        clock=lambda: NOW,
    )
    radar = service(tmp_path)
    provider = synthetic_provider_fixture("US")
    context = ui_server.build_app_context(
        root=tmp_path / "runtime",
        public_data_manager=manager,
        niche_radar_service=radar,
        niche_radar_provider=provider,
    )
    status, preview = ui_server.dispatch_v2_request(
        "POST",
        "/api/v2/niche-radar/scope-preview",
        scope_payload("US"),
        context=context,
    )
    status2, created = ui_server.dispatch_v2_request(
        "POST",
        "/api/v2/niche-radar/snapshots",
        {"scope": scope_payload("US"), "confirmation": CONFIRMATION},
        context=context,
    )

    assert status == 200
    assert preview["authorization"]["provider_dispatch_default"] == "DISABLED"
    assert status2 == 201
    assert created["snapshot"]["schema_name"] == "niche_radar_snapshot"
    assert provider.request_count == 1


def test_research_route_accepts_preview_normalized_scope_for_dispatch(tmp_path: Path) -> None:
    manager = PublicDataManager(
        tmp_path / "public",
        credential_store=MemoryCredentialStore("fake"),
        client_factory=lambda _: None,
        clock=lambda: NOW,
    )
    radar = service(tmp_path)
    provider = synthetic_provider_fixture("US")
    context = ui_server.build_app_context(
        root=tmp_path / "runtime",
        public_data_manager=manager,
        niche_radar_service=radar,
        niche_radar_provider=provider,
    )

    _, preview = ui_server.dispatch_v2_request(
        "POST",
        "/api/v2/niche-radar/scope-preview",
        scope_payload("US"),
        context=context,
    )
    status, created = ui_server.dispatch_v2_request(
        "POST",
        "/api/v2/niche-radar/snapshots",
        {"scope": preview["scope"], "confirmation": CONFIRMATION},
        context=context,
    )

    assert status == 201
    assert created["snapshot"]["market"]["code"] == "US"
    assert provider.request_count == 1


def test_official_adapter_uses_supported_youtube_operations_and_context() -> None:
    class FakeClient:
        def __init__(self):
            self.calls = []

        def get(self, resource: str, **params):
            self.calls.append((resource, params))
            if resource == "search":
                return {"items": [{"id": {"videoId": "abc123def45"}}]}
            if resource == "videos":
                return {
                    "items": [{
                        "id": "abc123def45",
                        "snippet": {
                            "title": "History documentary",
                            "channelId": "UC1",
                            "channelTitle": "A",
                            "publishedAt": "2026-07-28T12:00:00Z",
                            "tags": ["history"],
                        },
                        "statistics": {"viewCount": "100"},
                        "contentDetails": {"duration": "PT10M"},
                    }]
                }
            if resource == "channels":
                return {"items": [{"id": "UC1", "snippet": {"title": "A"}, "statistics": {"subscriberCount": "10"}}]}
            return {"items": []}

    scope = normalize_scope(scope_payload("KR", mode="QUERY", queries=["역사 다큐멘터리"]))
    adapter = OfficialYouTubeNicheRadarAdapter(FakeClient())
    adapter.collect(scope)

    search = next(params for resource, params in adapter.client.calls if resource == "search")
    assert search["regionCode"] == "KR"
    assert search["relevanceLanguage"] == "ko"
    assert {resource for resource, _ in adapter.client.calls}.issubset({"search", "videos", "channels"})


@pytest.mark.parametrize(
    "forbidden",
    [
        "Trending",
        "best niche",
        "rpm",
        "CPM",
        "recommend next content",
        "whole market",
        "audience geography",
        "competitor revenue",
    ],
)
def test_forbidden_claims_are_absent_from_snapshot_json(forbidden: str, tmp_path: Path) -> None:
    result = snapshot(tmp_path)

    assert forbidden.casefold() not in str(result).casefold()


@pytest.mark.parametrize(
    "required_key",
    [
        "schema_name",
        "schema_version",
        "scope_checksum",
        "quota",
        "videos",
        "candidates",
        "limitations",
        "no_analysis_declaration",
    ],
)
def test_snapshot_schema_required_keys(required_key: str, tmp_path: Path) -> None:
    result = snapshot(tmp_path)

    assert required_key in result


@pytest.mark.parametrize(
    "required_key",
    [
        "candidate_id",
        "provisional_label",
        "metrics",
        "query_or_chart_origins",
        "evidence_confidence",
        "grouping_rule",
        "supporting_videos",
        "supporting_channels",
        "channel_candidates",
    ],
)
def test_candidate_schema_required_keys(required_key: str, tmp_path: Path) -> None:
    result = snapshot(tmp_path)

    assert required_key in result["candidates"][0]


@pytest.mark.parametrize(
    "metric_key",
    [
        "recent_video_count",
        "distinct_channel_count",
        "median_views_per_24h",
        "p75_views_per_24h",
        "p90_views_per_24h",
        "largest_channel_view_share",
        "largest_video_view_share",
    ],
)
def test_candidate_metric_keys(metric_key: str, tmp_path: Path) -> None:
    result = snapshot(tmp_path)

    assert metric_key in result["candidates"][0]["metrics"]


@pytest.mark.parametrize(
    "channel_key",
    [
        "channel_name",
        "observed_language",
        "public_channel_metadata",
        "related_video_count",
        "distinct_origin_count",
        "latest_related_publication",
        "recent_publishing_cadence",
        "median_public_views_per_24h",
        "observed_duration_range_seconds",
        "relevant_recent_videos",
        "relation_evidence",
        "data_limitations",
    ],
)
def test_channel_candidate_fields(channel_key: str, tmp_path: Path) -> None:
    result = snapshot(tmp_path, payload=scope_payload("US", queries=["history documentary"]))
    candidate = next(item for item in result["candidates"] if item["source_query_family"] == "history documentary")

    assert channel_key in candidate["channel_candidates"][0]

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from research_system.competitor_research.dataset import (
    ChannelRequest,
    DatasetOptions,
    add_channel_baselines,
    extract_channel_reference,
    run_dataset_build,
    select_thumbnails,
    select_transcripts,
)
from research_system.discovery.market_scan import MarketScanOptions, QuerySpec, read_query_specs, run_market_scan
from tests.fixtures.youtube_api_fixture import CHANNEL_ID, TARGET_ID, VIDEOS, FixtureClient


ANCHOR = datetime(2026, 7, 17, 12, tzinfo=timezone.utc)


def market_options(**overrides) -> MarketScanOptions:
    values = {
        "queries": (QuerySpec("fixture", "fixture query"),),
        "published_after": "2026-01-01T00:00:00Z",
        "published_before": "2026-07-17T12:00:00Z",
        "channel_history_uploads": 4,
        "min_duration_seconds": 240,
    }
    values.update(overrides)
    return MarketScanOptions(**values)


def dataset_options(**overrides) -> DatasetOptions:
    values = {
        "channels": (ChannelRequest(f"https://youtube.com/channel/{CHANNEL_ID}"),),
        "videos_per_channel": 3,
        "max_uploads_scanned_per_channel": 10,
        "min_duration_seconds": 240,
    }
    values.update(overrides)
    return DatasetOptions(**values)


def test_market_query_parsing_csv_plain_and_deduplication(tmp_path: Path) -> None:
    csv_path = tmp_path / "queries.csv"
    csv_path.write_text("cluster,query\nHistory,Rome\nhistory,rome\nHistory,Empire\n", encoding="utf-8")
    assert read_query_specs(csv_path) == [QuerySpec("History", "Rome"), QuerySpec("History", "Empire")]
    text_path = tmp_path / "queries.txt"
    text_path.write_text("# comment\nRome\nrome\n", encoding="utf-8")
    assert read_query_specs(text_path) == [QuerySpec("unclustered", "Rome")]


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"queries": ()}, "At least one"),
        ({"pages_per_order": 0}, "pages_per_order"),
        ({"min_duration_seconds": 500, "max_duration_seconds": 400}, "max_duration_seconds"),
        ({"published_after": "2027-01-01T00:00:00Z"}, "published_after"),
    ],
)
def test_market_options_reject_invalid_inputs(overrides: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        market_options(**overrides).validate()


def test_market_legacy_contract_outputs_and_order(tmp_path: Path) -> None:
    paths = run_market_scan(FixtureClient(), market_options(), tmp_path, anchor=ANCHOR, legacy_output=True)
    names = {path.name for path in paths}
    assert names == {
        "run_config.json", "raw_search_hits.csv", "raw_search_hits.json", "videos.csv", "videos.json",
        "channel_history.csv", "channels.csv", "query_summary.csv", "cluster_summary.csv",
        "top_candidates.csv", "api_call_counts.json", "summary.txt",
    }
    videos = json.loads((tmp_path / "videos.json").read_text(encoding="utf-8"))
    assert [row["video_id"] for row in videos] == ["VIDTARGET01"]
    assert videos[0]["duration_seconds"] == 720
    assert "TOP CLUSTERS" in (tmp_path / "summary.txt").read_text(encoding="utf-8")


def test_market_canonical_outputs_validate_and_reuse_topic_scan(tmp_path: Path) -> None:
    paths = run_market_scan(FixtureClient(), market_options(), tmp_path, anchor=ANCHOR)
    assert {path.name for path in paths} == {
        "research_run_manifest.json", "market_candidates.json", "channel_candidates.json",
        "video_candidates.json", "topic_candidates.json",
    }
    assert (tmp_path / "topic_scan_internal" / "research_run_manifest.json").exists()
    manifest = json.loads((tmp_path / "research_run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["run_type"] == "MARKET_SCAN"
    assert manifest["channel_id"] == "multi_channel"


def test_market_schema_incompatible_live_video_id_is_explicit_partial(tmp_path: Path) -> None:
    class LeadingDashVideoIdClient(FixtureClient):
        video_id = "-SZI9tVtYLg"

        def get(self, resource: str, **params):
            if resource == "search":
                return {
                    "items": [
                        {"id": {"videoId": self.video_id}, "snippet": VIDEOS[TARGET_ID]["snippet"]},
                        {"id": {"videoId": TARGET_ID}, "snippet": VIDEOS[TARGET_ID]["snippet"]},
                    ]
                }
            payload = super().get(resource, **params)
            if resource == "videos" and self.video_id in str(params.get("id", "")).split(","):
                video = dict(VIDEOS[TARGET_ID])
                video["id"] = self.video_id
                payload["items"].append(video)
            return payload

    run_market_scan(LeadingDashVideoIdClient(), market_options(), tmp_path, anchor=ANCHOR)
    videos = json.loads((tmp_path / "video_candidates.json").read_text(encoding="utf-8"))
    manifest = json.loads((tmp_path / "research_run_manifest.json").read_text(encoding="utf-8"))
    assert [video["video_id"] for video in videos] == [TARGET_ID]
    assert manifest["run_status"] == "PARTIAL"
    assert manifest["warnings"] == ["VIDEO_ID_OUTSIDE_SCHEMA_1_0_0:-SZI9tVtYLg"]


def test_market_api_failure_writes_failed_manifest(tmp_path: Path) -> None:
    class FailedClient:
        def get(self, resource: str, **params):
            raise TimeoutError("fixture timeout")

    with pytest.raises(TimeoutError):
        run_market_scan(FailedClient(), market_options(), tmp_path, anchor=ANCHOR)
    manifest = json.loads((tmp_path / "research_run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["run_status"] == "FAILED"
    assert manifest["error_summary"]["error_type"] == "TimeoutError"


def _metric_rows() -> list[dict]:
    return [
        {"CHANNEL_ID": "A", "VIDEO_ID": "1", "AGE_DAYS": 10, "VIEWS": 100, "VIEWS_PER_DAY": 10, "LIKES": 10, "COMMENTS": 1, "PUBLISHED_AT": "2026-01-01T00:00:00Z"},
        {"CHANNEL_ID": "A", "VIDEO_ID": "2", "AGE_DAYS": 20, "VIEWS": 200, "VIEWS_PER_DAY": 10, "LIKES": 20, "COMMENTS": 2, "PUBLISHED_AT": "2026-01-02T00:00:00Z"},
        {"CHANNEL_ID": "A", "VIDEO_ID": "3", "AGE_DAYS": 30, "VIEWS": 300, "VIEWS_PER_DAY": 10, "LIKES": 30, "COMMENTS": 3, "PUBLISHED_AT": "2026-01-03T00:00:00Z"},
    ]


def test_dataset_baseline_formula_and_selectors_match_v112() -> None:
    rows = _metric_rows()
    add_channel_baselines(rows, 7)
    assert rows[0]["RECENT_MEDIAN_VIEWS"] == 200
    assert rows[0]["OUTLIER_SCORE"] == .5
    assert rows[2]["OPPORTUNITY_SCORE"] == 1.35
    assert set(select_thumbnails(rows)) == {"1", "2", "3"}
    assert set(select_transcripts(rows)) == {"1", "2", "3"}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("@fixture", ("handle", "fixture")),
        ("https://youtube.com/channel/UC123", ("id", "UC123")),
        ("https://youtube.com/@fixture", ("handle", "fixture")),
        ("https://youtube.com/user/fixture", ("username", "fixture")),
        ("fixture channel", ("search", "fixture channel")),
    ],
)
def test_channel_reference_formats(value: str, expected: tuple[str, str]) -> None:
    assert extract_channel_reference(value) == expected


def test_dataset_canonical_outputs_assets_and_video_probe(tmp_path: Path) -> None:
    paths = run_dataset_build(FixtureClient(), dataset_options(), tmp_path, anchor=ANCHOR)
    assert {path.name for path in paths} == {
        "competitor_channels.json", "competitor_videos.json", "channel_baselines.json",
        "thumbnail_references.json", "transcript_references.json",
        "competitor_dataset_manifest.json", "research_run_manifest.json", "integration_services.json",
    }
    videos = json.loads((tmp_path / "competitor_videos.json").read_text(encoding="utf-8"))
    assert len(videos) == 3
    assert all(row["thumbnail_reference"] for row in videos)
    assert list((tmp_path / "video_probes").glob("*/video_probe.json"))
    dataset_manifest = json.loads((tmp_path / "competitor_dataset_manifest.json").read_text(encoding="utf-8"))
    assert dataset_manifest["public_data_only_disclaimer"]
    assert dataset_manifest["channel_id"] == "multi_channel"


def test_dataset_transcript_reference_and_thumbnail_failure_fallback(tmp_path: Path) -> None:
    def transcript(video_id: str) -> tuple[str, str, str, bool]:
        return f"Transcript for {video_id}", "YOUTUBE_CAPTION", "en", True

    paths = run_dataset_build(
        FixtureClient(), dataset_options(download_transcripts=True), tmp_path,
        anchor=ANCHOR, thumbnail_fetcher=None, transcript_fetcher=transcript,
    )
    assert paths
    videos = json.loads((tmp_path / "competitor_videos.json").read_text(encoding="utf-8"))
    transcripts = json.loads((tmp_path / "transcript_references.json").read_text(encoding="utf-8"))
    assert transcripts
    assert any("transcript_reference" in row for row in videos)
    assert len(videos) == 3
    assert all(path.suffix == ".url" for path in (tmp_path / "thumbnails").iterdir())


def test_asset_failures_keep_records_and_mark_partial(tmp_path: Path) -> None:
    def fail(_: str):
        raise RuntimeError("fixture asset failure")

    run_dataset_build(
        FixtureClient(), dataset_options(download_transcripts=True), tmp_path,
        anchor=ANCHOR, thumbnail_fetcher=fail, transcript_fetcher=fail,
    )
    videos = json.loads((tmp_path / "competitor_videos.json").read_text(encoding="utf-8"))
    manifest = json.loads((tmp_path / "research_run_manifest.json").read_text(encoding="utf-8"))
    assert len(videos) == 3
    assert manifest["run_status"] == "PARTIAL"
    assert any("thumbnail:" in warning for warning in manifest["warnings"])
    assert any("transcript:" in warning for warning in manifest["warnings"])


def test_video_probe_failure_keeps_dataset_and_marks_partial(tmp_path: Path) -> None:
    class ProbeFailedClient(FixtureClient):
        def get(self, resource: str, **params):
            if resource == "videos" and params.get("maxResults") == 1:
                raise TimeoutError("probe-only fixture timeout")
            return super().get(resource, **params)

    run_dataset_build(ProbeFailedClient(), dataset_options(), tmp_path, anchor=ANCHOR)
    videos = json.loads((tmp_path / "competitor_videos.json").read_text(encoding="utf-8"))
    manifest = json.loads((tmp_path / "research_run_manifest.json").read_text(encoding="utf-8"))
    assert len(videos) == 3
    assert manifest["run_status"] == "PARTIAL"
    assert any("video_probe:" in warning for warning in manifest["warnings"])


def test_empty_dataset_writes_failed_manifest(tmp_path: Path) -> None:
    class EmptyClient(FixtureClient):
        def get(self, resource: str, **params):
            if resource == "playlistItems":
                return {"items": []}
            return super().get(resource, **params)

    with pytest.raises(RuntimeError, match="No usable"):
        run_dataset_build(EmptyClient(), dataset_options(), tmp_path, anchor=ANCHOR)
    manifest = json.loads((tmp_path / "research_run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["run_status"] == "FAILED"
    assert manifest["error_summary"]["error_type"] == "CollectionFailed"


def test_dataset_legacy_headers_and_resume_identity(tmp_path: Path) -> None:
    paths = run_dataset_build(FixtureClient(), dataset_options(), tmp_path, anchor=ANCHOR, legacy_output=True)
    assert (tmp_path / "channels.csv") in paths
    assert (tmp_path / "videos.csv") in paths
    assert (tmp_path / "videos.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    assert (tmp_path / "snapshots" / "snapshot_history.csv") in paths
    assert (tmp_path / "snapshots" / "growth.csv") in paths
    resumed = run_dataset_build(
        FixtureClient(), dataset_options(resume=True), tmp_path, anchor=ANCHOR, legacy_output=True
    )
    assert resumed == paths
    with pytest.raises(ValueError, match="checkpoint does not match"):
        run_dataset_build(
            FixtureClient(), dataset_options(resume=True, videos_per_channel=2), tmp_path,
            anchor=ANCHOR, legacy_output=True,
        )


def test_competitor_identity_is_stable_across_operator_workspaces_and_runs(tmp_path: Path) -> None:
    first = tmp_path / "operator_a"
    second = tmp_path / "operator_b"
    run_dataset_build(
        FixtureClient(), dataset_options(operator_channel_id="operator_a"), first, anchor=ANCHOR
    )
    run_dataset_build(
        FixtureClient(), dataset_options(operator_channel_id="operator_b"), second,
        anchor=datetime(2026, 7, 18, 12, tzinfo=timezone.utc),
    )
    channel_a = json.loads((first / "competitor_channels.json").read_text(encoding="utf-8"))[0]
    channel_b = json.loads((second / "competitor_channels.json").read_text(encoding="utf-8"))[0]
    manifest_a = json.loads((first / "research_run_manifest.json").read_text(encoding="utf-8"))
    manifest_b = json.loads((second / "research_run_manifest.json").read_text(encoding="utf-8"))
    assert channel_a["competitor_id"] == channel_b["competitor_id"]
    assert channel_a["research_run_id"] != channel_b["research_run_id"]
    assert manifest_a["channel_id"] == "operator_a"
    assert manifest_b["channel_id"] == "operator_b"


def test_one_operator_can_collect_multiple_competitors(tmp_path: Path) -> None:
    channel_ids = ("UC" + "A" * 22, "UC" + "B" * 22)
    video_ids = ("VIDEOAAAAA1", "VIDEOBBBBB2")
    playlists = ("UPLOADS_A", "UPLOADS_B")

    class TwoChannelClient:
        def get(self, resource: str, **params):
            if resource == "channels":
                channel_id = params["id"]
                index = channel_ids.index(channel_id)
                return {"items": [{
                    "id": channel_id,
                    "snippet": {"title": f"Channel {index}", "publishedAt": "2020-01-01T00:00:00Z"},
                    "contentDetails": {"relatedPlaylists": {"uploads": playlists[index]}},
                    "statistics": {"subscriberCount": "100", "viewCount": "1000", "videoCount": "1", "hiddenSubscriberCount": False},
                }]}
            if resource == "playlistItems":
                index = playlists.index(params["playlistId"])
                return {"items": [{"contentDetails": {"videoId": video_ids[index]}}]}
            if resource == "videos":
                output = []
                for video_id in str(params["id"]).split(","):
                    index = video_ids.index(video_id)
                    output.append({
                        "id": video_id,
                        "snippet": {
                            "title": f"Video {index}", "channelId": channel_ids[index],
                            "channelTitle": f"Channel {index}", "publishedAt": "2026-07-10T12:00:00Z",
                        },
                        "contentDetails": {"duration": "PT10M"},
                        "statistics": {"viewCount": "1000", "likeCount": "10", "commentCount": "1"},
                    })
                return {"items": output}
            raise AssertionError(resource)

    options = DatasetOptions(
        tuple(ChannelRequest(channel_id) for channel_id in channel_ids),
        videos_per_channel=1, max_uploads_scanned_per_channel=1, min_duration_seconds=300,
        operator_channel_id="operator_a",
    )
    run_dataset_build(TwoChannelClient(), options, tmp_path, anchor=ANCHOR)
    channels = json.loads((tmp_path / "competitor_channels.json").read_text(encoding="utf-8"))
    assert {row["youtube_channel_id"] for row in channels} == set(channel_ids)
    assert len({row["competitor_id"] for row in channels}) == 2

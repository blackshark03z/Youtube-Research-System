from __future__ import annotations

import json
import contextlib
import importlib.util
import io
import os
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest

from research_system.competitor_research.dataset import add_channel_baselines, select_thumbnails, select_transcripts
from research_system.competitor_research.dataset import ChannelRequest, DatasetOptions, run_dataset_build
from research_system.discovery.market_scan import MarketScanOptions, read_query_specs, run_market_scan
from tests.fixtures.youtube_api_fixture import FixtureClient


ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT.parent / "canonical_audit_20260717_1918" / "research_system_sources" / "extracted_components"
MARKET_ROOT = AUDIT / "phase1_youtube_market_scanner_v1-source-snapshot-20260717-185441" / "phase1_youtube_market_scanner_v1"
DATASET_SRC = AUDIT / "source_snapshot_v1.1.2" / "src"
ANCHOR = datetime(2026, 7, 17, 12, tzinfo=timezone.utc)


def _canonical_python(path: Path, code: str, payload: object) -> object:
    if not path.exists():
        pytest.skip(f"Canonical source unavailable: {path}")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(path)
    result = subprocess.run(
        [sys.executable, "-c", code, json.dumps(payload)],
        cwd=ROOT.parent, env=env, capture_output=True, text=True, check=True,
    )
    return json.loads(result.stdout)


def test_market_candidate_label_and_group_summary_match_canonical() -> None:
    row = {
        "video_id": "VID1", "channel_id": "UC1", "views": 300000, "views_per_day": 15000,
        "subscribers": 100000, "views_per_subscriber": 3, "outlier_vs_channel_median": 4,
        "history_longform_count": 10, "candidate_label": "SMALL_CHANNEL_OUTLIER_CANDIDATE",
        "search_clusters": "history", "search_queries": "rome",
    }
    code = (
        "import json,sys,yt_market_scan as m;"
        "r=json.loads(sys.argv[1]);"
        "print(json.dumps({'label':m.assign_candidate_label(r),'summary':m.summarize_group([r],'search_clusters')}))"
    )
    canonical = _canonical_python(MARKET_ROOT, code, row)
    assert canonical["label"] == "SMALL_CHANNEL_OUTLIER_CANDIDATE"
    assert canonical["summary"][0]["median_views_per_day"] == 15000


def test_market_legacy_files_match_canonical_exactly() -> None:
    if not MARKET_ROOT.exists():
        pytest.skip(f"Canonical source unavailable: {MARKET_ROOT}")
    spec = importlib.util.spec_from_file_location("phase5_canonical_market", MARKET_ROOT / "yt_market_scan.py")
    assert spec and spec.loader
    canonical = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = canonical
    spec.loader.exec_module(canonical)
    fixture = FixtureClient()

    class FrozenApi:
        def __init__(self):
            self.calls = Counter()

        def get(self, resource, params):
            self.calls[resource] += 1
            return fixture.get(resource, **params)

        search_videos = canonical.YouTubeApi.search_videos
        list_videos = canonical.YouTubeApi.list_videos
        list_channels = canonical.YouTubeApi.list_channels
        list_upload_video_ids = canonical.YouTubeApi.list_upload_video_ids

    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        query_file = root / "queries.csv"
        query_file.write_text("cluster,query\nfixture,fixture query\n", encoding="utf-8")
        canonical_root = root / "canonical"
        migrated_run = root / "migrated" / "run_20260717_120000"
        argv = [
            "yt_market_scan.py", "--queries-file", str(query_file), "--output-root", str(canonical_root),
            "--published-after", "2026-01-01T00:00:00Z", "--published-before", "2026-07-17T12:00:00Z",
            "--orders", "viewCount,date", "--pages-per-order", "1", "--min-duration-seconds", "240",
            "--channel-history-uploads", "4",
        ]
        with (
            patch.object(sys, "argv", argv),
            patch.object(canonical, "utc_now", return_value=ANCHOR),
            patch.object(canonical, "resolve_api_key", return_value="fixture-key"),
            patch.object(canonical, "YouTubeApi", side_effect=lambda _: FrozenApi()),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            assert canonical.main() == 0
        options = MarketScanOptions(
            tuple(read_query_specs(query_file)), "2026-01-01T00:00:00Z", "2026-07-17T12:00:00Z",
            channel_history_uploads=4, min_duration_seconds=240, queries_file=str(query_file),
        )
        run_market_scan(fixture, options, migrated_run, anchor=ANCHOR, legacy_output=True)
        canonical_run = canonical_root / "run_20260717_120000"
        assert {path.name for path in canonical_run.iterdir()} == {path.name for path in migrated_run.iterdir()}
        for canonical_path in canonical_run.iterdir():
            assert canonical_path.read_bytes() == (migrated_run / canonical_path.name).read_bytes(), canonical_path.name


def test_dataset_metrics_and_selection_match_canonical_v112() -> None:
    rows = [
        {"CHANNEL_ID": "A", "VIDEO_ID": "1", "AGE_DAYS": 10, "VIEWS": 100, "VIEWS_PER_DAY": 10, "LIKES": 10, "COMMENTS": 1, "PUBLISHED_AT": "2026-01-01T00:00:00Z", "TITLE": "one", "DESCRIPTION": "", "TOPIC": ""},
        {"CHANNEL_ID": "A", "VIDEO_ID": "2", "AGE_DAYS": 20, "VIEWS": 200, "VIEWS_PER_DAY": 10, "LIKES": 20, "COMMENTS": 2, "PUBLISHED_AT": "2026-01-02T00:00:00Z", "TITLE": "two", "DESCRIPTION": "", "TOPIC": ""},
        {"CHANNEL_ID": "A", "VIDEO_ID": "3", "AGE_DAYS": 30, "VIEWS": 300, "VIEWS_PER_DAY": 10, "LIKES": 30, "COMMENTS": 3, "PUBLISHED_AT": "2026-01-03T00:00:00Z", "TITLE": "three", "DESCRIPTION": "", "TOPIC": ""},
    ]
    config = {
        "thumbnails": {"enabled": True, "mode": "selected", "top_views_count": 10, "top_outlier_count": 10, "newest_count": 10, "weak_control_count": 5, "outlier_threshold": 3.0},
        "transcripts": {"include_video_ids": [], "topic_keywords": [], "strong_count_per_channel": 1, "median_count_per_channel": 1, "weak_count_per_channel": 1, "topic_match_count_per_channel": 1},
    }
    code = (
        "import json,sys;"
        "from competitor_dataset.services.metric_calculator import add_channel_baselines;"
        "from competitor_dataset.services.thumbnail_selector import select_thumbnails;"
        "from competitor_dataset.services.transcript_selector import select_transcripts;"
        "p=json.loads(sys.argv[1]);r=p['rows'];add_channel_baselines(r,7);"
        "print(json.dumps({'rows':r,'thumbs':{k:sorted(v) for k,v in select_thumbnails(r,p['config']).items()},"
        "'transcripts':{k:sorted(v) for k,v in select_transcripts(r,p['config']).items()}}))"
    )
    canonical = _canonical_python(DATASET_SRC, code, {"rows": rows, "config": config})
    migrated = json.loads(json.dumps(rows))
    add_channel_baselines(migrated, 7)
    assert migrated == canonical["rows"]
    assert {key: sorted(value) for key, value in select_thumbnails(migrated).items()} == canonical["thumbs"]
    assert {key: sorted(value) for key, value in select_transcripts(migrated).items()} == canonical["transcripts"]


def test_dataset_legacy_primary_csvs_match_canonical_exactly() -> None:
    if not DATASET_SRC.exists():
        pytest.skip(f"Canonical source unavailable: {DATASET_SRC}")

    class DatasetFixture:
        request_count = 0

        def get(self, resource: str, **params):
            self.request_count += 1
            if resource == "channels":
                return {"items": [{
                    "id": "UC1234567890123456789012",
                    "snippet": {"title": "Test History", "customUrl": "@testhistory", "publishedAt": "2020-01-01T00:00:00Z", "country": "US"},
                    "contentDetails": {"relatedPlaylists": {"uploads": "UU123"}},
                    "statistics": {"subscriberCount": "1000", "viewCount": "50000", "videoCount": "20", "hiddenSubscriberCount": False},
                }]}
            if resource == "playlistItems":
                return {"items": [{"contentDetails": {"videoId": "abcdefghijk"}}]}
            if resource == "videos":
                return {"items": [{
                    "id": "abcdefghijk",
                    "snippet": {
                        "channelId": "UC1234567890123456789012", "channelTitle": "Test History",
                        "title": "How Rome Hurt Its Farmers", "description": "A public description",
                        "publishedAt": "2026-07-01T00:00:00Z", "liveBroadcastContent": "none",
                        "thumbnails": {"high": {"url": "https://example.test/thumb.jpg"}},
                    },
                    "contentDetails": {"duration": "PT8M", "caption": "true"},
                    "statistics": {"viewCount": "2000", "likeCount": "100", "commentCount": "20"},
                }]}
            if resource == "search":
                return {"items": [{"snippet": {"channelId": "UC1234567890123456789012"}}]}
            raise AssertionError(resource)

    code = r'''
import logging,sys
from datetime import datetime, timezone
from pathlib import Path
from competitor_dataset.config.loader import load_settings
from competitor_dataset.domain.channel import ChannelRequest
from competitor_dataset.services.dataset_builder import DatasetBuilder
import competitor_dataset.services.dataset_builder as module
class FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026,7,17,12,0,0,tzinfo=timezone.utc)
class FakeClient:
    request_count=0
    def get(self, resource, **params):
        self.request_count += 1
        if resource == "channels":
            return {"items":[{"id":"UC1234567890123456789012","snippet":{"title":"Test History","customUrl":"@testhistory","publishedAt":"2020-01-01T00:00:00Z","country":"US"},"contentDetails":{"relatedPlaylists":{"uploads":"UU123"}},"statistics":{"subscriberCount":"1000","viewCount":"50000","videoCount":"20","hiddenSubscriberCount":False}}]}
        if resource == "playlistItems": return {"items":[{"contentDetails":{"videoId":"abcdefghijk"}}]}
        if resource == "videos":
            return {"items":[{"id":"abcdefghijk","snippet":{"channelId":"UC1234567890123456789012","channelTitle":"Test History","title":"How Rome Hurt Its Farmers","description":"A public description","publishedAt":"2026-07-01T00:00:00Z","liveBroadcastContent":"none","thumbnails":{"high":{"url":"https://example.test/thumb.jpg"}}},"contentDetails":{"duration":"PT8M","caption":"true"},"statistics":{"viewCount":"2000","likeCount":"100","commentCount":"20"}}]}
        if resource == "search": return {"items":[{"snippet":{"channelId":"UC1234567890123456789012"}}]}
        raise AssertionError(resource)
module.datetime=FrozenDateTime
root=Path(sys.argv[1])
settings=load_settings(None,None,{"youtube":{"api_keys":["KEY"]},"project":{"output_dir":str(root)},"collection":{"videos_per_channel":1},"thumbnails":{"enabled":False},"transcripts":{"enabled":False}})
builder=DatasetBuilder(settings,logging.getLogger("parity"),root)
builder.client=FakeClient()
builder.collect([ChannelRequest(value="@testhistory")],create_archive=False)
'''
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        canonical_output = root / "canonical"
        migrated_output = root / "migrated"
        env = dict(os.environ)
        env["PYTHONPATH"] = str(DATASET_SRC)
        subprocess.run(
            [sys.executable, "-c", code, str(canonical_output)],
            cwd=ROOT.parent, env=env, capture_output=True, text=True, check=True,
        )
        run_dataset_build(
            DatasetFixture(),
            DatasetOptions(
                (ChannelRequest("@testhistory"),), videos_per_channel=1,
                max_uploads_scanned_per_channel=500, min_duration_seconds=300,
                download_thumbnails=False, download_transcripts=False,
            ),
            migrated_output, anchor=ANCHOR, legacy_output=True,
        )
        for name in (
            "channels.csv", "videos.csv", "dataset_manifest.md",
            "status/collection_status.csv", "status/thumbnail_status.csv",
            "status/transcript_status.csv", "status/channel_errors.json", "status/run_summary.json",
            "snapshots/snapshot_20260717T120000Z.csv", "snapshots/snapshot_history.csv",
            "snapshots/growth.csv", "checkpoints/channels.partial.csv", "checkpoints/videos.partial.csv",
            "checkpoints/test_history_UC1234567890123456789012.json",
        ):
            assert (canonical_output / name).read_bytes() == (migrated_output / name).read_bytes(), name

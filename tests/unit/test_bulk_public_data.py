from __future__ import annotations

import csv
import io
import json
import threading
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from research_system.content_development.legacy import ui_server
from research_system.public_data import MemoryCredentialStore, PublicDataError, PublicDataManager
from research_system.public_data.bulk import CONFIRMATION_PHRASE, parse_public_seed
from research_system.public_data.ui import PUBLIC_DATA_PAGE


CID = "UC" + "A" * 22
CID_2 = "UC" + "B" * 22
VID = "abc123DEF45"
VID_2 = "xyz987GHI65"
VID_3 = "mno456JKL21"
NOW = datetime(2026, 7, 27, 12, 0, tzinfo=timezone.utc)


class QueueClient:
    def __init__(self, responses: dict[str, object]):
        self.responses = responses
        self.calls: list[tuple[str, dict]] = []

    def get(self, resource: str, **params):
        self.calls.append((resource, params))
        value = self.responses.get(resource, {"items": []})
        if callable(value):
            return value(params)
        if isinstance(value, list):
            value = value.pop(0) if value else {"items": []}
        if isinstance(value, Exception):
            raise value
        return value


class FailIfCalled:
    def __init__(self):
        self.calls: list[tuple[str, dict]] = []

    def get(self, resource: str, **params):
        self.calls.append((resource, params))
        raise AssertionError("collection provider must not be called")


def manager(tmp_path: Path) -> PublicDataManager:
    return PublicDataManager(
        tmp_path,
        credential_store=MemoryCredentialStore("fake-test-key"),
        clock=lambda: NOW,
    )


def channel_item(channel_id: str = CID, title: str = "Public Channel") -> dict:
    return {
        "id": channel_id,
        "snippet": {
            "title": title,
            "publishedAt": "2020-01-01T00:00:00Z",
        },
        "statistics": {
            "subscriberCount": "123",
            "viewCount": "4567",
            "videoCount": "3",
            "hiddenSubscriberCount": False,
        },
        "contentDetails": {"relatedPlaylists": {"uploads": f"UU_{channel_id[-8:]}"}},
    }


def video_item(video_id: str, views: str | None, channel_id: str = CID) -> dict:
    statistics = {"likeCount": "7", "commentCount": "2"}
    if views is not None:
        statistics["viewCount"] = views
    return {
        "id": video_id,
        "snippet": {
            "channelId": channel_id,
            "title": f"Title {video_id}",
            "description": "Public description",
            "publishedAt": "2025-01-02T03:04:05Z",
            "thumbnails": {"default": {"url": "https://i.ytimg.com/example.jpg"}},
        },
        "statistics": statistics,
        "contentDetails": {"duration": "PT5M"},
        "status": {"privacyStatus": "public"},
    }


def resolve_direct(
    service: PublicDataManager,
    *,
    views: str | None = "1001",
    text: str = VID,
) -> tuple[dict, QueueClient]:
    batch = service.bulk_preview({"input_text": text, "input_format": "TEXT"})
    client = QueueClient({
        "videos": {"items": [video_item(VID, views)]},
        "channels": {"items": [channel_item()]},
    })
    resolved = service.bulk_resolve(batch["batch_id"], client=client)
    return resolved, client


def confirmed_payload(**overrides) -> dict:
    value = {
        "confirmation": CONFIRMATION_PHRASE,
        "catalog_limit": "25",
        "request_budget": 20,
        "max_pages": 1,
        "include_playlists": False,
        "minimum_public_views_enabled": True,
        "minimum_public_views": 1000,
    }
    value.update(overrides)
    return value


@pytest.mark.parametrize(
    "raw,kind,identity",
    [
        (CID, "CHANNEL_ID", CID),
        (f"https://www.youtube.com/channel/{CID}", "CHANNEL_URL", CID),
        ("https://www.youtube.com/@HistoryChannel/videos", "CHANNEL_HANDLE_URL", "@HistoryChannel"),
        ("@HistoryChannel", "CHANNEL_HANDLE", "@HistoryChannel"),
        (VID, "VIDEO_ID", VID),
        (f"https://www.youtube.com/watch?v={VID}&feature=share", "VIDEO_URL", VID),
        (f"https://youtu.be/{VID}", "VIDEO_URL", VID),
        (f"https://www.youtube.com/shorts/{VID}", "SHORTS_URL", VID),
        ("https://www.youtube.com/@%EA%B2%BD%EC%A0%9C%EC%B4%88%EA%B3%A0%EC%88%98", "CHANNEL_HANDLE_URL", "@경제초고수"),
    ],
)
def test_supported_seed_forms_are_structurally_normalized(raw: str, kind: str, identity: str) -> None:
    row = parse_public_seed(raw, 1)
    assert row["validity_status"] == "VALID"
    assert row["detected_input_type"] == kind
    assert row["locally_normalized_identity"] == identity


@pytest.mark.parametrize(
    "raw,reason",
    [
        (f"http://youtube.com/watch?v={VID}", "HTTPS_REQUIRED"),
        (f"https://youtube.com.evil.example/watch?v={VID}", "UNSUPPORTED_HOST"),
        (f"https://evil.youtube.com/watch?v={VID}", "UNSUPPORTED_HOST"),
        (f"https://user@youtube.com/watch?v={VID}", "URL_AUTHORITY_NOT_ALLOWED"),
        (f"https://youtube.com:444/watch?v={VID}", "URL_AUTHORITY_NOT_ALLOWED"),
        (f"https://youtube.com/watch?v={VID}#other", "URL_FRAGMENT_NOT_ALLOWED"),
        (f"https://youtube.com/watch?v={VID}&redirect=https://example.com", "REDIRECT_PARAMETER_NOT_ALLOWED"),
        ("https://youtube.com/playlist?list=PL123", "UNSUPPORTED_YOUTUBE_PATH"),
        ("<script>alert(1)</script>", "UNSAFE_OR_MALFORMED_INPUT"),
        ("https://youtube.com/@bad%ZZ", "UNSAFE_OR_MALFORMED_INPUT"),
    ],
)
def test_unsafe_or_unsupported_seed_forms_are_rejected(raw: str, reason: str) -> None:
    row = parse_public_seed(raw, 4)
    assert row["validity_status"] in {"INVALID", "UNSUPPORTED"}
    assert row["invalid_or_unsupported_reason"] == reason


def test_mixed_preview_is_local_deduplicated_and_provider_free(tmp_path: Path) -> None:
    service = manager(tmp_path)
    preview = service.bulk_preview({
        "input_text": f"{CID}\nhttps://www.youtube.com/channel/{CID}\n{VID}\ninvalid value",
        "input_format": "TEXT",
    })
    assert preview["status"] == "LOCAL_PREVIEW"
    assert preview["totals"] == {
        "total_rows": 4,
        "candidate_channels": 2,
        "candidate_videos": 1,
        "duplicates": 1,
        "invalid_rows": 0,
        "unsupported_rows": 1,
        "rows_requiring_official_resolution": 2,
    }
    assert service.connection_status()["request_count"] == 0
    assert service.list_jobs() == [] and service.list_datasets() == []


def test_txt_csv_column_selection_and_multiline_csv_rows(tmp_path: Path) -> None:
    service = manager(tmp_path)
    txt = service.bulk_preview({"input_text": f"{VID}\n{CID}\n", "input_format": "TXT"})
    assert [row["input_row_number"] for row in txt["rows"]] == [1, 2]
    csv_text = f'name,source_url,note\n"One","{VID}","line one\nline two"\n"Two","{CID}","ok"\n'
    csv_batch = service.bulk_preview({
        "input_text": csv_text,
        "input_format": "CSV",
        "csv_column": "source_url",
    })
    assert [row["input_row_number"] for row in csv_batch["rows"]] == [2, 4]
    with pytest.raises(PublicDataError, match="Select the CSV"):
        service.bulk_preview({
            "input_text": f"url,link\n{VID},{CID}\n",
            "input_format": "CSV",
        })


def test_input_size_row_and_line_limits_are_enforced(tmp_path: Path) -> None:
    service = manager(tmp_path)
    with pytest.raises(PublicDataError, match="maximum file size"):
        service.bulk_preview({"input_text": "a" * 1_000_001, "input_format": "TEXT"})
    with pytest.raises(PublicDataError, match="maximum row count"):
        service.bulk_preview({"input_text": "\n".join([VID] * 501), "input_format": "TEXT"})
    preview = service.bulk_preview({"input_text": "a" * 2001, "input_format": "TEXT"})
    assert preview["rows"][0]["invalid_or_unsupported_reason"] == "INPUT_LINE_TOO_LONG"


def test_resolution_is_separate_bounded_and_deduplicates_canonical_channels(tmp_path: Path) -> None:
    service = manager(tmp_path)
    preview = service.bulk_preview({
        "input_text": f"{CID}\n@same-channel\n{VID}",
        "input_format": "TEXT",
    })
    client = QueueClient({
        "channels": [
            {"items": [channel_item()]},
            {"items": [channel_item()]},
        ],
        "videos": {"items": [video_item(VID, "1001")]},
    })
    resolved = service.bulk_resolve(preview["batch_id"], request_budget=10, client=client)
    assert resolved["status"] == "RESOLVED"
    assert resolved["rows"][1]["duplicate_of_row"] == 1
    assert resolved["resolution"]["official_request_count"] == 3
    assert service.list_jobs() == [] and service.list_datasets() == []


def test_collection_requires_exact_confirmation(tmp_path: Path) -> None:
    service = manager(tmp_path)
    resolved, _ = resolve_direct(service)
    client = FailIfCalled()
    with pytest.raises(PublicDataError, match=CONFIRMATION_PHRASE):
        service.bulk_collect(resolved["batch_id"], {"confirmation": "NO"}, client=client)
    assert client.calls == []
    assert service.list_jobs() == [] and service.list_datasets() == []


@pytest.mark.parametrize(
    "views,expected,video_rows,unavailable",
    [
        ("1001", "ELIGIBLE_BY_PUBLIC_VIEW_THRESHOLD", 1, 0),
        ("1000", "FILTERED_BELOW_PUBLIC_VIEW_THRESHOLD", 0, 0),
        ("999", "FILTERED_BELOW_PUBLIC_VIEW_THRESHOLD", 0, 0),
        ("0", "FILTERED_BELOW_PUBLIC_VIEW_THRESHOLD", 0, 0),
        (None, "UNAVAILABLE", 0, 1),
    ],
)
def test_direct_video_threshold_is_strict_and_missing_is_not_zero(
    tmp_path: Path,
    views: str | None,
    expected: str,
    video_rows: int,
    unavailable: int,
) -> None:
    service = manager(tmp_path)
    resolved, _ = resolve_direct(service, views=views)
    no_collection_provider = FailIfCalled()
    result = service.bulk_collect(
        resolved["batch_id"],
        confirmed_payload(),
        client=no_collection_provider,
    )
    assert no_collection_provider.calls == []
    dataset_root = service.root / "datasets" / result["dataset"]["manifest"]["dataset_id"].replace(":", "_")
    seeds = list(csv.DictReader(io.StringIO((dataset_root / "input_seeds.csv").read_text(encoding="utf-8"))))
    videos = list(csv.DictReader(io.StringIO((dataset_root / "videos.csv").read_text(encoding="utf-8"))))
    assert seeds[0]["collection_status"] == expected
    assert len(videos) == video_rows
    counters = json.loads((dataset_root / "collection_technical.json").read_text(encoding="utf-8"))["counters"]
    assert counters["videos_with_unavailable_view_count"] == unavailable


def test_threshold_can_be_disabled_before_confirmation(tmp_path: Path) -> None:
    service = manager(tmp_path)
    resolved, _ = resolve_direct(service, views="0")
    result = service.bulk_collect(
        resolved["batch_id"],
        confirmed_payload(minimum_public_views_enabled=False),
        client=FailIfCalled(),
    )
    root = service.root / "datasets" / result["dataset"]["manifest"]["dataset_id"].replace(":", "_")
    assert len(list(csv.DictReader(io.StringIO((root / "videos.csv").read_text(encoding="utf-8"))))) == 1
    technical = json.loads((root / "collection_technical.json").read_text(encoding="utf-8"))
    assert technical["threshold"]["enabled"] is False


def test_channel_catalog_exports_only_threshold_qualified_full_records(tmp_path: Path) -> None:
    service = manager(tmp_path)
    preview = service.bulk_preview({"input_text": CID, "input_format": "TEXT"})
    service.bulk_resolve(
        preview["batch_id"],
        client=QueueClient({"channels": {"items": [channel_item()]}}),
    )
    collection = QueueClient({
        "playlistItems": {
            "items": [
                {"contentDetails": {"videoId": VID}, "snippet": {"position": 0}},
                {"contentDetails": {"videoId": VID_2}, "snippet": {"position": 1}},
                {"contentDetails": {"videoId": VID_3}, "snippet": {"position": 2}},
            ]
        },
        "videos": {"items": [
            video_item(VID, "1001"),
            video_item(VID_2, "1000"),
            video_item(VID_3, None),
        ]},
    })
    result = service.bulk_collect(preview["batch_id"], confirmed_payload(), client=collection)
    root = service.root / "datasets" / result["dataset"]["manifest"]["dataset_id"].replace(":", "_")
    videos = list(csv.DictReader(io.StringIO((root / "videos.csv").read_text(encoding="utf-8"))))
    assert [row["video_id"] for row in videos] == [VID]
    technical = json.loads((root / "collection_technical.json").read_text(encoding="utf-8"))
    assert technical["counters"]["candidate_videos_resolved"] == 3
    assert technical["counters"]["qualifying_videos_collected"] == 1
    assert technical["counters"]["videos_filtered_below_view_threshold"] == 1
    assert technical["counters"]["videos_with_unavailable_view_count"] == 1


@pytest.mark.parametrize(
    "catalog_limit,expected_page_sizes,expected_pages",
    [
        ("25", [25], 1),
        ("50", [50], 1),
        ("100", [50, 50], 2),
    ],
)
def test_channel_catalog_limits_are_exact_and_bounded(
    tmp_path: Path,
    catalog_limit: str,
    expected_page_sizes: list[int],
    expected_pages: int,
) -> None:
    service = manager(tmp_path)
    preview = service.bulk_preview({"input_text": CID, "input_format": "TEXT"})
    service.bulk_resolve(preview["batch_id"], client=QueueClient({"channels": {"items": [channel_item()]}}))
    responses = [{"items": [], "nextPageToken": "NEXT"}, {"items": []}]
    if expected_pages == 1:
        responses = [{"items": []}]
    client = QueueClient({"playlistItems": responses})
    result = service.bulk_collect(
        preview["batch_id"],
        confirmed_payload(catalog_limit=catalog_limit, max_pages=2),
        client=client,
    )
    calls = [params for name, params in client.calls if name == "playlistItems"]
    assert [params["maxResults"] for params in calls] == expected_page_sizes
    assert result["job"]["pages"] == expected_pages


def test_invalid_input_is_audited_without_becoming_full_video_metadata(tmp_path: Path) -> None:
    service = manager(tmp_path)
    resolved, _ = resolve_direct(service, text=f"{VID}\nnot a youtube identity")
    result = service.bulk_collect(resolved["batch_id"], confirmed_payload(), client=FailIfCalled())
    root = service.root / "datasets" / result["dataset"]["manifest"]["dataset_id"].replace(":", "_")
    errors = list(csv.DictReader(io.StringIO((root / "input_errors.csv").read_text(encoding="utf-8"))))
    assert errors[0]["status"] == "UNSUPPORTED"
    videos = list(csv.DictReader(io.StringIO((root / "videos.csv").read_text(encoding="utf-8"))))
    assert len(videos) == 1
    assert service.list_sources() == []


def test_budget_exhaustion_is_partial_checkpointed_and_creates_no_dataset(tmp_path: Path) -> None:
    service = manager(tmp_path)
    preview = service.bulk_preview({"input_text": CID, "input_format": "TEXT"})
    service.bulk_resolve(preview["batch_id"], client=QueueClient({"channels": {"items": [channel_item()]}}))
    client = QueueClient({
        "playlistItems": {"items": [{"contentDetails": {"videoId": VID}}], "nextPageToken": "NEXT"},
    })
    result = service.bulk_collect(
        preview["batch_id"],
        confirmed_payload(request_budget=1),
        client=client,
    )
    assert result["job"]["status"] == "PARTIAL"
    assert result["job"]["official_request_count"] == 1
    assert result["job"]["resumable"] is True
    assert result["dataset"] is None
    assert service.list_datasets() == []
    assert service._checkpoint_path(result["job"]["job_id"]).exists()


def test_resume_skips_completed_channel_page_and_keeps_confirmed_threshold(tmp_path: Path) -> None:
    service = manager(tmp_path)
    preview = service.bulk_preview({"input_text": CID, "input_format": "TEXT"})
    service.bulk_resolve(preview["batch_id"], client=QueueClient({"channels": {"items": [channel_item()]}}))
    failed = QueueClient({
        "playlistItems": {"items": [{"contentDetails": {"videoId": VID}}]},
        "videos": RuntimeError("temporary local fake failure"),
    })
    with pytest.raises(PublicDataError, match="failed safely"):
        service.bulk_collect(
            preview["batch_id"],
            confirmed_payload(request_budget=5, minimum_public_views=999),
            client=failed,
        )
    job = service.list_jobs()[-1]
    assert job["status"] == "PARTIAL"
    assert not any(item["status"] == "RUNNING" for item in service.list_jobs())
    resumed_client = QueueClient({"videos": {"items": [video_item(VID, "1000")]}})
    result = service.resume(job["job_id"], client=resumed_client)
    assert [name for name, _ in resumed_client.calls] == ["videos"]
    assert result["job"]["job_id"] == job["job_id"]
    assert result["batch"]["confirmation"]["minimum_public_views"] == 999
    assert result["job"]["official_request_count"] == 3


def test_bulk_cancellation_finalizes_with_checkpoint(tmp_path: Path) -> None:
    service = manager(tmp_path)
    preview = service.bulk_preview({"input_text": CID, "input_format": "TEXT"})
    service.bulk_resolve(preview["batch_id"], client=QueueClient({"channels": {"items": [channel_item()]}}))
    entered = threading.Event()
    release = threading.Event()

    def blocking_page(_):
        entered.set()
        assert release.wait(3)
        return {"items": [{"contentDetails": {"videoId": VID}}]}

    result: dict = {}

    def run() -> None:
        result.update(service.bulk_collect(
            preview["batch_id"],
            confirmed_payload(request_budget=5),
            client=QueueClient({"playlistItems": blocking_page}),
        ))

    thread = threading.Thread(target=run)
    thread.start()
    assert entered.wait(3)
    job = next(item for item in service.list_jobs() if item["status"] == "RUNNING")
    assert service.cancel(job["job_id"])["cancellation_requested"] is True
    release.set()
    thread.join(5)
    assert not thread.is_alive()
    assert result["job"]["status"] == "CANCELLED"
    assert result["job"]["checkpoint_available"] is True
    assert service.list_datasets() == []


def test_bulk_publication_failure_is_terminal_and_has_no_visible_dataset(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = manager(tmp_path)
    resolved, _ = resolve_direct(service, views="1001")
    import research_system.public_data.service as service_module

    original_replace = service_module.os.replace

    def fail_dataset_directory_replace(source, target):
        if Path(source).is_dir():
            raise OSError("synthetic publication failure")
        return original_replace(source, target)

    monkeypatch.setattr(service_module.os, "replace", fail_dataset_directory_replace)
    with pytest.raises(PublicDataError, match="publication failed safely"):
        service.bulk_collect(resolved["batch_id"], confirmed_payload(), client=FailIfCalled())
    job = service.list_jobs()[-1]
    assert job["status"] == "PARTIAL"
    assert job["phase"] == "DATASET_PUBLICATION_FAILED"
    assert job["diagnostic_id"]
    assert not any(item["status"] == "RUNNING" for item in service.list_jobs())
    assert service.list_datasets() == []


def test_failed_publication_replays_offline_once_and_is_byte_idempotent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = manager(tmp_path)
    leading_video_id = "-TlDl-C8l2o"
    preview = service.bulk_preview({"input_text": CID, "input_format": "TEXT"})
    service.bulk_resolve(
        preview["batch_id"],
        client=QueueClient({"channels": {"items": [channel_item(title="Deep Epoch")]}}),
    )
    collection = QueueClient({
        "playlistItems": {
            "items": [{"contentDetails": {"videoId": leading_video_id}}],
        },
        "videos": {
            "items": [video_item(leading_video_id, "1001")],
        },
    })
    import research_system.public_data.service as service_module

    original_replace = service_module.os.replace

    def fail_dataset_directory_replace(source, target):
        if Path(source).is_dir():
            raise OSError("synthetic publication failure")
        return original_replace(source, target)

    monkeypatch.setattr(service_module.os, "replace", fail_dataset_directory_replace)
    with pytest.raises(PublicDataError, match="publication failed safely"):
        service.bulk_collect(preview["batch_id"], confirmed_payload(), client=collection)
    failed_job = service.list_jobs()[-1]
    usage_before = service.connection_status()
    assert failed_job["phase"] == "DATASET_PUBLICATION_FAILED"
    assert failed_job["per_channel_results"][0]["candidate_videos"] == 1
    assert service.list_datasets() == []

    monkeypatch.setattr(service_module.os, "replace", original_replace)
    no_provider = FailIfCalled()
    result = service.resume(failed_job["job_id"], client=no_provider)
    assert no_provider.calls == []
    assert result["job"]["job_id"] == failed_job["job_id"]
    assert result["job"]["status"] == "COMPLETED"
    assert result["job"]["official_request_count"] == failed_job["official_request_count"]
    assert result["job"]["quota_units"] == failed_job["quota_units"]
    assert result["job"]["retry_count"] == failed_job["retry_count"]
    assert result["job"]["request_budget"] == failed_job["request_budget"]
    assert result["job"]["per_channel_results"] == [{
        "channel_title": "Deep Epoch",
        "canonical_channel_id": CID,
        "candidate_videos": 1,
        "qualifying_videos": 1,
        "filtered_below_threshold_videos": 0,
        "unavailable_view_counts": 0,
        "deleted_private_unavailable": 0,
        "channel_phase": "COMPLETE",
        "completion_state": "COMPLETED",
    }]
    assert service.connection_status() == usage_before
    assert len(service.list_datasets()) == 1
    assert not service._checkpoint_path(failed_job["job_id"]).exists()

    dataset_id = result["dataset"]["manifest"]["dataset_id"]
    dataset_root = service.root / "datasets" / dataset_id.replace(":", "_")
    before = {
        path.name: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in dataset_root.iterdir()
        if path.is_file()
    }
    job_bytes = service.jobs_path.read_bytes()
    batch_path = service.root / "bulk_batches" / f"{preview['batch_id']}.json"
    batch_bytes = batch_path.read_bytes()
    retry = service.replay_bulk_publication(failed_job["job_id"])
    after = {
        path.name: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in dataset_root.iterdir()
        if path.is_file()
    }
    assert retry["dataset"]["manifest"]["dataset_id"] == dataset_id
    assert after == before
    assert service.jobs_path.read_bytes() == job_bytes
    assert batch_path.read_bytes() == batch_bytes
    assert service.connection_status() == usage_before


def test_offline_replay_rejects_malformed_checkpoint_video_without_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = manager(tmp_path)
    resolved, _ = resolve_direct(service)
    import research_system.public_data.service as service_module

    original_replace = service_module.os.replace

    def fail_dataset_directory_replace(source, target):
        if Path(source).is_dir():
            raise OSError("synthetic publication failure")
        return original_replace(source, target)

    monkeypatch.setattr(service_module.os, "replace", fail_dataset_directory_replace)
    with pytest.raises(PublicDataError):
        service.bulk_collect(resolved["batch_id"], confirmed_payload(), client=FailIfCalled())
    job = service.list_jobs()[-1]
    batch_path = service.root / "bulk_batches" / f"{resolved['batch_id']}.json"
    batch = json.loads(batch_path.read_text(encoding="utf-8"))
    item = batch["collection_state"]["evaluated_videos"].pop(VID)
    item["id"] = "bad.idvalue"
    batch["collection_state"]["evaluated_videos"]["bad.idvalue"] = item
    batch["collection_state"]["candidate_video_ids"] = ["bad.idvalue"]
    batch["collection_state"]["completed_resource_ids"] = ["bad.idvalue"]
    batch["collection_state"]["video_relationships"] = {
        "bad.idvalue": ["DIRECT_VIDEO_SEED"],
    }
    batch["resolved_videos"]["bad.idvalue"] = batch["resolved_videos"].pop(VID)
    batch["resolved_videos"]["bad.idvalue"]["id"] = "bad.idvalue"
    batch["rows"][0]["canonical_video_id"] = "bad.idvalue"
    batch_path.write_text(json.dumps(batch), encoding="utf-8")
    monkeypatch.setattr(service_module.os, "replace", original_replace)
    with pytest.raises(PublicDataError) as error:
        service.replay_bulk_publication(job["job_id"])
    assert error.value.code == "BULK_EXTERNAL_VIDEO_ID_INVALID"
    assert service.list_datasets() == []


def test_bulk_dataset_export_contains_seed_lineage_threshold_guide_and_valid_zip(tmp_path: Path) -> None:
    service = manager(tmp_path)
    resolved, _ = resolve_direct(service, views="1001")
    result = service.bulk_collect(resolved["batch_id"], confirmed_payload(), client=FailIfCalled())
    exported = service.export([result["dataset"]["manifest"]["dataset_id"]])
    body, _ = service.export_bytes(exported["export_id"])
    assert b"fake-test-key" not in body
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        names = archive.namelist()
        assert len(names) == len(set(names))
        assert {"input_seeds.csv", "videos.csv", "video_statistics_snapshots.csv", "AI_ANALYSIS_GUIDE.md", "checksums.sha256"} <= set(names)
        guide = archive.read("AI_ANALYSIS_GUIDE.md").decode("utf-8")
        assert "owner-provided" in guide
        assert "strictly greater than 1000" in guide
        assert "does not prove" in guide
        assert "no automatic analysis" not in guide.casefold() or "no analysis" in guide.casefold()


def test_bulk_routes_and_ui_keep_preview_resolution_collection_separate(tmp_path: Path) -> None:
    service = manager(tmp_path)
    context = ui_server.build_app_context(root=tmp_path, public_data_manager=service)
    status, preview = ui_server.dispatch_v2_request(
        "POST",
        "/api/v2/public-data/bulk/preview",
        {"input_text": VID, "input_format": "TEXT"},
        context=context,
    )
    assert status == 201
    assert ui_server.dispatch_v2_request("GET", "/api/v2/public-data/bulk", context=context)[0] == 200
    assert ui_server.dispatch_v2_request(
        "GET",
        f"/api/v2/public-data/bulk/{preview['batch_id']}",
        context=context,
    )[0] == 200
    for marker in (
        "Bulk URL Import",
        "Create local preview",
        "Resolve official identities",
        "Confirm and collect",
        "minimum public views",
        CONFIRMATION_PHRASE,
        "not an automatic viral or outlier classification",
    ):
        assert marker in PUBLIC_DATA_PAGE


def test_bulk_resolution_titles_are_canonical_reloadable_and_side_effect_free(
    tmp_path: Path,
) -> None:
    service = manager(tmp_path)
    preview = service.bulk_preview({
        "input_text": "\n".join((
            "@input-kokishin",
            "@input-deep-epoch",
            "@input-venn",
            "@input-korean",
        )),
        "input_format": "TEXT",
    })
    canonical = {
        "input-kokishin": (CID, "Kokishin", "@kokishinmedia"),
        "input-deep-epoch": (CID_2, "Deep Epoch", "@deepepoch-c3c"),
        "input-venn": ("UC" + "C" * 22, "Venn Stories", "@vennstories"),
        "input-korean": ("UC" + "D" * 22, "\uacbd\uc81c\ucd08\uace0\uc218", "@\uacbd\uc81c\ucd08\uace0\uc218"),
    }

    def resolved_channel(params: dict) -> dict:
        channel_id, title, handle = canonical[params["forHandle"]]
        item = channel_item(channel_id, title)
        item["snippet"]["customUrl"] = handle
        return {"items": [item]}

    client = QueueClient({"channels": resolved_channel})
    resolved = service.bulk_resolve(
        preview["batch_id"],
        request_budget=4,
        client=client,
    )
    assert [row["owner_readable_title"] for row in resolved["rows"]] == [
        "Kokishin",
        "Deep Epoch",
        "Venn Stories",
        "\uacbd\uc81c\ucd08\uace0\uc218",
    ]
    assert [
        resolved["resolved_channels"][row["canonical_channel_id"]]["snippet"]["customUrl"]
        for row in resolved["rows"]
    ] == [
        "@kokishinmedia",
        "@deepepoch-c3c",
        "@vennstories",
        "@\uacbd\uc81c\ucd08\uace0\uc218",
    ]
    assert len(client.calls) == 4
    assert resolved["resolution"]["official_request_count"] == 4
    assert resolved["resolution"]["quota_units"] == 4
    assert resolved["resolution"]["retry_count"] == 0

    reloaded = service.bulk_batch_detail(preview["batch_id"])
    assert reloaded == resolved
    assert len(client.calls) == 4
    assert service.connection_status()["request_count"] == 4
    assert service.connection_status()["quota_units"] == 4
    assert service.list_sources() == []
    assert service.list_jobs() == []
    assert service.list_datasets() == []
    assert service.list_exports() == []


def test_bulk_ui_uses_canonical_title_handle_safe_escaping_and_fallback() -> None:
    for marker in (
        "function canonicalBulkRowDetails(batch, row)",
        "batch.resolved_channels?.[row.canonical_channel_id]",
        "resolved?.snippet?.title || row.owner_readable_title || \"Title unavailable\"",
        "resolved?.snippet?.customUrl || \"Handle unavailable\"",
        "<th>Canonical title</th>",
        "<th>Canonical ID</th>",
        "<th>Official handle</th>",
        "<th>Duplicate group</th>",
        "${shown(details.title)}",
        "${shown(details.officialHandle)}",
        "${shown(details.duplicateGroup)}",
    ):
        assert marker in PUBLIC_DATA_PAGE
    assert "${details.title}" not in PUBLIC_DATA_PAGE
    assert "${details.officialHandle}" not in PUBLIC_DATA_PAGE


def test_bulk_job_ui_renders_canonical_per_channel_results_and_historical_fallback() -> None:
    for marker in (
        "Array.isArray(job.per_channel_results)",
        "Canonical per-channel collection results",
        "Candidates:",
        "Qualified:",
        "Filtered below threshold:",
        "View count unavailable:",
        "Deleted/private/unavailable:",
        "Channel phase:",
        "Per-channel counters: Unavailable",
        "job.result_dataset_id",
        "job-channel-grid",
    ):
        assert marker in PUBLIC_DATA_PAGE
    assert "candidate_videos: 23" not in PUBLIC_DATA_PAGE
    assert "qualifying_videos: 94" not in PUBLIC_DATA_PAGE
    assert "D:\\Youtube" not in PUBLIC_DATA_PAGE

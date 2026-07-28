from __future__ import annotations

import builtins
import csv
import hashlib
import io
import json
import threading
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from research_system.content_development.legacy import ui_server
from research_system.public_data import MemoryCredentialStore, PublicDataError, PublicDataManager
from research_system.public_data.service import PUBLIC_API, iso, normalize_channel_reference
from research_system.public_data.ui import PUBLIC_DATA_PAGE


CID = "UC" + "A" * 22
CID_2 = "UC" + "B" * 22
VID = "video_12345"
VID_2 = "video_67890"
NOW = datetime(2026, 7, 27, 7, 0, tzinfo=timezone.utc)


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
            if not value:
                return {"items": []}
            value = value.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


def channel_payload(*, hidden: bool = False, video_count: int = 2) -> dict:
    statistics = {"viewCount": "1000", "videoCount": str(video_count), "hiddenSubscriberCount": hidden}
    if not hidden:
        statistics["subscriberCount"] = "123"
    return {"items": [{
        "id": CID,
        "snippet": {"title": "Public Channel", "publishedAt": "2020-01-01T00:00:00Z"},
        "statistics": statistics,
        "contentDetails": {"relatedPlaylists": {"uploads": "UU_UPLOADS"}},
    }]}


def video_item(video_id: str = VID, *, channel_id: str = CID, views: str | None = "42", description: str = "Public description") -> dict:
    statistics = {"likeCount": "3", "commentCount": "1"}
    if views is not None:
        statistics["viewCount"] = views
    return {
        "id": video_id,
        "snippet": {
            "channelId": channel_id,
            "title": f"Title {video_id}",
            "publishedAt": "2024-01-02T03:04:05Z",
            "description": description,
            "thumbnails": {"default": {"url": f"https://images.example/{video_id}.jpg"}},
        },
        "statistics": statistics,
        "contentDetails": {"duration": "PT5M2S"},
    }


def uploads_payload(video_ids=(VID, VID_2), *, token: str | None = None) -> dict:
    result = {"items": [{"snippet": {"position": index, "playlistId": "UU_UPLOADS"}, "contentDetails": {"videoId": value}} for index, value in enumerate(video_ids)]}
    if token:
        result["nextPageToken"] = token
    return result


def playlist_payload() -> dict:
    return {"items": [{"id": "PL_PUBLIC", "snippet": {"title": "Public Playlist", "channelId": CID, "publishedAt": "2023-01-01T00:00:00Z"}, "contentDetails": {"itemCount": "1"}}]}


def complete_channel_client(*, hidden: bool = False, deleted: bool = False, description: str = "Public description") -> QueueClient:
    items = [video_item(VID, description=description)] if deleted else [video_item(VID, description=description), video_item(VID_2, description=description)]
    return QueueClient({
        "channels": channel_payload(hidden=hidden),
        "playlistItems": lambda params: uploads_payload((VID,)) if params.get("playlistId") == "PL_PUBLIC" else uploads_payload(),
        "videos": {"items": items},
        "playlists": playlist_payload(),
    })


def search_item(kind: str, resource_id: str, channel_id: str = CID) -> dict:
    key = {"video": "videoId", "channel": "channelId", "playlist": "playlistId"}[kind]
    return {"id": {"kind": f"youtube#{kind}", key: resource_id}, "snippet": {"title": f"Result {resource_id}", "channelId": channel_id, "publishedAt": "2025-01-01T00:00:00Z", "thumbnails": {"default": {"url": "https://images.example/result.jpg"}}}}


def manager(tmp_path: Path, *, credential: str | None = "test-key", client: QueueClient | None = None, clock=None) -> PublicDataManager:
    return PublicDataManager(tmp_path, credential_store=MemoryCredentialStore(credential), client_factory=(lambda _: client) if client else None, clock=clock or (lambda: NOW))


def channel_source(service: PublicDataManager) -> dict:
    return service.register_source({"source_mode": "CHANNEL", "label": "Reference channel", "channel": CID})["source"]


def query_source(service: PublicDataManager) -> dict:
    return service.register_source({"source_mode": "MARKET_QUERY", "label": "Market query", "query": "  military   history  ", "region_code": "us", "relevance_language": "EN", "result_target": 10})["source"]


@pytest.mark.parametrize("raw,kind,value", [
    (CID, "id", CID),
    (f"https://www.youtube.com/channel/{CID}", "id", CID),
    ("@History.Channel", "handle", "History.Channel"),
    ("youtube.com/@history-channel", "handle", "history-channel"),
])
def test_channel_reference_normalization(raw: str, kind: str, value: str) -> None:
    assert normalize_channel_reference(raw) == (kind, value)


@pytest.mark.parametrize("raw", ["https://example.com/channel/x", "https://youtube.com/watch?v=abc", "../unsafe"])
def test_unsupported_channel_references_are_rejected(raw: str) -> None:
    with pytest.raises(PublicDataError):
        normalize_channel_reference(raw)


def test_secure_connection_contract_and_response_redaction(tmp_path: Path) -> None:
    service = manager(tmp_path, credential=None)
    result = service.save_connection("super-secret-test-value")
    assert result["configured"] is True
    serialized = json.dumps(result)
    assert "super-secret" not in serialized
    connection = json.loads((service.root / "connection.json").read_text(encoding="utf-8"))
    service.contracts.validate("data_connection_reference", connection)
    assert "super-secret" not in json.dumps(connection)


def test_research_never_reads_learning_credentials(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original = Path.read_text
    protected = ("learning-system", "oauth", "refresh_token", "client_secret")
    def guarded(path: Path, *args, **kwargs):
        if any(token in str(path).casefold() for token in protected):
            raise AssertionError(f"protected path accessed: {path}")
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", guarded)
    service = manager(tmp_path)
    service.save_connection("fake")
    channel_source(service)
    assert service.connection_status()["ready"] is True


def test_revoke_deletes_secret_and_preserves_auditable_reference(tmp_path: Path) -> None:
    store = MemoryCredentialStore("fake")
    service = PublicDataManager(tmp_path, credential_store=store, clock=lambda: NOW)
    service.save_connection("fake")
    result = service.revoke_connection()
    assert result["configured"] is False
    connection = json.loads((service.root / "connection.json").read_text(encoding="utf-8"))
    assert connection["status"] == "PERMISSION_REVOKED"
    service.contracts.validate("data_connection_reference", connection)


def test_handle_resolution_uses_one_official_request(tmp_path: Path) -> None:
    client = QueueClient({"channels": {"items": [{"id": CID, "snippet": {"title": "Resolved"}}]}})
    service = manager(tmp_path, client=client)
    source = service.register_source({"source_mode": "CHANNEL", "label": "Resolved", "channel": "@resolved"})["source"]
    assert source["canonical_channel_id"] == CID
    assert [name for name, _ in client.calls] == ["channels"]
    service.contracts.validate("shared_channel_reference", source["shared_channel_reference"])


def test_duplicate_canonical_source_is_rejected(tmp_path: Path) -> None:
    service = manager(tmp_path)
    channel_source(service)
    with pytest.raises(PublicDataError, match="already registered"):
        channel_source(service)


def test_historical_non_ascii_source_label_is_corrected_only_in_owner_view(tmp_path: Path) -> None:
    service = manager(tmp_path)
    persisted = [{
        "source_id": "public_source:legacy",
        "source_mode": "CHANNEL",
        "label": "?????",
        "canonical_channel_id": "UCXwOVioPSL6T3mBvcGFuOYg",
        "canonical_query": None,
        "shared_channel_reference": {"display_name": "?????"},
        "active": True,
    }]
    service.root.mkdir(parents=True, exist_ok=True)
    service.sources_path.write_text(json.dumps(persisted, ensure_ascii=False), encoding="utf-8")
    before = service.sources_path.read_bytes()

    visible = service.list_sources()

    assert visible[0]["label"] == "경제초고수"
    assert visible[0]["shared_channel_reference"]["display_name"] == "경제초고수"
    assert service.sources_path.read_bytes() == before


def test_market_query_registration_is_normalized_and_does_not_collect(tmp_path: Path) -> None:
    service = manager(tmp_path)
    source = query_source(service)
    assert source["canonical_query"] == "military history"
    assert source["region_code"] == "US" and source["relevance_language"] == "en"
    assert service.list_jobs() == [] and service.list_datasets() == []


def test_channel_snapshot_collects_metadata_statistics_and_playlists(tmp_path: Path) -> None:
    client = complete_channel_client()
    service = manager(tmp_path)
    source = channel_source(service)
    result = service.collect(source["source_id"], client=client, request_budget=10, max_pages=2, max_results=10)
    assert result["job"]["status"] == "COMPLETED"
    assert {"channels.csv", "videos.csv", "playlists.csv", "playlist_items.csv"} <= set(result["dataset"]["files"])
    assert result["dataset"]["coverage"]["data_access_classification"] == "PUBLIC"


def test_upload_pagination_and_video_batching_are_bounded(tmp_path: Path) -> None:
    pages = [uploads_payload((VID,), token="NEXT"), uploads_payload((VID_2,))]
    def playlist_items(params):
        if params.get("playlistId") == "PL_PUBLIC":
            return {"items": []}
        return pages.pop(0)
    client = QueueClient({"channels": channel_payload(), "playlistItems": playlist_items, "videos": {"items": [video_item(VID), video_item(VID_2)]}, "playlists": playlist_payload()})
    service = manager(tmp_path); source = channel_source(service)
    result = service.collect(source["source_id"], client=client, request_budget=10, max_pages=2, max_results=2)
    assert result["job"]["pages"] == 3
    video_calls = [params for name, params in client.calls if name == "videos"]
    assert len(video_calls) == 1 and video_calls[0]["id"] == f"{VID},{VID_2}"


def test_hidden_statistics_remain_missing_not_zero(tmp_path: Path) -> None:
    service = manager(tmp_path); source = channel_source(service)
    result = service.collect(source["source_id"], client=complete_channel_client(hidden=True), request_budget=10, max_pages=1, max_results=2)
    dataset_dir = service.root / "datasets" / result["dataset"]["manifest"]["dataset_id"].replace(":", "_")
    channel = next(csv.DictReader(io.StringIO((dataset_dir / "channels.csv").read_text(encoding="utf-8"))))
    assert channel["subscriber_count"] == "" and channel["subscriber_state"] == "HIDDEN"
    assert "PUBLIC_SUBSCRIBER_COUNT_HIDDEN" in (dataset_dir / "missing_data.csv").read_text(encoding="utf-8")


def test_deleted_private_playlist_resource_stays_unavailable(tmp_path: Path) -> None:
    service = manager(tmp_path); source = channel_source(service)
    result = service.collect(source["source_id"], client=complete_channel_client(deleted=True), request_budget=10, max_pages=1, max_results=2)
    assert result["job"]["status"] == "PARTIAL"
    assert "DELETED_OR_PRIVATE" in result["dataset"]["coverage"]["unavailable_data_categories"]


def test_search_order_and_all_identity_kinds_are_preserved(tmp_path: Path) -> None:
    search = {"items": [search_item("playlist", "PL_RESULT"), search_item("video", VID), search_item("channel", CID_2)]}
    client = QueueClient({"search": search, "videos": {"items": [video_item()]}, "channels": {"items": channel_payload()["items"] + [{"id": CID_2, "snippet": {"title": "Other", "publishedAt": "2022-01-01T00:00:00Z"}, "statistics": {"viewCount": "4", "videoCount": "1", "hiddenSubscriberCount": True}}]}, "playlists": {"items": [{"id": "PL_RESULT", "snippet": {"title": "Result List", "channelId": CID, "publishedAt": "2023-01-01T00:00:00Z"}, "contentDetails": {"itemCount": "1"}}]}})
    service = manager(tmp_path); source = query_source(service)
    result = service.collect(source["source_id"], client=client, request_budget=10, max_pages=1, max_results=3)
    root = service.root / "datasets" / result["dataset"]["manifest"]["dataset_id"].replace(":", "_")
    rows = list(csv.DictReader(io.StringIO((root / "search_results.csv").read_text(encoding="utf-8"))))
    assert [row["resource_id"] for row in rows] == ["PL_RESULT", VID, CID_2]
    assert (root / "channels.csv").exists() and (root / "playlists.csv").exists()


def test_search_pagination_stops_at_owner_result_limit(tmp_path: Path) -> None:
    pages = [{"items": [search_item("video", VID)], "nextPageToken": "N"}, {"items": [search_item("video", VID_2)]}]
    client = QueueClient({"search": pages, "videos": {"items": [video_item(VID), video_item(VID_2)]}, "channels": {"items": channel_payload()["items"]}})
    service = manager(tmp_path); source = query_source(service)
    result = service.collect(source["source_id"], client=client, request_budget=10, max_pages=5, max_results=2)
    assert result["job"]["pages"] == 2
    assert result["job"]["resource_counts"]["search_results"] == 2


def test_request_budget_exhaustion_publishes_partial_checkpoint(tmp_path: Path) -> None:
    client = QueueClient({"search": {"items": [search_item("video", VID)]}})
    service = manager(tmp_path); source = query_source(service)
    result = service.collect(source["source_id"], client=client, request_budget=1, max_pages=2, max_results=1)
    assert result["job"]["status"] == "PARTIAL" and result["job"]["resumable"] is True
    assert (service.root / "checkpoints" / f"{result['job']['job_id']}.json").exists()
    service.contracts.validate("collection_job_record", result["job"]["contract"])


def test_bounded_retry_performs_at_most_one_retry(tmp_path: Path) -> None:
    class Retryable(RuntimeError): retryable = True
    count = {"value": 0}
    def search(_):
        count["value"] += 1
        if count["value"] == 1:
            raise Retryable("temporary")
        return {"items": []}
    client = QueueClient({"search": search})
    service = manager(tmp_path); source = query_source(service)
    result = service.collect(source["source_id"], client=client, request_budget=2, max_pages=1, max_results=1)
    assert result["job"]["official_request_count"] == 2 and result["job"]["retry_count"] == 1


def test_request_failure_persists_terminal_state_and_diagnostic(tmp_path: Path) -> None:
    service = manager(tmp_path)
    source = query_source(service)
    with pytest.raises(PublicDataError, match="public collection failed safely"):
        service.collect(
            source["source_id"],
            client=QueueClient({"search": RuntimeError("raw provider response must not persist")}),
            request_budget=5,
            max_pages=1,
            max_results=1,
        )
    job = service.list_jobs()[-1]
    assert job["status"] == "PARTIAL"
    assert job["status"] != "RUNNING"
    assert job["official_request_count"] == 1
    assert job["diagnostic_id"]
    diagnostic = json.loads((service.root / "diagnostics" / f"{job['diagnostic_id'].replace(':', '_')}.json").read_text(encoding="utf-8"))
    assert "raw provider response" not in json.dumps(job)
    assert "raw provider response" not in json.dumps(diagnostic)
    assert service.list_datasets() == []


def test_pagination_failure_persists_cursor_and_checkpoint(tmp_path: Path) -> None:
    client = QueueClient({"search": [{"items": [search_item("video", VID)], "nextPageToken": "NEXT"}, RuntimeError("page failed")]})
    service = manager(tmp_path)
    source = query_source(service)
    with pytest.raises(PublicDataError):
        service.collect(source["source_id"], client=client, request_budget=5, max_pages=5, max_results=2)
    job = service.list_jobs()[-1]
    checkpoint = json.loads((service.root / "checkpoints" / f"{job['job_id']}.json").read_text(encoding="utf-8"))
    assert job["status"] == "PARTIAL" and job["resumable"] is True
    assert checkpoint["next_page_token"] == "NEXT"
    assert VID in checkpoint["completed_resource_ids"]
    assert checkpoint["request_budget_remaining"] == 3


def test_retry_exhaustion_persists_retry_count_and_safe_failure(tmp_path: Path) -> None:
    class Retryable(RuntimeError):
        retryable = True

    service = manager(tmp_path)
    source = query_source(service)
    with pytest.raises(PublicDataError):
        service.collect(source["source_id"], client=QueueClient({"search": Retryable("secret response")}), request_budget=2, max_pages=1, max_results=1)
    job = service.list_jobs()[-1]
    assert job["official_request_count"] == 2
    assert job["retry_count"] == 1
    assert job["diagnostic_id"]
    assert "secret response" not in json.dumps(job)


def test_startup_reconciles_stale_running_job_without_fabricating_counts(tmp_path: Path) -> None:
    first = manager(tmp_path)
    source = query_source(first)
    first._write_job({
        "job_id": "run_public_collection_stale",
        "source_id": source["source_id"],
        "source_label": source["label"],
        "source_mode": "MARKET_QUERY",
        "status": "RUNNING",
        "phase": "REQUESTING",
        "request_budget": 5,
        "max_pages": 1,
        "max_results": 1,
        "official_request_count": 0,
        "retry_count": 0,
        "pages": 0,
        "resource_counts": {},
        "started_at": iso(NOW),
        "updated_at": iso(NOW),
        "completed_at": None,
        "checkpoint_available": False,
        "resumable": False,
        "counter_history_complete": True,
        "result_dataset_id": None,
    })
    restarted = PublicDataManager(tmp_path, credential_store=MemoryCredentialStore("test-key"), clock=lambda: NOW)
    job = restarted.list_jobs()[-1]
    assert job["status"] == "INTERRUPTED"
    assert job["resumable"] is False
    assert job["counter_history_complete"] is False
    assert job["official_request_count"] is None
    assert job["resource_counts"]["videos"] is None
    assert job["failure_code"] == "PUBLIC_JOB_INTERRUPTED"
    assert job["diagnostic_id"]
    assert any(item["event"] == "STALE_RUNNING_RECONCILED" for item in job["audit_history"])


def test_startup_reconciles_stale_job_with_checkpoint_as_resumable(tmp_path: Path) -> None:
    first = manager(tmp_path)
    source = query_source(first)
    job = {
        "job_id": "run_public_collection_checkpointed",
        "source_id": source["source_id"],
        "source_label": source["label"],
        "source_mode": "MARKET_QUERY",
        "status": "RUNNING",
        "phase": "REQUESTING",
        "request_budget": 5,
        "max_pages": 1,
        "max_results": 1,
        "started_at": iso(NOW),
        "updated_at": iso(NOW),
        "completed_at": None,
        "result_dataset_id": None,
    }
    first._write_job(job)
    first._write_checkpoint(job=job, progress={
        "phase": "SEARCH_PAGE",
        "official_request_count": 1,
        "retry_count": 0,
        "pages": 1,
        "resource_counts": {"search_results": 1},
        "completed_resource_ids": [VID],
        "request_budget_remaining": 4,
        "snapshot_timestamp": iso(NOW),
    })
    restarted = PublicDataManager(tmp_path, credential_store=MemoryCredentialStore("test-key"), clock=lambda: NOW)
    reconciled = restarted.list_jobs()[-1]
    assert reconciled["status"] == "INTERRUPTED"
    assert reconciled["checkpoint_available"] is True
    assert reconciled["resumable"] is True
    assert reconciled["counter_history_complete"] is False


def test_repeated_page_token_cannot_loop_forever(tmp_path: Path) -> None:
    client = QueueClient({"search": [{"items": [], "nextPageToken": "SAME"}, {"items": [], "nextPageToken": "SAME"}]})
    service = manager(tmp_path); source = query_source(service)
    result = service.collect(source["source_id"], client=client, request_budget=20, max_pages=50, max_results=10)
    assert len([1 for name, _ in client.calls if name == "search"]) == 2
    assert result["job"]["status"] == "PARTIAL"


def test_owner_resume_creates_new_job_and_parent_snapshot(tmp_path: Path) -> None:
    service = manager(tmp_path); source = query_source(service)
    first = service.collect(
        source["source_id"],
        client=QueueClient({
            "search": {"items": [search_item("playlist", "PL_RESULT")]},
            "channels": {"items": []},
            "playlists": {"items": []},
        }),
        request_budget=4,
        max_pages=1,
        max_results=1,
    )
    usage_before_resume = service.connection_status()["request_count"]
    second = service.resume(first["job"]["job_id"], client=QueueClient({"search": {"items": []}}))
    assert second["job"]["job_id"] != first["job"]["job_id"]
    assert second["dataset"]["manifest"]["parent_dataset_id"] == first["dataset"]["manifest"]["dataset_id"]
    assert second["job"]["official_request_count"] == 4
    assert service.connection_status()["request_count"] - usage_before_resume == 1


def test_resume_cannot_exceed_original_request_budget(tmp_path: Path) -> None:
    service = manager(tmp_path)
    source = query_source(service)
    first = service.collect(
        source["source_id"],
        client=QueueClient({"search": {"items": [search_item("video", VID)]}}),
        request_budget=1,
        max_pages=1,
        max_results=1,
    )
    client = QueueClient({"search": {"items": []}})
    with pytest.raises(PublicDataError, match="no remaining capacity"):
        service.resume(first["job"]["job_id"], client=client)
    assert client.calls == []


def test_local_cancellation_transitions_running_job_without_infinite_wait(tmp_path: Path) -> None:
    entered = threading.Event(); release = threading.Event()
    def search(_):
        entered.set(); assert release.wait(3); return {"items": [search_item("video", VID)]}
    service = manager(tmp_path); source = query_source(service)
    outcome: dict = {}
    thread = threading.Thread(target=lambda: outcome.update(service.collect(source["source_id"], client=QueueClient({"search": search}), request_budget=5, max_pages=1, max_results=1)))
    thread.start(); assert entered.wait(3)
    running = next(item for item in service.list_jobs() if item["status"] == "RUNNING")
    assert service.cancel(running["job_id"])["cancellation_requested"] is True
    release.set(); thread.join(5); assert not thread.is_alive()
    assert outcome["job"]["status"] == "CANCELLED" and outcome["job"]["resumable"] is True


def test_atomic_failure_leaves_prior_snapshot_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = manager(tmp_path); source = channel_source(service)
    first = service.collect(source["source_id"], client=complete_channel_client(), request_budget=10, max_pages=1, max_results=2)
    first_dir = service.root / "datasets" / first["dataset"]["manifest"]["dataset_id"].replace(":", "_")
    before = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in first_dir.iterdir()}
    import research_system.public_data.service as module
    original = module.os.replace
    def fail_directory_replace(src, dst):
        if Path(src).is_dir():
            raise OSError("publication blocked")
        return original(src, dst)
    monkeypatch.setattr(module.os, "replace", fail_directory_replace)
    with pytest.raises(PublicDataError, match="publication failed safely"):
        service.collect(source["source_id"], client=complete_channel_client(), request_budget=10, max_pages=1, max_results=2)
    after = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in first_dir.iterdir()}
    assert after == before
    assert len(service.list_datasets()) == 1
    failed = service.list_jobs()[-1]
    assert failed["status"] == "PARTIAL"
    assert failed["resumable"] is True
    assert failed["diagnostic_id"]


def test_separate_snapshots_are_immutable_even_when_values_match(tmp_path: Path) -> None:
    times = iter([NOW] * 100)
    service = manager(tmp_path, clock=lambda: next(times)); source = channel_source(service)
    first = service.collect(source["source_id"], client=complete_channel_client(), request_budget=10, max_pages=1, max_results=2)
    second = service.collect(source["source_id"], client=complete_channel_client(), request_budget=10, max_pages=1, max_results=2)
    assert first["dataset"]["manifest"]["dataset_id"] != second["dataset"]["manifest"]["dataset_id"]
    assert second["dataset"]["manifest"]["parent_dataset_id"] == first["dataset"]["manifest"]["dataset_id"]


def test_shared_dataset_coverage_job_contracts_validate(tmp_path: Path) -> None:
    service = manager(tmp_path); source = channel_source(service)
    result = service.collect(source["source_id"], client=complete_channel_client(), request_budget=10, max_pages=1, max_results=2)
    service.contracts.validate("dataset_manifest", result["dataset"]["manifest"])
    service.contracts.validate("coverage_report", result["dataset"]["coverage"])
    service.contracts.validate("collection_job_record", result["job"]["contract"])
    assert result["dataset"]["manifest"]["source_classifications"] == ["PUBLIC_YOUTUBE_DATA"]


def test_multiline_description_has_strict_logical_csv_count(tmp_path: Path) -> None:
    service = manager(tmp_path); source = channel_source(service)
    result = service.collect(source["source_id"], client=complete_channel_client(description="line one\nline two"), request_budget=10, max_pages=1, max_results=2)
    root = service.root / "datasets" / result["dataset"]["manifest"]["dataset_id"].replace(":", "_")
    assert len(list(csv.DictReader(io.StringIO((root / "videos.csv").read_text(encoding="utf-8"))))) == 2


def test_market_research_data_pack_is_shared_contract_valid_and_secret_free(tmp_path: Path) -> None:
    service = manager(tmp_path); source = channel_source(service)
    dataset = service.collect(source["source_id"], client=complete_channel_client(), request_budget=10, max_pages=1, max_results=2)["dataset"]["manifest"]
    exported = service.export([dataset["dataset_id"]])
    service.contracts.validate("export_manifest", exported["manifest"])
    body, _ = service.export_bytes(exported["export_id"])
    assert b"test-key" not in body and b"refresh_token" not in body
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        names = archive.namelist()
        assert len(names) == len(set(names)) and not any(name.startswith("/") or ".." in name.split("/") for name in names)
        assert json.loads(archive.read("manifest.json"))["export_profile"] == "MARKET_RESEARCH_DATA_PACK"


@pytest.mark.parametrize("forbidden", ["impressions", "ctr", "watch time", "retention", "traffic sources", "revenue"])
def test_private_competitor_metrics_are_not_collected_or_exported(tmp_path: Path, forbidden: str) -> None:
    service = manager(tmp_path); source = channel_source(service)
    dataset = service.collect(source["source_id"], client=complete_channel_client(), request_budget=10, max_pages=1, max_results=2)["dataset"]["manifest"]
    exported = service.export([dataset["dataset_id"]])
    body, _ = service.export_bytes(exported["export_id"])
    assert forbidden.encode() not in body.lower()


def test_ui_contains_secure_connection_registry_jobs_coverage_and_export() -> None:
    for marker in (
        'type="password"',
        "Sources",
        "Thu dữ liệu",
        "Collection Jobs",
        "View dataset details",
        "Download research pack",
        "data-cancel-job",
        "data-resume-job",
        "Unavailable for this historical job",
        "diagnostic=",
        "checkpoint=",
    ):
        assert marker in PUBLIC_DATA_PAGE
    assert "apiKey" in PUBLIC_DATA_PAGE and "input.value=\"\"" in PUBLIC_DATA_PAGE
    assert "Overview" in PUBLIC_DATA_PAGE and "Settings" in PUBLIC_DATA_PAGE
    assert "api_key" not in ui_server.HTML_PAGE


def test_ui_layout_is_bounded_for_desktop_and_mobile() -> None:
    assert "width:min(1500px, 100%)" in PUBLIC_DATA_PAGE
    assert "grid-template-columns:minmax(0, 230px) minmax(0, 1fr)" in PUBLIC_DATA_PAGE
    assert "minmax(min(100%, 320px), 1fr)" in PUBLIC_DATA_PAGE
    assert "overflow-x:hidden" in PUBLIC_DATA_PAGE
    assert "@media (max-width:900px)" in PUBLIC_DATA_PAGE
    assert "@media (max-width:640px)" in PUBLIC_DATA_PAGE
    assert ".row > button { width:100%; }" in PUBLIC_DATA_PAGE


def test_v2_public_data_routes_preserve_existing_dispatch(tmp_path: Path) -> None:
    service = manager(tmp_path)
    context = ui_server.build_app_context(root=tmp_path, public_data_manager=service)
    assert ui_server.dispatch_v2_request("GET", "/api/v2/public-data/connection", context=context)[0] == 200
    assert ui_server.dispatch_v2_request("POST", "/api/v2/public-data/sources", {"source_mode":"MARKET_QUERY","label":"Query","query":"history","region_code":"US","relevance_language":"en","result_target":2}, context=context)[0] == 201
    assert ui_server.dispatch_v2_request("GET", "/api/v2/public-data/sources", context=context)[1]["sources"]
    assert "Research Briefs" in ui_server.HTML_PAGE and "Content Workflow" in ui_server.HTML_PAGE
    source = Path(ui_server.__file__).read_text(encoding="utf-8")
    assert 'parsed.path == "/public-data" or parsed.path.startswith("/public-data/")' in source


def test_operations_stay_inside_public_runtime_and_do_not_create_workflow_artifacts(tmp_path: Path) -> None:
    service = manager(tmp_path); source = channel_source(service)
    service.collect(source["source_id"], client=complete_channel_client(), request_budget=10, max_pages=1, max_results=2)
    assert service.root == (tmp_path / "public_research_data").resolve()
    names = {path.name for path in tmp_path.rglob("*") if path.is_file()}
    assert not ({"research_brief.json", "production_handoff.json", "content.md", "script.md"} & names)
    assert not any(path.suffix.lower() in {".jpg", ".png", ".mp4", ".vtt", ".srt"} for path in tmp_path.rglob("*"))

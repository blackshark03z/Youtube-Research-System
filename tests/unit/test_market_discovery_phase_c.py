from __future__ import annotations

import hashlib
import json
import zipfile
import csv
from datetime import datetime, timezone
from pathlib import Path

import pytest

from research_system.public_data import MemoryCredentialStore, PublicDataError, PublicDataManager
from research_system.public_data.market_discovery import (
    COLLECTION_CONFIRMATION,
    DISCOVERY_CONFIRMATION,
    MarketDiscoveryService,
)
from research_system.public_data.market_discovery_ui import MARKET_DISCOVERY_PAGE
from research_system.public_data.service import _video_observation
from research_system.research_modes import ResearchModesManager
from research_system.content_development.legacy import ui_server


NOW = datetime(2026, 7, 29, 8, 0, tzinfo=timezone.utc)
CHANNEL_ONE = "UC" + "M" * 22
CHANNEL_TWO = "UC" + "N" * 22
VIDEO_ONE = "marketvid01"


class FakeYouTube:
    def __init__(self):
        self.calls: list[tuple[str, dict]] = []

    def get(self, resource: str, **params):
        self.calls.append((resource, params))
        if resource == "search":
            shared = {
                "id": {"kind": "youtube#channel", "channelId": CHANNEL_ONE},
                "snippet": {
                    "title": "Kinh tế công khai",
                    "channelId": CHANNEL_ONE,
                    "description": "Mô tả công khai",
                    "channelTitle": "Kinh tế công khai",
                },
            }
            if str(params["q"]).startswith("military"):
                return {
                    "items": [
                        shared,
                        {
                            "id": {"kind": "youtube#video", "videoId": VIDEO_ONE},
                            "snippet": {
                                "title": "Historical packaging",
                                "channelId": CHANNEL_TWO,
                                "channelTitle": "Archive Channel",
                            },
                        },
                    ]
                }
            return {
                "items": [
                    shared,
                    {
                        "id": {"kind": "youtube#channel", "channelId": CHANNEL_TWO},
                        "snippet": {
                            "title": "경제초고수 Café",
                            "channelId": CHANNEL_TWO,
                        },
                    },
                ]
            }
        if resource == "channels":
            channel_id = str(params["id"]).split(",")[0]
            return {
                "items": [
                    {
                        "id": channel_id,
                        "snippet": {
                            "title": "Kinh tế công khai",
                            "publishedAt": "2020-01-01T00:00:00Z",
                        },
                        "statistics": {
                            "viewCount": "5000",
                            "videoCount": "1",
                            "subscriberCount": "100",
                            "hiddenSubscriberCount": False,
                        },
                        "contentDetails": {"relatedPlaylists": {"uploads": "UU_MARKET"}},
                    }
                ]
            }
        if resource == "playlistItems":
            return {
                "items": [
                    {
                        "snippet": {"position": 0, "playlistId": "UU_MARKET"},
                        "contentDetails": {"videoId": VIDEO_ONE},
                    }
                ]
            }
        if resource == "videos":
            return {
                "items": [
                    {
                        "id": VIDEO_ONE,
                        "snippet": {
                            "channelId": CHANNEL_ONE,
                            "title": "Public market observation",
                            "publishedAt": "2026-01-01T00:00:00Z",
                            "description": "Public description",
                            "categoryId": "27",
                            "tags": ["lịch sử", "history", "ordered tag"],
                            "thumbnails": {},
                        },
                        "statistics": {
                            "viewCount": "1000",
                            "likeCount": "4",
                            "commentCount": "1",
                        },
                        "contentDetails": {"duration": "PT12M"},
                    }
                ]
            }
        if resource == "playlists":
            return {"items": []}
        return {"items": []}


def manager(tmp_path: Path, client: FakeYouTube) -> PublicDataManager:
    return PublicDataManager(
        tmp_path,
        credential_store=MemoryCredentialStore("fake-public-key"),
        client_factory=lambda _: client,
        clock=lambda: NOW,
    )


def draft_payload() -> dict:
    question = "Những nhóm chủ đề nào xuất hiện trong phạm vi công khai đã chọn?"
    return {
        "title": "Khám phá nội dung lịch sử cho khán giả Mỹ",
        "objective_statement": "Khám phá cách các kênh công khai đóng gói nội dung lịch sử cho khán giả Mỹ.",
        "research_questions": [
            question,
            "Các kênh ứng viên có nhịp đăng và độ dài video ra sao?",
        ],
        "language": "en",
        "region_code": "US",
        "global_scope": False,
        "content_format": "DOCUMENTARY",
        "minimum_duration_minutes": 8,
        "maximum_duration_minutes": 30,
        "target_audience_notes": "US English audience",
        "seed_concepts": ["history", "documentary"],
        "included_concepts": ["military history"],
        "excluded_concepts": ["short clips"],
        "search_queries_budget": 2,
        "candidate_limit": 4,
        "search_phrases": [
            {
                "phrase": "military history documentary",
                "intended_question": question,
                "resource_types": ["channel", "video"],
                "maximum_results": 2,
            },
            {
                "phrase": "history channel explainer",
                "intended_question": question,
                "resource_types": ["channel", "video"],
                "maximum_results": 2,
            },
        ],
    }


def selected_source_payload(question: str, *, threshold: bool = False) -> dict:
    return {
        "selected_sources": [
            {
                "candidate_identity": f"channel:{CHANNEL_ONE}",
                "source_role": "MARKET_REFERENCE",
                "rationale": "Nguồn này xuất hiện trong cả hai cụm tìm kiếm và phù hợp phạm vi owner đã xác nhận.",
                "supports_questions": [question],
            }
        ],
        "candidate_decisions": [
            {
                "candidate_identity": f"channel:{CHANNEL_ONE}",
                "decision": "SELECTED",
            },
            {
                "candidate_identity": f"channel:{CHANNEL_TWO}",
                "decision": "SKIPPED_SCOPE_LIMIT",
            },
        ],
        "latest_video_limit": 25,
        "max_pages": 1,
        "maximum_candidate_videos": 25,
        "standard_quota_budget": 10,
        "minimum_public_views_enabled": threshold,
        "minimum_public_views": 1000,
    }


def test_market_objective_questions_scope_and_duplicate_query_validation(tmp_path: Path) -> None:
    client = FakeYouTube()
    service = MarketDiscoveryService(manager(tmp_path, client))
    invalid = draft_payload()
    invalid["objective_statement"] = "market"
    with pytest.raises(PublicDataError, match="muc tieu cu the"):
        service.create_draft(invalid)

    duplicate = draft_payload()
    duplicate["search_phrases"][1]["phrase"] = " MILITARY  HISTORY DOCUMENTARY "
    with pytest.raises(PublicDataError, match="Duplicate search phrases"):
        service.create_draft(duplicate)

    draft = service.create_draft(draft_payload())
    assert draft["schema_name"] == "public_research_plan"
    assert draft["schema_version"] == "1.0.0"
    assert draft["workflow_type"] == "MARKET_DISCOVERY"
    assert draft["selected_sources"] == []
    assert draft["market_discovery"]["market_scope"]["region_code"] == "US"
    assert draft["market_discovery"]["market_scope"]["api_region_context"] == "US"
    assert draft["market_discovery"]["market_scope"]["content_format"] == "DOCUMENTARY"
    assert client.calls == []


def test_discovery_confirmation_is_provider_free_and_dispatch_is_explicit(tmp_path: Path) -> None:
    client = FakeYouTube()
    service = MarketDiscoveryService(manager(tmp_path, client))
    draft = service.create_draft(draft_payload())
    before = service.plans._path(draft["plan_id"], 1).read_bytes()

    confirmed = service.confirm_discovery(
        draft["plan_id"], {"confirmation": DISCOVERY_CONFIRMATION}
    )
    assert confirmed["market_discovery"]["derived_stage"] == "DISCOVERY_CONFIRMED"
    assert client.calls == []
    snapshot = service.dispatch_discovery(draft["plan_id"], client=client)
    assert [resource for resource, _ in client.calls] == ["search", "search"]
    assert snapshot["search_queries_quota_consumed"] == 2
    assert snapshot["standard_quota_consumed"] == 0
    assert snapshot["official_request_count"] == 2
    assert len(snapshot["items"]) == 2
    duplicate = snapshot["items"][0]
    assert duplicate["duplicate_candidate"] is True
    assert [item["result_position"] for item in duplicate["provenance"]] == [1, 1]
    assert [item["originating_query"] for item in duplicate["provenance"]] == [
        "military history documentary",
        "history channel explainer",
    ]
    second = snapshot["items"][1]
    assert second["candidate_identity"] == f"channel:{CHANNEL_TWO}"
    assert second["result_types"] == ["VIDEO", "CHANNEL"]
    assert second["canonical_video_ids"] == [VIDEO_ONE]
    assert snapshot["no_analysis_declaration"]["candidate_score_present"] is False
    assert snapshot["no_analysis_declaration"]["recommendation_present"] is False
    assert all("score" not in item for item in snapshot["items"])
    assert service.dispatch_discovery(draft["plan_id"], client=client) == snapshot
    assert len(client.calls) == 2
    assert before != service.plans._path(draft["plan_id"], 1).read_bytes()


def test_global_scope_preserves_explicit_api_region_context(tmp_path: Path) -> None:
    client = FakeYouTube()
    service = MarketDiscoveryService(manager(tmp_path, client))
    payload = draft_payload()
    payload["global_scope"] = True
    payload["api_region_context"] = "US"
    draft = service.create_draft(payload)
    assert draft["market_discovery"]["market_scope"]["region_code"] == "GLOBAL"
    service.confirm_discovery(draft["plan_id"], {"confirmation": DISCOVERY_CONFIRMATION})
    snapshot = service.dispatch_discovery(draft["plan_id"], client=client)
    assert snapshot["region_code"] == "GLOBAL"
    assert snapshot["api_region_context"] == "US"
    assert all(params["regionCode"] == "US" for resource, params in client.calls if resource == "search")


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("source_role", "", "Source role"),
        ("rationale", "x", "Source rationale"),
        ("supports_questions", [], "Supported questions"),
    ],
)
def test_source_role_rationale_and_supported_questions_are_required(
    tmp_path: Path, field: str, value: object, message: str
) -> None:
    client = FakeYouTube()
    service = MarketDiscoveryService(manager(tmp_path, client))
    draft = service.create_draft(draft_payload())
    service.confirm_discovery(draft["plan_id"], {"confirmation": DISCOVERY_CONFIRMATION})
    service.dispatch_discovery(draft["plan_id"], client=client)
    payload = selected_source_payload(draft["research_questions"][0])
    payload["selected_sources"][0][field] = value
    with pytest.raises(PublicDataError, match=message):
        service.create_collection_revision(draft["plan_id"], payload)


def test_revision_two_preserves_revision_one_and_collection_confirmation_is_provider_free(
    tmp_path: Path,
) -> None:
    client = FakeYouTube()
    service = MarketDiscoveryService(manager(tmp_path, client))
    revision_one = service.create_draft(draft_payload())
    service.confirm_discovery(revision_one["plan_id"], {"confirmation": DISCOVERY_CONFIRMATION})
    service.dispatch_discovery(revision_one["plan_id"], client=client)
    frozen = service.plans._path(revision_one["plan_id"], 1).read_bytes()
    revision_two = service.create_collection_revision(
        revision_one["plan_id"],
        selected_source_payload(revision_one["research_questions"][0]),
    )
    assert revision_two["revision"] == 2
    assert revision_two["previous_revision"] == {
        "plan_id": revision_one["plan_id"],
        "revision": 1,
    }
    assert revision_two["market_discovery"]["collection_limits"]["threshold_rule"]["enabled"] is False
    calls = len(client.calls)
    confirmed = service.confirm_collection(
        revision_one["plan_id"], {"confirmation": COLLECTION_CONFIRMATION}
    )
    assert confirmed["market_discovery"]["derived_stage"] == "COLLECTION_CONFIRMED"
    assert len(client.calls) == calls
    assert service.plans._path(revision_one["plan_id"], 1).read_bytes() == frozen


def test_complete_synthetic_phase_c_flow_pack_workspace_and_idempotency(tmp_path: Path) -> None:
    client = FakeYouTube()
    public = manager(tmp_path, client)
    modes = ResearchModesManager(
        tmp_path,
        output_root=tmp_path / "outputs",
        source_pack_path=tmp_path / "unused.zip",
        accepted_export_sha256=None,
    )
    service = MarketDiscoveryService(public, modes)
    revision_one = service.create_draft(draft_payload())
    service.confirm_discovery(revision_one["plan_id"], {"confirmation": DISCOVERY_CONFIRMATION})
    service.dispatch_discovery(revision_one["plan_id"], client=client)
    discovery_calls = len(client.calls)
    revision_two = service.create_collection_revision(
        revision_one["plan_id"],
        selected_source_payload(revision_one["research_questions"][0]),
    )
    service.confirm_collection(revision_one["plan_id"], {"confirmation": COLLECTION_CONFIRMATION})
    result = service.dispatch_collection(revision_one["plan_id"], client=client)
    assert result["job"]["status"] == "COMPLETED"
    assert result["job"]["search_queries_quota_consumed"] == 2
    assert result["job"]["standard_quota_consumed"] > 0
    assert result["research_plan"]["market_discovery"]["search_queries_consumed"] == 2
    assert len(result["research_plan"]["resulting_datasets"]) == 1
    calls_after_collection = len(client.calls)
    repeated = service.dispatch_collection(revision_one["plan_id"], client=client)
    assert repeated["deduplicated"] is True
    assert len(client.calls) == calls_after_collection
    assert discovery_calls == 2
    detail = service.summary(revision_one["plan_id"])
    assert detail["collection_review"]["successfully_resolved_sources"] == 1
    assert detail["collection_review"]["candidate_video_count"] == 1
    assert detail["collection_review"]["complete_public_records"] == 1
    assert detail["collection_review"]["records_with_missing_fields"] == 0
    assert detail["collection_review"]["per_channel"] == [
        {
            "canonical_channel_id": CHANNEL_ONE,
            "channel_title": "Kinh tế công khai",
            "candidate_videos": 1,
            "complete_public_records": 1,
                "unavailable_records": 0,
                "collection_status": "COMPLETED",
                "videos_with_category_id": 1,
                "videos_with_tags": 1,
                "videos_where_tags_not_returned": 0,
            }
        ]
    assert result["dataset"]["coverage"]["channel_coverage"][0]["video_count"] == 1
    assert result["dataset"]["coverage"]["channel_coverage"][0]["row_count"] < (
        result["dataset"]["coverage"]["row_count"]
    )

    old_workspace = (
        tmp_path
        / "research_modes"
        / "workspaces"
        / "research_workspace_3525aae85125e21871bc"
        / "workspace.json"
    )
    old_workspace.parent.mkdir(parents=True)
    old_workspace.write_bytes(b'{"protected":"unchanged"}\n')
    old_hash = hashlib.sha256(old_workspace.read_bytes()).hexdigest()
    pack = service.create_pack(revision_one["plan_id"])
    pack_path = service._pack_path(pack["market_discovery_pack_id"])
    assert pack["schema_name"] == "market_discovery_pack"
    assert pack["pack_sha256"] == hashlib.sha256(pack_path.read_bytes()).hexdigest()
    with zipfile.ZipFile(pack_path) as archive:
        names = set(archive.namelist())
        assert {
            "manifest.json",
            "checksums.sha256",
            "plans/revision_1.json",
            "plans/revision_2.json",
            "discovery/search_snapshot.json",
            "selection/owner_decisions.json",
            "collection/dataset_manifest.json",
            "collection/coverage_report.json",
            "collection/market_collection_review.json",
            "collection/dataset/videos.csv",
            "MANUAL_CHATGPT_TASK.md",
        }.issubset(names)
        snapshot_text = archive.read("discovery/search_snapshot.json").decode("utf-8")
        assert "Kinh tế" in snapshot_text
        assert "경제초고수" in snapshot_text
        assert "Café" in snapshot_text
    workspace_result = service.create_workspace(revision_one["plan_id"])
    workspace = workspace_result["workspace"]
    assert workspace["mode"] == "MARKET_DISCOVERY"
    assert workspace["external_analysis_import_count"] == 0
    assert workspace["no_analysis_declaration"]["analysis_performed"] is False
    assert workspace["refresh_lineage"]["candidate_count"] == 2
    assert workspace["refresh_lineage"]["search_queries_used"] == 2
    assert service.create_workspace(revision_one["plan_id"])["created"] is False
    assert hashlib.sha256(old_workspace.read_bytes()).hexdigest() == old_hash
    assert len(client.calls) == calls_after_collection

    original_dataset_root = (
        public.root
        / "datasets"
        / result["dataset"]["manifest"]["dataset_id"].replace(":", "_")
    )
    original_pack_root = pack_path.parent
    original_workspace_root = (
        tmp_path
        / "research_modes"
        / "workspaces"
        / workspace["workspace_id"].replace(":", "_")
    )
    protected = {
        path: (path.read_bytes(), path.stat().st_mtime_ns)
        for root in (original_dataset_root, original_pack_root, original_workspace_root)
        for path in root.rglob("*")
        if path.is_file()
    }
    plan_bytes = {
        revision: service.plans._path(revision_one["plan_id"], revision).read_bytes()
        for revision in (1, 2)
    }
    correction = service.correct_video_metadata_retention(revision_one["plan_id"])
    assert len(client.calls) == calls_after_collection
    assert correction["provider_requests_during_correction"] == 0
    assert correction["original_dataset_id"] == result["dataset"]["manifest"]["dataset_id"]
    corrected_root = (
        public.root
        / "datasets"
        / correction["corrected_dataset_id"].replace(":", "_")
    )
    with (corrected_root / "videos.csv").open(encoding="utf-8", newline="") as handle:
        corrected_rows = list(csv.DictReader(handle))
    assert len(corrected_rows) == 1
    assert corrected_rows[0]["category_id"] == "27"
    assert corrected_rows[0]["category_state"] == "PRESENT"
    assert json.loads(corrected_rows[0]["tags_json"]) == [
        "lịch sử",
        "history",
        "ordered tag",
    ]
    assert corrected_rows[0]["tags_state"] == "PRESENT"
    assert correction["metadata_coverage"] == {
        "video_count": 1,
        "videos_with_category_id": 1,
        "videos_without_category_id": 0,
        "videos_with_tags": 1,
        "videos_where_tags_not_returned": 0,
        "total_tags_retained": 3,
        "per_channel": [
            {
                "canonical_channel_id": CHANNEL_ONE,
                "channel_title": "Kinh tế công khai",
                "videos": 1,
                "videos_with_category_id": 1,
                "videos_without_category_id": 0,
                "videos_with_tags": 1,
                "videos_where_tags_not_returned": 0,
                "total_tags_retained": 3,
            }
        ],
        "category_title_mapping": "LOCAL_ACCEPTED_MAPPING_ONLY; unresolved titles remain blank",
    }
    corrected_pack_path = service._pack_path(correction["corrected_pack_id"])
    with zipfile.ZipFile(corrected_pack_path) as archive:
        assert json.loads(
            archive.read("correction/lineage.json").decode("utf-8")
        )["correction_reason"] == "MARKET_DISCOVERY_VIDEO_METADATA_RETENTION_FIX"
        assert "lịch sử" in archive.read("collection/dataset/videos.csv").decode("utf-8")
    first = {
        "correction": service._correction_path(revision_one["plan_id"]).read_bytes(),
        "pack": corrected_pack_path.read_bytes(),
        "workspace": (
            tmp_path
            / "research_modes"
            / "workspaces"
            / correction["corrected_workspace_id"].replace(":", "_")
            / "research_workspace_pack.zip"
        ).read_bytes(),
    }
    repeated_correction = service.correct_video_metadata_retention(revision_one["plan_id"])
    assert repeated_correction == correction
    assert service._correction_path(revision_one["plan_id"]).read_bytes() == first["correction"]
    assert corrected_pack_path.read_bytes() == first["pack"]
    assert (
        tmp_path
        / "research_modes"
        / "workspaces"
        / correction["corrected_workspace_id"].replace(":", "_")
        / "research_workspace_pack.zip"
    ).read_bytes() == first["workspace"]
    for path, (content, timestamp) in protected.items():
        assert path.read_bytes() == content
        assert path.stat().st_mtime_ns == timestamp
    for revision, content in plan_bytes.items():
        assert service.plans._path(revision_one["plan_id"], revision).read_bytes() == content
    assert len(client.calls) == calls_after_collection
    context = ui_server.build_app_context(
        root=tmp_path,
        public_data_manager=public,
        research_modes_manager=modes,
    )
    route_status, route_result = ui_server.dispatch_v2_request(
        "POST",
        (
            "/api/v2/public-data/market-discovery/"
            f"{revision_one['plan_id']}/metadata-correction"
        ),
        context=context,
    )
    assert route_status == 201
    assert route_result["correction"] == correction
    download_status, download = ui_server.dispatch_v2_request(
        "GET",
        (
            "/api/v2/public-data/market-discovery-packs/"
            f"{correction['corrected_pack_id']}/download"
        ),
        context=context,
    )
    assert download_status == 200
    assert download["content_type"] == "application/zip"
    assert download["__binary__"] == corrected_pack_path.read_bytes()
    assert len(client.calls) == calls_after_collection


def test_video_metadata_missing_empty_unicode_and_zero_semantics() -> None:
    base = {
        "id": VIDEO_ONE,
        "snippet": {
            "channelId": CHANNEL_ONE,
            "title": "Metadata semantics",
            "publishedAt": "2026-01-01T00:00:00Z",
            "description": "Description",
            "categoryId": "0",
            "tags": [],
            "thumbnails": {"high": {"url": "https://example.test/high.jpg"}},
        },
        "statistics": {"viewCount": "1", "likeCount": "0", "commentCount": "0"},
        "contentDetails": {"duration": "PT1M"},
    }
    _, empty_row, _ = _video_observation(base, CHANNEL_ONE, NOW.isoformat())
    assert empty_row["category_id"] == "0"
    assert empty_row["category_state"] == "PRESENT"
    assert empty_row["tags_json"] == "[]"
    assert empty_row["tags_state"] == "PRESENT"
    assert empty_row["tag_count"] == 0
    assert json.loads(empty_row["thumbnail_urls_json"]) == {
        "high": "https://example.test/high.jpg"
    }

    omitted = json.loads(json.dumps(base, ensure_ascii=False))
    del omitted["snippet"]["tags"]
    del omitted["snippet"]["categoryId"]
    _, omitted_row, _ = _video_observation(omitted, CHANNEL_ONE, NOW.isoformat())
    assert omitted_row["category_id"] == ""
    assert omitted_row["category_state"] == "NOT_RETURNED"
    assert omitted_row["tags_json"] == ""
    assert omitted_row["tags_state"] == "NOT_RETURNED"
    assert omitted_row["tag_count"] == ""

    unicode_item = json.loads(json.dumps(base, ensure_ascii=False))
    unicode_item["snippet"]["tags"] = ["첫 번째", "lịch sử", "café"]
    _, unicode_row, _ = _video_observation(
        unicode_item, CHANNEL_ONE, NOW.isoformat()
    )
    assert json.loads(unicode_row["tags_json"]) == ["첫 번째", "lịch sử", "café"]
    assert "API không trả về" in MARKET_DISCOVERY_PAGE


def test_optional_threshold_missing_is_not_zero_and_ui_owner_copy() -> None:
    required = [
        "Khám phá thị trường hoặc niche mới",
        "XÁC NHẬN PHẠM VI TÌM NGUỒN",
        "Xác nhận và tìm nguồn ứng viên",
        "XÁC NHẬN NGUỒN VÀ PHẠM VI THU",
        "Xác nhận và thu dữ liệu công khai",
        "Tạo Market Discovery Pack",
        "Tạo Market Discovery Workspace",
        "Revision 1 đã xác nhận",
        "Quyết định đã ghi",
        "Market Discovery Pack",
        "Tải ZIP workspace",
        '["CONFIRMED","COMPLETED"].includes',
        "Google Trends CSV thủ công — Chưa triển khai",
        "không phải lượng tìm kiếm tuyệt đối",
        "Quay lại Content Intelligence",
        "overflow-x:hidden",
        "@media(max-width:700px)",
    ]
    for text in required:
        assert text in MARKET_DISCOVERY_PAGE
    forbidden = [
        "Recommended",
        "High potential",
        "Winner",
        "Đề xuất",
        "Viral",
        "Đang thịnh hành",
    ]
    for text in forbidden:
        assert text not in MARKET_DISCOVERY_PAGE
    assert "missing_is_zero" in Path(
        "src/research_system/public_data/market_discovery.py"
    ).read_text(encoding="utf-8")


def test_market_discovery_http_routes_are_owner_triggered(tmp_path: Path) -> None:
    client = FakeYouTube()
    public = manager(tmp_path, client)
    modes = ResearchModesManager(
        tmp_path,
        output_root=tmp_path / "outputs",
        source_pack_path=tmp_path / "unused.zip",
        accepted_export_sha256=None,
    )
    context = ui_server.build_app_context(
        root=tmp_path,
        public_data_manager=public,
        research_modes_manager=modes,
    )
    status, listing = ui_server.dispatch_v2_request(
        "GET",
        "/api/v2/public-data/market-discovery",
        context=context,
    )
    assert status == 200
    assert listing["flows"] == []
    status, created = ui_server.dispatch_v2_request(
        "POST",
        "/api/v2/public-data/market-discovery",
        payload=draft_payload(),
        context=context,
    )
    assert status == 201
    assert created["plan"]["revision"] == 1
    assert client.calls == []

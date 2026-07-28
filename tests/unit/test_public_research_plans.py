from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from research_system.content_development.legacy import ui_server
from research_system.public_data import MemoryCredentialStore, PublicDataError, PublicDataManager
from research_system.public_data.research_plans import CONFIRMATION_PHRASE
from research_system.public_data.ui import PUBLIC_DATA_PAGE


CID = "UC" + "P" * 22
VID = "planvid0011"
NOW = datetime(2026, 7, 28, 10, 0, tzinfo=timezone.utc)


class QueueClient:
    def __init__(self, responses: dict[str, object]):
        self.responses = responses
        self.calls: list[tuple[str, dict]] = []

    def get(self, resource: str, **params):
        self.calls.append((resource, params))
        value = self.responses.get(resource, {"items": []})
        if callable(value):
            return value(params)
        return value


def service(tmp_path: Path, client: QueueClient | None = None) -> PublicDataManager:
    return PublicDataManager(
        tmp_path,
        credential_store=MemoryCredentialStore("fake-public-key"),
        client_factory=(lambda _: client) if client else None,
        clock=lambda: NOW,
    )


def channel_api_payload() -> dict:
    return {"items": [{
        "id": CID,
        "snippet": {"title": "Owner Reference", "publishedAt": "2020-01-01T00:00:00Z"},
        "statistics": {"viewCount": "1000", "videoCount": "1", "hiddenSubscriberCount": False, "subscriberCount": "20"},
        "contentDetails": {"relatedPlaylists": {"uploads": "UU_PLAN"}},
    }]}


def video_api_payload() -> dict:
    return {"items": [{
        "id": VID,
        "snippet": {
            "channelId": CID,
            "title": "Plan Video",
            "publishedAt": "2026-01-01T00:00:00Z",
            "description": "Public description",
            "thumbnails": {"default": {"url": "https://images.example/plan.jpg"}},
        },
        "statistics": {"viewCount": "2000", "likeCount": "5", "commentCount": "1"},
        "contentDetails": {"duration": "PT8M"},
    }]}


def collection_client() -> QueueClient:
    return QueueClient({
        "channels": channel_api_payload(),
        "playlistItems": {"items": [{"snippet": {"position": 0, "playlistId": "UU_PLAN"}, "contentDetails": {"videoId": VID}}]},
        "videos": video_api_payload(),
        "playlists": {"items": []},
    })


def registered_source(manager: PublicDataManager) -> dict:
    return manager.register_source({
        "source_mode": "CHANNEL",
        "label": "Owner supplied reference",
        "channel": CID,
    })["source"]


def plan_payload(source: dict) -> dict:
    question = "Nhung chu de nao xuat hien lap lai trong cac kenh tham khao?"
    return {
        "title": "Mist of Ages next topic research",
        "objective_type": "CHANNEL_CONTINUATION",
        "objective_statement": "Tim huong video tiep theo cho Mist of Ages dua tren du lieu cong khai.",
        "research_questions": [question, "Cac video thuong co do dai va cach dat tieu de nhu the nao?"],
        "intended_downstream_use": ["CHANNEL_CONTINUATION_WORKSPACE", "MANUAL_RESEARCH_WORKFLOW_INPUT"],
        "source_selection_strategy": "OWNER_SUPPLIED_LINKS",
        "owner_supplied_public_inputs": [{
            "raw_input": "https://www.youtube.com/@owner-reference",
            "detected_type": "CHANNEL_HANDLE",
            "locally_normalized_identity": "handle:@owner-reference",
            "local_validation_status": "LOCAL_PREVIEW",
            "api_called": False,
            "job_created": False,
            "dataset_created": False,
        }],
        "selected_sources": [{
            "source_id": source["source_id"],
            "source_identity": source["canonical_channel_id"],
            "source_label": source["label"],
            "source_mode": "CHANNEL_SOURCE",
            "source_origin": "Owner supplied",
            "source_role": "COMPARISON_CHANNEL",
            "rationale": "Cung chu de voi kenh cua toi.",
            "supports_questions": [question],
        }],
        "requested_public_data_categories": ["CHANNEL_PUBLIC_METADATA", "VIDEO_PUBLIC_METADATA"],
        "collection_scope": {
            "source_id": source["source_id"],
            "request_budget": 10,
            "max_pages": 1,
            "max_results": 1,
            "threshold_rule": {
                "field": "public_viewCount",
                "operator": ">",
                "value": 1000,
                "explanation": "Exactly 1000 is excluded; missing or hidden is unavailable, not zero.",
            },
        },
        "intended_owner_next_action": "Open in Research Modes",
    }


def test_public_research_plan_creation_rejects_generic_objective_and_validates_schema(tmp_path: Path) -> None:
    manager = service(tmp_path)
    source = registered_source(manager)
    request = plan_payload(source)
    request["objective_statement"] = "test"

    with pytest.raises(PublicDataError, match="muc tieu cu the"):
        manager.save_research_plan(request)

    request = plan_payload(source)
    plan = manager.save_research_plan(request)
    assert plan["schema_name"] == "public_research_plan"
    assert plan["schema_version"] == "1.0.0"
    assert plan["status"] == "DRAFT"
    assert plan["research_questions"] == request["research_questions"]
    assert plan["owner_supplied_public_inputs"][0]["api_called"] is False
    assert plan["no_analysis_declaration"]["model_called"] is False
    assert "credential" not in json.dumps(plan).casefold()
    assert "D:\\" not in json.dumps(plan)


def test_per_source_rationale_role_and_intended_use_are_required(tmp_path: Path) -> None:
    manager = service(tmp_path)
    source = registered_source(manager)
    request = plan_payload(source)
    request["selected_sources"][0]["rationale"] = ""
    with pytest.raises(PublicDataError, match="Source rationale"):
        manager.save_research_plan(request)

    request = plan_payload(source)
    request["selected_sources"][0]["source_role"] = "RECOMMENDED_COMPETITOR"
    with pytest.raises(PublicDataError, match="supported source role"):
        manager.save_research_plan(request)

    request = plan_payload(source)
    request["intended_downstream_use"] = []
    with pytest.raises(PublicDataError, match="Intended use"):
        manager.save_research_plan(request)


def test_confirmation_freezes_revision_and_editing_confirmed_plan_creates_new_revision(tmp_path: Path) -> None:
    manager = service(tmp_path)
    source = registered_source(manager)
    first = manager.save_research_plan(plan_payload(source))
    confirmed = manager.confirm_research_plan(first["plan_id"], {"accepted": True})
    assert confirmed["status"] == "CONFIRMED"
    assert confirmed["revision"] == 1
    before = Path(tmp_path / "public_research_data" / "research_plans" / confirmed["plan_id"].replace(":", "_") / "revision_1.json").read_bytes()

    edited_request = plan_payload(source)
    edited_request["plan_id"] = first["plan_id"]
    edited_request["objective_statement"] = "Tim huong video tiep theo cho Mist of Ages bang mot pham vi moi."
    second = manager.save_research_plan(edited_request)

    assert second["revision"] == 2
    assert second["status"] == "DRAFT"
    assert Path(tmp_path / "public_research_data" / "research_plans" / confirmed["plan_id"].replace(":", "_") / "revision_1.json").read_bytes() == before


def test_owner_collection_requires_confirmed_plan_and_writes_plan_lineage(tmp_path: Path) -> None:
    manager = service(tmp_path)
    source = registered_source(manager)
    draft = manager.save_research_plan(plan_payload(source))

    with pytest.raises(PublicDataError, match="confirmed Research Plan"):
        manager.collect_from_research_plan(draft["plan_id"], client=collection_client())

    confirmed = manager.confirm_research_plan(draft["plan_id"], {"confirmation": CONFIRMATION_PHRASE})
    result = manager.collect_from_research_plan(confirmed["plan_id"], client=collection_client())

    assert result["job"]["status"] == "COMPLETED"
    assert result["job"]["research_plan_id"] == confirmed["plan_id"]
    assert result["job"]["research_plan_revision"] == 1
    assert result["research_plan"]["status"] == "COMPLETED"
    detail = result["dataset"]
    assert "research_plan_lineage.json" in detail["files"]
    assert detail["research_plan_lineage"]["plan_id"] == confirmed["plan_id"]
    assert detail["purpose"]["provenance_status"] == "PLAN_BACKED"
    assert detail["purpose"]["why_this_dataset_exists"]["research_objective"] == confirmed["objective_statement"]
    root = tmp_path / "public_research_data" / "datasets" / detail["manifest"]["dataset_id"].replace(":", "_")
    row = next(csv.DictReader(io.StringIO((root / "videos.csv").read_text(encoding="utf-8"))))
    assert row["views"] == "2000"


def test_multi_source_plan_publishes_one_plan_backed_bulk_dataset_with_bounded_requests(
    tmp_path: Path,
) -> None:
    manager = service(tmp_path)
    first = registered_source(manager)
    second_channel_id = "UC" + "Q" * 22
    second = manager.register_source(
        {
            "source_mode": "CHANNEL",
            "label": "Second reference",
            "channel": second_channel_id,
        }
    )["source"]
    request = plan_payload(first)
    question = request["research_questions"][0]
    request["selected_sources"].append(
        {
            "source_id": second["source_id"],
            "source_identity": second_channel_id,
            "source_label": second["label"],
            "source_mode": "CHANNEL_SOURCE",
            "source_origin": "Owner supplied",
            "source_role": "COMPARISON_CHANNEL",
            "rationale": "Cung cap doi chieu cong khai thu hai.",
            "supports_questions": [question],
        }
    )
    request["collection_scope"].update(
        {
            "source_ids": [first["source_id"], second["source_id"]],
            "request_budget": 10,
            "max_pages": 1,
            "max_results": 1,
            "playlist_collection": False,
        }
    )
    video_ids = {
        CID: "planvid0011",
        second_channel_id: "planvid0022",
    }

    def channels(params: dict) -> dict:
        channel_id = params["id"]
        item = channel_api_payload()["items"][0]
        item = json.loads(json.dumps(item))
        item["id"] = channel_id
        item["snippet"]["title"] = "Reference " + channel_id[-2:]
        item["contentDetails"]["relatedPlaylists"]["uploads"] = "UU_" + channel_id[-8:]
        return {"items": [item]}

    def playlist_items(params: dict) -> dict:
        channel_id = next(
            item for item in video_ids if params["playlistId"] == "UU_" + item[-8:]
        )
        return {
            "items": [
                {
                    "snippet": {"position": 0, "playlistId": params["playlistId"]},
                    "contentDetails": {"videoId": video_ids[channel_id]},
                }
            ]
        }

    def videos(params: dict) -> dict:
        items = []
        for video_id in str(params["id"]).split(","):
            channel_id = next(key for key, value in video_ids.items() if value == video_id)
            item = video_api_payload()["items"][0]
            item = json.loads(json.dumps(item))
            item["id"] = video_id
            item["snippet"]["channelId"] = channel_id
            items.append(item)
        return {"items": items}

    client = QueueClient(
        {
            "channels": channels,
            "playlistItems": playlist_items,
            "videos": videos,
        }
    )
    draft = manager.save_research_plan(request)
    confirmed = manager.confirm_research_plan(draft["plan_id"], {"accepted": True})
    result = manager.collect_from_research_plan(confirmed["plan_id"], client=client)

    assert result["research_plan"]["status"] == "COMPLETED"
    assert len(result["research_plan"]["resulting_datasets"]) == 1
    assert result["job"]["official_request_count"] <= 10
    assert 1 <= result["job"]["resolution_request_count"] <= 2
    assert result["dataset"]["manifest"]["dataset_id"] == result["research_plan"]["resulting_datasets"][0]
    assert result["dataset"]["research_plan_lineage"]["plan_id"] == confirmed["plan_id"]
    assert result["batch"]["confirmation"]["minimum_public_views"] == 1000


def test_api_candidate_discovery_is_snapshot_only_and_has_no_recommendation_language(tmp_path: Path) -> None:
    client = QueueClient({
        "search": {"items": [{
            "id": {"kind": "youtube#channel", "channelId": CID},
            "snippet": {"title": "Candidate Channel", "channelId": CID, "publishedAt": "2026-01-01T00:00:00Z"},
        }]}
    })
    manager = service(tmp_path)
    snapshot = manager.discover_research_plan_candidates(
        {"query": "roman history", "region_code": "US", "result_limit": 1, "request_budget": 1},
        client=client,
    )

    assert [name for name, _ in client.calls] == ["search"]
    assert snapshot["official_request_count"] == 1
    assert snapshot["items"][0]["result_position"] == 1
    assert snapshot["no_analysis_declaration"]["no_source_registered"] is True
    assert manager.list_sources() == []
    assert manager.list_jobs() == []
    assert manager.list_datasets() == []
    forbidden = ("recommended", "best", "winner", "high potential", "high demand", "trending", "viral")
    assert not any(word in json.dumps(snapshot).casefold() for word in forbidden)
    assert "demand" not in json.dumps(snapshot["items"]).casefold()


def test_owner_supplied_link_preview_is_local_only_ui_contract() -> None:
    required = [
        "ownerSourceLinks",
        "validateOwnerLinksButton",
        "Kiểm tra URL",
        "Validates locally. No API call. No job created. No source registered. No dataset created.",
        "function classifyOwnerReference",
        "state.ownerInputs",
        "owner_supplied_public_inputs: state.ownerInputs",
        "API call: NO",
        "Job created: NO",
        "Dataset created: NO",
    ]
    for value in required:
        assert value in PUBLIC_DATA_PAGE


def test_historical_dataset_purpose_and_retrospective_annotation_do_not_mutate_dataset(tmp_path: Path) -> None:
    manager = service(tmp_path)
    dataset_root = tmp_path / "public_research_data" / "datasets" / "public_dataset_611d48bc7b06125b9a6e"
    dataset_root.mkdir(parents=True)
    manifest = {
        "dataset_id": "public_dataset:611d48bc7b06125b9a6e",
        "schema_name": "dataset_manifest",
        "schema_version": "0.1.0-draft",
        "collected_at": "2026-07-28T00:00:00Z",
    }
    (dataset_root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    before = (dataset_root / "manifest.json").read_bytes()

    purpose = manager.dataset_purpose("public_dataset:611d48bc7b06125b9a6e")
    assert purpose["provenance_status"] == "CREATED_BEFORE_RESEARCH_PLAN_REQUIREMENT"
    assert purpose["purpose_at_creation"] == "NOT_FORMALLY_RECORDED"
    annotation = manager.annotate_dataset_purpose(
        "public_dataset:611d48bc7b06125b9a6e",
        {"purpose": "Dung lam snapshot lich su cho owner xem lai sau khi plan requirement duoc them."},
    )

    assert annotation["retrospective"] is True
    assert (dataset_root / "manifest.json").read_bytes() == before


def test_v2_research_plan_routes_create_confirm_and_collect_with_fake_transport(tmp_path: Path) -> None:
    manager = service(tmp_path)
    source = registered_source(manager)
    context = ui_server.build_app_context(
        root=tmp_path,
        public_data_manager=manager,
        research_modes_manager=object(),
    )
    status, created = ui_server.dispatch_v2_request(
        "POST",
        "/api/v2/public-data/research-plans",
        plan_payload(source),
        context=context,
    )
    assert status == 201
    plan = created["plan"]
    encoded = plan["plan_id"].replace(":", "%3A")
    assert ui_server.dispatch_v2_request(
        "POST",
        f"/api/v2/public-data/research-plans/{encoded}/confirm",
        {"accepted": True},
        context=context,
    )[1]["plan"]["status"] == "CONFIRMED"
    assert ui_server.dispatch_v2_request(
        "GET",
        f"/api/v2/public-data/research-plans/{encoded}",
        context=context,
    )[1]["plan"]["plan_id"] == plan["plan_id"]


def test_ui_exposes_purpose_driven_owner_flow_and_hides_raw_collection_by_default() -> None:
    required = [
        "Bắt đầu nghiên cứu mới",
        "Nghiên cứu mới",
        "Kế hoạch nghiên cứu",
        "Bắt đầu từ Research Plan đã xác nhận",
        "Công cụ kỹ thuật",
        "Bạn đang muốn giải quyết việc gì?",
        "Bạn muốn dữ liệu giúp trả lời câu hỏi nào?",
        "Kết quả sẽ được dùng ở đâu?",
        "Bạn muốn lấy nguồn từ đâu?",
        "Tại sao các nguồn này phù hợp với nghiên cứu?",
        "Cần thu dữ liệu gì?",
        "Thu bao nhiêu là đủ?",
        "Xác nhận kế hoạch",
        "Xác nhận và thu dữ liệu",
        "Được tạo trước khi hệ thống bắt buộc ghi Research Plan",
        "Mục đích tại thời điểm tạo: chưa được lưu chính thức",
    ]
    for value in required:
        assert value in PUBLIC_DATA_PAGE
    discovery_copy = PUBLIC_DATA_PAGE.split('id="candidateResults"', 1)[1]
    forbidden = ("system recommended", "high demand", "high potential", "winner", "best")
    assert not any(value in discovery_copy.casefold() for value in forbidden)

from __future__ import annotations

import base64
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from research_system.content_development.legacy import ui_server
from research_system.research_modes import ResearchModesError, ResearchModesManager
from research_system.research_modes import service as modes_service
from research_system.research_modes.ui import RESEARCH_MODES_PAGE


EXPORT_ID = "combined_chatgpt_export:testaccepted00001"
OWNED_ID = "live_dataset:owned"
REPORTING_ID = "reporting_dataset:owned"
PUBLIC_ID = "public_dataset:market"


def canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def build_source_pack(path: Path, *, export_id: str = EXPORT_ID) -> dict:
    manifest = {
        "schema_name": "combined_chatgpt_input_pack_manifest",
        "schema_version": "1.0.0",
        "combined_export_id": export_id,
        "status": "COMPLETE",
        "created_at": "2026-07-23T00:00:00Z",
        "selected_datasets": [
            {
                "dataset_id": OWNED_ID,
                "domain": "OWNED_CHANNEL",
                "collected_at": "2026-07-20T00:00:00Z",
                "data_date_range": {"start_date": "2026-06-22", "end_date": "2026-07-19"},
            },
            {
                "dataset_id": REPORTING_ID,
                "domain": "OWNED_CHANNEL",
                "collected_at": "2026-07-21T00:00:00Z",
                "data_date_range": {"start_date": "2026-07-06", "end_date": "2026-07-06"},
            },
            {
                "dataset_id": PUBLIC_ID,
                "domain": "PUBLIC_RESEARCH",
                "collected_at": "2026-07-22T00:00:00Z",
                "data_date_range": {"start_date": "2026-03-21", "end_date": "2026-07-22"},
                "purpose": {
                    "provenance_status": "PLAN_BACKED",
                    "why_this_dataset_exists": {
                        "research_objective": "Tim huong video tiep theo cho Mist of Ages.",
                        "research_questions": ["Chu de nao xuat hien lap lai?"],
                    },
                    "what_it_can_support": ["CHANNEL_CONTINUATION_WORKSPACE"],
                },
            },
        ],
        "source_packs": [
            {"dataset_id": OWNED_ID, "source_manifest_sha256": "a" * 64},
            {"dataset_id": REPORTING_ID, "source_manifest_sha256": "b" * 64},
            {"dataset_id": PUBLIC_ID, "source_manifest_sha256": "c" * 64},
        ],
        "combined_coverage": {"channel_count": 5, "video_count": 20},
        "known_missing_data": [{"category": "retention", "status": "UNAVAILABLE"}],
    }
    files = {
        "manifest.json": canonical_bytes(manifest),
        "learning/owned/channels.csv": b"channel_id,title\nUCYVuamt3HabLFAicDxcsMdg,Mist of Ages\n",
        "research/public/channels.csv": "title\nKokishin\nDeep Epoch\nVenn Stories\n경제초고수\n".encode(),
        "index/channel_identity_map.csv": "source_label,canonical_channel_id,domain\nKokishin,UCVzGbRfZAzHE0iKBuTLni0g,PUBLIC_RESEARCH\nDeep Epoch,UCS6wNhS_qnzD5I7VWvjCxCQ,PUBLIC_RESEARCH\nVenn Stories,UCivBeuVuM6G6HgJDdZpt9UQ,PUBLIC_RESEARCH\n경제초고수,UCXwOVioPSL6T3mBvcGFuOYg,PUBLIC_RESEARCH\n".encode(),
        "research/public/videos.csv": b"video_id,title\nabc12345678,Example\n",
    }
    checksums = "\n".join(
        f"{hashlib.sha256(body).hexdigest()}  {name}" for name, body in sorted(files.items())
    ) + "\n"
    files["checksums.sha256"] = checksums.encode()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, body in files.items():
            archive.writestr(name, body)
    return manifest


@pytest.fixture
def manager(tmp_path: Path) -> ResearchModesManager:
    source = tmp_path / "combined.zip"
    build_source_pack(source)
    return ResearchModesManager(
        tmp_path / "runtime",
        source_pack_path=source,
        output_root=tmp_path / "output",
        accepted_export_id=EXPORT_ID,
        accepted_export_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
    )


def payload(mode: str) -> dict:
    return {
        "mode": mode,
        "title": "Owner workspace",
        "selected_dataset_ids": (
            [OWNED_ID, REPORTING_ID, PUBLIC_ID]
            if mode == "CHANNEL_CONTINUATION"
            else [PUBLIC_ID]
        ),
        "target_owned_channel": (
            {"label": "Mist of Ages", "channel_id": "UCYVuamt3HabLFAicDxcsMdg"}
            if mode == "CHANNEL_CONTINUATION"
            else None
        ),
        "selected_public_sources": ["Kokishin", "Deep Epoch", "Venn Stories", "경제초고수"],
        "confirmation": modes_service.WORKSPACE_CONFIRMATION,
    }


def create(manager: ResearchModesManager, mode: str = "CHANNEL_CONTINUATION") -> dict:
    result, created = manager.create_workspace(payload(mode))
    assert created is True
    return result


def encode(value: bytes) -> str:
    return base64.b64encode(value).decode()


def import_payload(filename: str, body: bytes) -> dict:
    return {"filename": filename, "content_base64": encode(body), "model_session_label": "owner session"}


def test_source_registry_returns_only_safe_accepted_identity(manager: ResearchModesManager) -> None:
    source = manager.list_sources()["combined_exports"][0]
    assert source["export_id"] == EXPORT_ID
    assert source["created_at"] == "2026-07-23T00:00:00Z"
    assert "path" not in source
    assert {item["dataset_id"] for item in source["selected_datasets"]} == {OWNED_ID, REPORTING_ID, PUBLIC_ID}
    assert {item["dataset_id"] for item in source["source_revisions"]} == {OWNED_ID, REPORTING_ID, PUBLIC_ID}
    assert "credential" not in json.dumps(source, ensure_ascii=False).casefold()


def test_dynamic_studio_export_can_create_new_workspace_revision(tmp_path: Path) -> None:
    original = tmp_path / "original.zip"
    build_source_pack(original)
    dynamic_id = "combined_chatgpt_export:" + "d" * 20
    studio_root = tmp_path / "studio-exports"
    dynamic_path = (
        studio_root
        / dynamic_id.replace(":", "_")
        / "combined_chatgpt_input_pack.zip"
    )
    dynamic_path.parent.mkdir(parents=True)
    build_source_pack(dynamic_path, export_id=dynamic_id)
    manager = ResearchModesManager(
        tmp_path / "runtime",
        source_pack_path=original,
        accepted_export_id=EXPORT_ID,
        accepted_export_sha256=hashlib.sha256(original.read_bytes()).hexdigest(),
        studio_export_runtime_root=studio_root,
    )

    sources = manager.list_sources()["combined_exports"]
    assert {item["export_id"] for item in sources} == {EXPORT_ID, dynamic_id}
    request = payload("CHANNEL_CONTINUATION")
    request["selected_combined_export_id"] = dynamic_id
    workspace, created = manager.create_workspace(request)

    assert created is True
    assert workspace["selected_combined_export_id"] == dynamic_id
    assert workspace["source_manifest_checksums"]["combined_export_zip_sha256"] == hashlib.sha256(
        dynamic_path.read_bytes()
    ).hexdigest()


def test_corrupt_non_ascii_source_label_is_recovered_from_accepted_export(manager: ResearchModesManager) -> None:
    request = payload("CHANNEL_CONTINUATION")
    request["selected_public_sources"] = ["?????", "Deep Epoch", "Kokishin", "Venn Stories"]
    request["correction_reason"] = "NON_ASCII_SOURCE_LABEL_ENCODING_FIX"
    request["refresh_lineage"] = {"refresh_plan_id": "content_refresh_plan:test"}

    workspace, created = manager.create_workspace(request)
    assert created is True

    assert workspace["selected_public_sources"] == ["Deep Epoch", "Kokishin", "Venn Stories", "경제초고수"]
    assert workspace["refresh_lineage"]["correction_reason"] == "NON_ASCII_SOURCE_LABEL_ENCODING_FIX"
    assert workspace["refresh_lineage"]["source_label_corrections"] == [{
        "canonical_channel_id": "UCXwOVioPSL6T3mBvcGFuOYg",
        "original_label_state": "QUESTION_MARK_SUBSTITUTION",
        "corrected_label": "경제초고수",
        "reason": "NON_ASCII_SOURCE_LABEL_ENCODING_FIX",
    }]
    path = manager._workspace_dir(workspace["workspace_id"]) / "workspace.json"
    assert "경제초고수".encode("utf-8") in path.read_bytes()
    assert b"?????" not in path.read_bytes()
    assert b"\xef\xbf\xbd" not in path.read_bytes()


@pytest.mark.parametrize("title", [
    "Kênh nghiên cứu Việt Nam",
    "日本語の研究タイトル",
    "Café déjà vu",
    "Mixed 🌍 경제초고수",
])
def test_workspace_json_round_trips_multilingual_text(manager: ResearchModesManager, title: str) -> None:
    request = payload("MARKET_DISCOVERY")
    request["title"] = title
    request["selected_public_sources"] = [title]

    workspace, created = manager.create_workspace(request)
    path = manager._workspace_dir(workspace["workspace_id"]) / "workspace.json"

    assert created is True
    assert json.loads(path.read_text(encoding="utf-8"))["title"] == title
    assert title.encode("utf-8") in path.read_bytes()
    assert b"\xef\xbf\xbd" not in path.read_bytes()


@pytest.mark.parametrize("mode", ["CHANNEL_CONTINUATION", "MARKET_DISCOVERY"])
def test_each_mode_creates_one_ready_workspace_and_pack(manager: ResearchModesManager, mode: str) -> None:
    workspace = create(manager, mode)
    assert workspace["mode"] == mode
    assert workspace["workspace_status"] == "READY"
    assert workspace["dataset_purpose_context"]["contexts"][PUBLIC_ID]["provenance_status"] == "PLAN_BACKED"
    assert workspace["dataset_purpose_context"]["contexts"][PUBLIC_ID]["research_objective"] == "Tim huong video tiep theo cho Mist of Ages."
    assert workspace["no_analysis_declaration"] == {
        "analysis_performed": False,
        "embedded_ai": False,
        "external_model_called": False,
        "recommendations_generated": False,
        "automatic_approval": False,
    }
    pack = manager.download_pack(workspace["workspace_id"])["__binary__"]
    assert hashlib.sha256(pack).hexdigest() == workspace["pack_sha256"]


def test_research_modes_ui_reads_recorded_dataset_purpose_context() -> None:
    assert "dataset_purpose_context" in RESEARCH_MODES_PAGE
    assert "Mục đích dataset đã ghi" in RESEARCH_MODES_PAGE
    assert "Mục đích tại thời điểm tạo: chưa được lưu chính thức" in RESEARCH_MODES_PAGE
    assert "sources:[]" in RESEARCH_MODES_PAGE
    assert "sourceForWorkspace" in RESEARCH_MODES_PAGE
    assert "state.source=sourceForWorkspace(selectedWorkspace())" in RESEARCH_MODES_PAGE
    assert 'state.sources=data.combined_exports||[]' in RESEARCH_MODES_PAGE
    assert 'state.source=sourceForWorkspace(selectedWorkspace());' in RESEARCH_MODES_PAGE
    assert 'Nguồn công khai đang dùng' in RESEARCH_MODES_PAGE


def test_workspace_requires_explicit_mode(manager: ResearchModesManager) -> None:
    request = payload("MARKET_DISCOVERY")
    request["mode"] = ""
    with pytest.raises(ResearchModesError, match="Mode is required"):
        manager.create_workspace(request)


def test_workspace_requires_explicit_confirmation(manager: ResearchModesManager) -> None:
    request = payload("MARKET_DISCOVERY")
    request["confirmation"] = "yes"
    with pytest.raises(ResearchModesError, match=modes_service.WORKSPACE_CONFIRMATION):
        manager.create_workspace(request)


def test_channel_mode_requires_owned_channel(manager: ResearchModesManager) -> None:
    request = payload("CHANNEL_CONTINUATION")
    request["target_owned_channel"] = None
    with pytest.raises(ResearchModesError, match="requires an owned channel"):
        manager.create_workspace(request)


def test_channel_mode_requires_owned_dataset(manager: ResearchModesManager) -> None:
    request = payload("CHANNEL_CONTINUATION")
    request["selected_dataset_ids"] = [PUBLIC_ID]
    with pytest.raises(ResearchModesError, match="owned-channel dataset"):
        manager.create_workspace(request)


def test_market_mode_requires_public_dataset(manager: ResearchModesManager) -> None:
    request = payload("MARKET_DISCOVERY")
    request["selected_dataset_ids"] = [OWNED_ID]
    with pytest.raises(ResearchModesError, match="public Research dataset"):
        manager.create_workspace(request)


def test_unaccepted_dataset_is_rejected(manager: ResearchModesManager) -> None:
    request = payload("MARKET_DISCOVERY")
    request["selected_dataset_ids"] = ["public_dataset:other"]
    with pytest.raises(ResearchModesError, match="not present"):
        manager.create_workspace(request)


def test_identical_workspace_creation_is_idempotent(manager: ResearchModesManager) -> None:
    first, created = manager.create_workspace(payload("MARKET_DISCOVERY"))
    path = manager._workspace_dir(first["workspace_id"]) / "workspace.json"
    before = path.read_bytes(), path.stat().st_mtime_ns
    second, created_again = manager.create_workspace(payload("MARKET_DISCOVERY"))
    assert created is True and created_again is False
    assert first == second
    assert before == (path.read_bytes(), path.stat().st_mtime_ns)


def test_pack_contains_required_structure_and_unchanged_source_bytes(manager: ResearchModesManager) -> None:
    source_before = manager.source_pack_path.read_bytes()
    workspace = create(manager)
    pack_path = manager._workspace_dir(workspace["workspace_id"]) / "research_workspace_pack.zip"
    with zipfile.ZipFile(pack_path) as archive, zipfile.ZipFile(manager.source_pack_path) as source:
        names = archive.namelist()
        assert len(names) == len(set(names))
        assert {
            "workspace_manifest.json",
            "README.md",
            "MODE_GUIDE.md",
            "CHATGPT_TASK.md",
            "SOURCE_BOUNDARIES.md",
            "checksums.sha256",
            "review_templates/EXTERNAL_ANALYSIS_TEMPLATE.md",
            "review_templates/SOURCE_RESEARCH_PLAN_TEMPLATE.md",
            "review_templates/OWNER_REVIEW_CHECKLIST.md",
        }.issubset(names)
        for name in source.namelist():
            assert archive.read(f"input/{name}") == source.read(name)
        assert all(not name.startswith("/") and ".." not in Path(name).parts for name in names)
    assert manager.source_pack_path.read_bytes() == source_before


@pytest.mark.parametrize(
    "needle",
    [
        "Owned analytics and public observations are different evidence classes.",
        "Hidden or missing values are not zero.",
        "Public competitors expose no CTR, retention, watch time, or private analytics.",
        ">1000 public-view threshold is only an inclusion filter",
        "External ChatGPT outputs are unverified analysis.",
        "Competitor metadata is not a factual source for a script.",
        "Factual claims require independent verification.",
        "Distinctive wording and scripts must not be reproduced.",
        "No conclusion is automatically approved.",
    ],
)
def test_mode_guide_preserves_required_boundaries(manager: ResearchModesManager, needle: str) -> None:
    workspace = create(manager, "MARKET_DISCOVERY")
    with zipfile.ZipFile(manager._workspace_dir(workspace["workspace_id"]) / "research_workspace_pack.zip") as archive:
        guide = archive.read("MODE_GUIDE.md").decode()
    assert needle in guide


def test_market_guide_does_not_call_search_ordering_volume(manager: ResearchModesManager) -> None:
    workspace = create(manager, "MARKET_DISCOVERY")
    with zipfile.ZipFile(manager._workspace_dir(workspace["workspace_id"]) / "research_workspace_pack.zip") as archive:
        guide = archive.read("MODE_GUIDE.md").decode()
    assert "Search-result ordering is not search volume" in guide


def test_workspace_record_contains_no_absolute_paths(manager: ResearchModesManager) -> None:
    workspace = create(manager)
    serialized = json.dumps(workspace, ensure_ascii=False)
    assert "D:\\" not in serialized
    assert str(manager.root) not in serialized
    assert "credential" not in serialized.casefold()


def test_generation_failure_leaves_no_half_workspace(manager: ResearchModesManager, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(modes_service, "_zip_bytes", lambda files: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError, match="boom"):
        manager.create_workspace(payload("MARKET_DISCOVERY"))
    assert not list((manager.runtime_root / "workspaces").glob("research_workspace_*"))


def test_corrupt_source_checksum_blocks_before_publication(manager: ResearchModesManager) -> None:
    rewritten = manager.source_pack_path.with_suffix(".corrupt.zip")
    with zipfile.ZipFile(manager.source_pack_path) as source, zipfile.ZipFile(rewritten, "w", zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            body = b"changed" if name == "research/public/videos.csv" else source.read(name)
            target.writestr(name, body)
    rewritten.replace(manager.source_pack_path)
    manager.accepted_export_sha256 = hashlib.sha256(manager.source_pack_path.read_bytes()).hexdigest()
    with pytest.raises(ResearchModesError, match="duplicate paths|checksum"):
        manager.create_workspace(payload("MARKET_DISCOVERY"))
    assert not manager.runtime_root.exists()


def test_mark_sent_changes_only_workspace_state(manager: ResearchModesManager) -> None:
    workspace = create(manager)
    result = manager.mark_sent(workspace["workspace_id"])
    assert result["workspace_status"] == "SENT_EXTERNALLY"
    assert result["external_analysis_import_count"] == 0


@pytest.mark.parametrize(
    ("filename", "body", "expected_format"),
    [
        ("response.md", b"# Observations\n\n- Public metadata snapshot.", "md"),
        ("response.txt", b"Observations\n- Public metadata snapshot.", "txt"),
        (
            "response.json",
            canonical_bytes({
                "schema_name": "external_analysis_import",
                "schema_version": "1.0.0",
                "sections": {"hypotheses": ["A bounded hypothesis."]},
            }),
            "json",
        ),
    ],
)
def test_supported_external_analysis_imports(
    manager: ResearchModesManager, filename: str, body: bytes, expected_format: str
) -> None:
    workspace = create(manager)
    analysis, created = manager.import_analysis(
        workspace["workspace_id"], import_payload(filename, body)
    )
    assert created is True
    assert analysis["parsing_result"]["format"] == expected_format
    assert analysis["artifact_class"] == "EXTERNAL_ANALYSIS"
    assert analysis["verification"] == "UNVERIFIED"
    assert analysis["approval"] == "PENDING"
    original = next(manager._analysis_dir(workspace["workspace_id"], analysis["analysis_id"]).glob("original.*"))
    assert original.read_bytes() == body
    assert analysis["content_sha256"] == hashlib.sha256(body).hexdigest()


@pytest.mark.parametrize(
    ("filename", "body"),
    [
        ("response.exe", b"MZ executable"),
        ("response.zip", b"PK\x03\x04 archive"),
        ("../response.md", b"# Observations"),
        ("response.md", b"\x00binary"),
        ("response.md", b"<script>alert(1)</script>"),
        ("response.md", b"<img src=x onerror=alert(1)>"),
        ("response.html", b"<html>payload</html>"),
        ("response.json", b"{malformed"),
        (
            "response.json",
            b'{"schema_name":"external_analysis_import","schema_version":"1.0.0","sections":{"evidence":["bad"]}}',
        ),
    ],
)
def test_unsafe_or_malformed_import_is_rejected(
    manager: ResearchModesManager, filename: str, body: bytes
) -> None:
    workspace = create(manager)
    with pytest.raises(ResearchModesError):
        manager.import_analysis(workspace["workspace_id"], import_payload(filename, body))
    assert manager.list_imports(workspace["workspace_id"])["imports"] == []


def test_oversized_import_is_rejected(manager: ResearchModesManager) -> None:
    workspace = create(manager)
    body = b"x" * (modes_service.MAX_IMPORT_BYTES + 1)
    with pytest.raises(ResearchModesError, match="oversized"):
        manager.import_analysis(workspace["workspace_id"], import_payload("response.txt", body))


def test_identical_import_is_immutable_and_idempotent(manager: ResearchModesManager) -> None:
    workspace = create(manager)
    request = import_payload("response.md", b"# Observations\n- One")
    first, created = manager.import_analysis(workspace["workspace_id"], request)
    path = manager._analysis_dir(workspace["workspace_id"], first["analysis_id"]) / "analysis.json"
    before = path.read_bytes(), path.stat().st_mtime_ns
    second, created_again = manager.import_analysis(workspace["workspace_id"], request)
    assert created is True and created_again is False
    assert first == second
    assert before == (path.read_bytes(), path.stat().st_mtime_ns)
    assert manager.get_workspace(workspace["workspace_id"])["external_analysis_import_count"] == 1


def test_original_external_analysis_download_returns_stored_upload(manager: ResearchModesManager) -> None:
    workspace = create(manager)
    body = b"# Observations\n- Saved external response"
    analysis, _ = manager.import_analysis(
        workspace["workspace_id"], import_payload("response.md", body)
    )

    download = manager.download_original_analysis(workspace["workspace_id"], analysis["analysis_id"])

    assert download["body_bytes"] == body
    assert download["filename"] == "response.md"
    assert download["content_type"] == "text/markdown; charset=utf-8"


@pytest.mark.parametrize("disposition", sorted(modes_service.DISPOSITIONS))
def test_owner_can_mark_each_supported_disposition(
    manager: ResearchModesManager, disposition: str
) -> None:
    workspace = create(manager)
    analysis, _ = manager.import_analysis(
        workspace["workspace_id"], import_payload("response.md", b"# Hypotheses\n- One")
    )
    item = analysis["items"][0]
    reviewed = manager.review_item(
        workspace["workspace_id"], analysis["analysis_id"], item["item_id"], disposition
    )
    assert reviewed["items"][0]["disposition"] == disposition
    assert reviewed["verification"] == "UNVERIFIED"
    assert reviewed["approval"] == "PENDING"


def test_draft_intake_requires_explicit_confirmation(manager: ResearchModesManager) -> None:
    workspace = create(manager)
    analysis, _ = manager.import_analysis(
        workspace["workspace_id"], import_payload("response.md", b"# Possible topics\n- One")
    )
    item = analysis["items"][0]
    manager.review_item(
        workspace["workspace_id"],
        analysis["analysis_id"],
        item["item_id"],
        "READY_FOR_MANUAL_RESEARCH_INTAKE",
    )
    with pytest.raises(ResearchModesError, match=modes_service.INTAKE_CONFIRMATION):
        manager.prepare_draft_intake(workspace["workspace_id"], analysis["analysis_id"], {})


def test_draft_intake_remains_external_unverified_and_does_not_create_downstream_artifacts(
    manager: ResearchModesManager,
) -> None:
    workspace = create(manager)
    analysis, _ = manager.import_analysis(
        workspace["workspace_id"], import_payload("response.md", b"# Possible topics\n- One")
    )
    item = analysis["items"][0]
    manager.review_item(
        workspace["workspace_id"],
        analysis["analysis_id"],
        item["item_id"],
        "READY_FOR_MANUAL_RESEARCH_INTAKE",
    )
    intake = manager.prepare_draft_intake(
        workspace["workspace_id"],
        analysis["analysis_id"],
        {"confirmation": modes_service.INTAKE_CONFIRMATION},
    )
    assert intake["artifact_class"] == "EXTERNAL_ANALYSIS"
    assert intake["verification"] == "UNVERIFIED"
    assert intake["approval"] == "PENDING"
    assert intake["automatic_submission"] is False
    assert intake["target_manual_boundary"] == "owner-research-brief-input/1.0.0"
    all_names = [path.name.casefold() for path in manager.root.rglob("*")]
    assert not any(token in name for token in ("foundation", "evidence_ledger", "production_package") for name in all_names)


def test_workspace_and_import_history_preserve_lineage(manager: ResearchModesManager) -> None:
    workspace = create(manager)
    analysis, _ = manager.import_analysis(
        workspace["workspace_id"], import_payload("response.txt", b"Observation one")
    )
    assert manager.list_workspaces()["workspaces"][0]["workspace_id"] == workspace["workspace_id"]
    assert manager.list_imports(workspace["workspace_id"])["imports"][0]["analysis_id"] == analysis["analysis_id"]
    assert analysis["source_export_ids"] == [EXPORT_ID]
    assert analysis["source_dataset_ids"] == workspace["selected_dataset_ids"]


def test_ui_has_responsive_bounded_layout_and_all_owner_actions() -> None:
    assert "repeat(auto-fit,minmax(320px,1fr))" in RESEARCH_MODES_PAGE
    assert "repeat(auto-fit,minmax(300px,1fr))" in RESEARCH_MODES_PAGE
    assert "@media(max-width:720px)" in RESEARCH_MODES_PAGE
    assert "overflow-x:auto" in RESEARCH_MODES_PAGE
    assert "min-width:0" in RESEARCH_MODES_PAGE
    assert "Tôi muốn nghiên cứu điều gì?" in RESEARCH_MODES_PAGE
    assert "Gửi dữ liệu đã chuẩn bị sang ChatGPT như thế nào?" in RESEARCH_MODES_PAGE
    assert "Đưa câu trả lời của ChatGPT quay lại ở đâu?" in RESEARCH_MODES_PAGE
    assert "Đánh dấu đã gửi cho ChatGPT" in RESEARCH_MODES_PAGE
    assert "Chọn file kết quả" in RESEARCH_MODES_PAGE
    assert "Nhập để xem xét" in RESEARCH_MODES_PAGE
    assert "Tạo bộ dữ liệu khác — Nâng cao" in RESEARCH_MODES_PAGE
    assert "Tải bản gốc" in RESEARCH_MODES_PAGE
    assert "download-original" in RESEARCH_MODES_PAGE


def test_ui_makes_content_intelligence_discoverable_without_refreshing_data() -> None:
    page = RESEARCH_MODES_PAGE
    for text in (
        "Research Modes dùng bộ dữ liệu đã được chuẩn bị để gửi sang ChatGPT.",
        "Trang này không thu hoặc cập nhật dữ liệu.",
        "Mở Content Intelligence",
        "Content Intelligence (Studio)",
        "Cập nhật dữ liệu cho mục tiêu này",
        "Xem chi tiết dữ liệu đang dùng",
        "Tải lại workspace hiện tại.",
        "Không thu hoặc cập nhật dữ liệu.",
    ):
        assert text in page
    assert "http://127.0.0.1:8769/content-intelligence" in page


def test_ui_workspace_data_summary_uses_safe_read_only_fields() -> None:
    page = RESEARCH_MODES_PAGE
    for text in (
        "DỮ LIỆU ĐANG DÙNG",
        "Dữ liệu kênh sở hữu mới đến ngày nào",
        "Snapshot dữ liệu công khai ngày nào",
        "Combined Export được tạo khi nào",
        "Workspace được tạo khi nào",
        "Các nhóm dữ liệu còn thiếu",
        "Trạng thái sẵn sàng",
        "Có dữ liệu nguồn mới hơn hay không",
        "Đã chuẩn bị để tải ZIP",
        "khả năng giữ chân người xem",
        "bình luận",
        "media gốc",
        "caption/phụ đề từ media",
        "Không",
        "Có",
        "Chưa xác định",
        "Hiện hành",
        "Có dữ liệu nguồn mới hơn",
        "Dữ liệu đang cũ dần",
        "Dữ liệu cần làm mới",
        "Dữ liệu chưa đầy đủ",
    ):
        assert text in page
    for text in (
        "Owned-channel observation end date",
        "Public-data snapshot date",
        "Combined Export creation time",
        "Workspace creation time",
        "Missing categories",
        "Newer source revision available",
    ):
        assert text not in page
    assert page.index("id=\"dataHeading\"") < page.index("id=\"sendHeading\"")
    assert "workspaceHasNewerSource" in page
    assert "source_manifest_checksums" in page
    assert "credential" not in page.casefold()
    assert "token" not in page.casefold()
    assert "D:\\" not in page


def test_ui_hides_technical_state_behind_disclosures_and_uses_owner_labels() -> None:
    assert "<summary>Chi tiết kỹ thuật</summary>" in RESEARCH_MODES_PAGE
    assert "workspace_id" in RESEARCH_MODES_PAGE
    assert "source_manifest_checksums" in RESEARCH_MODES_PAGE
    assert "display_label_encoding" in RESEARCH_MODES_PAGE
    assert "HISTORICAL_KNOWN_DISPLAY_LABEL_ENCODING_DEFECT" in RESEARCH_MODES_PAGE
    assert "refresh_lineage" in RESEARCH_MODES_PAGE
    assert "NON_ASCII_SOURCE_LABEL_ENCODING_FIX" in RESEARCH_MODES_PAGE
    assert ".technical-details .details-grid" in RESEARCH_MODES_PAGE
    assert "minmax(min(100%,360px),1fr)" in RESEARCH_MODES_PAGE
    assert ".technical-details .machine" in RESEARCH_MODES_PAGE
    assert "word-break:break-all" in RESEARCH_MODES_PAGE
    assert "Sẵn sàng" in RESEARCH_MODES_PAGE
    assert "Đã gửi ra ngoài" in RESEARCH_MODES_PAGE
    assert "Phân tích bên ngoài" in RESEARCH_MODES_PAGE
    assert "Chưa kiểm chứng" in RESEARCH_MODES_PAGE
    assert "Chờ xem xét" in RESEARCH_MODES_PAGE
    assert "Giữ lại để xem xét" in RESEARCH_MODES_PAGE
    assert "Cần kiểm chứng nguồn" in RESEARCH_MODES_PAGE
    assert "Sẵn sàng đưa vào bước nghiên cứu thủ công" in RESEARCH_MODES_PAGE
    assert "selectedWorkspaceId" in RESEARCH_MODES_PAGE
    assert "mode===\"CHANNEL_CONTINUATION\"" in RESEARCH_MODES_PAGE


def test_v2_routes_create_list_download_import_review_and_intake(manager: ResearchModesManager) -> None:
    context = ui_server.build_app_context(
        root=manager.root,
        public_data_manager=object(),
        research_modes_manager=manager,
    )
    status, created = ui_server.dispatch_v2_request(
        "POST", "/api/v2/research-modes/workspaces", payload("MARKET_DISCOVERY"), context=context
    )
    assert status == 201
    workspace = created["workspace"]
    encoded_workspace = workspace["workspace_id"].replace(":", "%3A")
    assert ui_server.dispatch_v2_request(
        "GET", "/api/v2/research-modes/workspaces", context=context
    )[1]["workspaces"]
    assert ui_server.dispatch_v2_request(
        "GET", f"/api/v2/research-modes/workspaces/{encoded_workspace}/download", context=context
    )[1]["content_type"] == "application/zip"
    status, imported = ui_server.dispatch_v2_request(
        "POST",
        f"/api/v2/research-modes/workspaces/{encoded_workspace}/imports",
        import_payload("response.md", b"# Possible topics\n- One"),
        context=context,
    )
    assert status == 201
    analysis = imported["analysis"]
    item = analysis["items"][0]
    encoded_analysis = analysis["analysis_id"].replace(":", "%3A")
    original_download = ui_server.dispatch_v2_request(
        "GET",
        f"/api/v2/research-modes/workspaces/{encoded_workspace}/imports/{encoded_analysis}/download-original",
        context=context,
    )
    assert original_download[1]["__binary__"] == b"# Possible topics\n- One"
    assert original_download[1]["filename"] == "response.md"
    path = (
        f"/api/v2/research-modes/workspaces/{encoded_workspace}/imports/"
        f"{encoded_analysis}/items/{item['item_id'].replace(':', '%3A')}/review"
    )
    assert ui_server.dispatch_v2_request(
        "POST", path, {"disposition": "KEEP_FOR_REVIEW"}, context=context
    )[0] == 200


def test_page_route_is_present_without_changing_existing_pages() -> None:
    source = Path(ui_server.__file__).read_text(encoding="utf-8")
    assert 'parsed.path == "/research-modes"' in source
    assert 'parsed.path == "/public-data"' in source
    assert 'parsed.path == "/"' in source

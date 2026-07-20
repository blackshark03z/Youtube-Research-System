from __future__ import annotations

import hashlib
import json
import zipfile
from io import BytesIO

from research_system.content_development.legacy import (
    channel_production_export,
    channel_projects,
    channel_workspace,
    ui_server,
)


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _research_package_project(tmp_path):
    root = tmp_path / "runtime"
    channel_workspace.create_channel_workspace(
        root,
        "mist_of_ages",
        "Mist of Ages",
        "UCYVuamt3HabLFAicDxcsMdg",
        "@mistofages",
    )
    project = root / "channels" / "mist_of_ages" / "projects" / "20260720_high_depth"
    project.mkdir(parents=True)
    (project / "content.md").write_text("## Narration\n\nApproved narration.\n", encoding="utf-8")
    (project / "publishing_package.md").write_text("# Approved package\n", encoding="utf-8")
    _write_json(
        project / "content_project_manifest.json",
        {
            "channel_id": "mist_of_ages",
            "youtube_channel_id": "UCYVuamt3HabLFAicDxcsMdg",
            "topic_candidate_id": "topic:test",
            "workflow_version": "1.1.0",
            "project_status": "PRODUCTION_READY",
            "created_at": "2026-07-20T00:00:00Z",
            "updated_at": "2026-07-20T01:00:00Z",
        },
    )
    _write_json(
        project / "project_status.json",
        {
            "project_slug": "20260720_high_depth",
            "channel_id": "mist_of_ages",
            "youtube_channel_id": "UCYVuamt3HabLFAicDxcsMdg",
            "selected_topic_id": "topic:test",
            "workflow_version": "1.1.0",
            "status": "PRODUCTION_READY",
            "content_profile": "LONG_FORM_HIGH_DEPTH_V1",
            "package_id": "package:test",
            "package_version": "1.0.1",
            "operator_export_authorized": True,
            "next_operator_action": "Import the approved package.",
        },
    )
    _write_json(
        project / "final_output_identity.json",
        {
            "package_id": "package:test",
            "package_version": "1.0.1",
            "content_checksum": _sha256(project / "content.md"),
            "publishing_package_checksum": _sha256(project / "publishing_package.md"),
        },
    )
    _write_json(
        project / "package_validation_report.json",
        {"validation_verdict": "PASS", "validation_failures": []},
    )
    _write_json(
        project / "production_handoff.json",
        {
            "package_id": "package:test",
            "production_handoff_id": "handoff:test",
            "integrity_checks": {"checksums_valid": True, "package_identity_matches": True},
        },
    )
    return root, project


def test_modern_research_package_is_listed_and_export_ready(tmp_path):
    root, project_dir = _research_package_project(tmp_path)

    projects = channel_projects.list_channel_projects(root, "mist_of_ages")
    assert [project["project_slug"] for project in projects] == ["20260720_high_depth"]
    assert projects[0]["status"] == "PRODUCTION_READY"
    assert projects[0]["project_type"] == "research_package"

    project = channel_projects.load_channel_project(root, "mist_of_ages", "20260720_high_depth")
    summary = channel_production_export.build_production_package_summary(
        root,
        "mist_of_ages",
        "20260720_high_depth",
        project=project,
        project_dir=project_dir,
    )
    assert summary["ready_for_export"] is True
    assert summary["lifecycle"] == "PRODUCTION_READY"
    assert summary["errors"] == []

    download = channel_production_export.build_production_package_download(
        root,
        "mist_of_ages",
        "20260720_high_depth",
        project=project,
        project_dir=project_dir,
    )
    with zipfile.ZipFile(BytesIO(download["body_bytes"])) as archive:
        assert sorted(archive.namelist()) == [
            "content.md",
            "manifest.json",
            "production_handoff.json",
            "publishing_package.md",
        ]


def test_channel_api_exposes_runtime_and_ui_auto_selection_contract(tmp_path):
    root, _ = _research_package_project(tmp_path)
    status, payload = ui_server.dispatch_v2_request(
        "GET",
        "/api/v2/channels",
        context=ui_server.build_app_context(root=root),
    )
    assert status == 200
    assert payload["channels"][0]["channel_slug"] == "mist_of_ages"
    assert payload["runtime"]["active_root"] == str(root.resolve())
    assert 'state.channels.length === 1 ? state.channels[0].channel_slug : null' in ui_server.HTML_PAGE
    assert "projects.length >= 1" in ui_server.HTML_PAGE
    assert 'productionReadyProjects.length === 1 ? productionReadyProjects[0].project_slug : null' in ui_server.HTML_PAGE
    assert "Export Package for YouTube Auto" in ui_server.HTML_PAGE
    assert "do not create a blank replacement channel" in ui_server.HTML_PAGE


def test_runtime_diagnostics_find_portable_sibling_channel_workspace(tmp_path):
    repository = tmp_path / "renamed-research-repository"
    active_root = repository / "empty_runtime"
    canonical_root = repository / "channel_workspaces" / "mist_of_ages"
    active_root.mkdir(parents=True)
    channel_workspace.create_channel_workspace(
        canonical_root,
        "mist_of_ages",
        "Mist of Ages",
        "UCYVuamt3HabLFAicDxcsMdg",
        "@mistofages",
    )

    diagnostics = ui_server._runtime_diagnostics(active_root)

    assert diagnostics["canonical_data_detected_elsewhere"] is True
    assert diagnostics["canonical_runtime_candidates"] == [str(canonical_root.resolve())]

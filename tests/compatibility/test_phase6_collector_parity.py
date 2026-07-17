from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from research_system.content_development.legacy import channel_output_parser
from research_system.content_development.workspace.service import open_channel


ROOT = Path(__file__).resolve().parents[2]
COLLECTOR_ROOT = (
    ROOT.parent / "canonical_audit_20260717_1918" / "research_system_sources"
    / "extracted_components" / "YT_input_collector_source_snapshot_2026-07-17" / "YT input collector"
)
CANONICAL_ZIP = ROOT.parent / "canonical_audit_20260717_1918" / "research_system_sources" / "YT_input_collector_source_snapshot_2026-07-17.zip"
EXPECTED_ZIP_SHA256 = "BF805F38E801AD250B89E0842883FD15B3A72CF47F9B247BE216F993D2D8BE5D"


def test_migrated_legacy_modules_are_source_exact_except_relative_imports() -> None:
    if not COLLECTOR_ROOT.exists():
        pytest.skip("Canonical Collector snapshot unavailable")
    names = [
        "channel_workspace.py", "channel_projects.py", "channel_workflow.py",
        "channel_workflow_write.py", "channel_workflow_contracts.py", "channel_prompt_bundle.py",
        "channel_output_parser.py", "channel_production_export.py", "channel_analytics_collector.py",
        "channel_metrics.py", "channel_oauth.py", "channel_oauth_browser.py", "ui_server.py",
    ]
    migrated_root = ROOT / "src/research_system/content_development/legacy"
    for name in names:
        canonical = (COLLECTOR_ROOT / "scripts" / name).read_text(encoding="utf-8")
        expected = canonical.replace("from scripts import", "from . import")
        assert (migrated_root / name).read_text(encoding="utf-8") == expected, name


def test_prompt_and_workflow_assets_match_canonical_bytes() -> None:
    if not COLLECTOR_ROOT.exists():
        pytest.skip("Canonical Collector snapshot unavailable")
    migrated = ROOT / "src/research_system/content_development/prompts/assets/workflows"
    for source in (COLLECTOR_ROOT / "workflows").rglob("*"):
        if source.is_file():
            assert source.read_bytes() == (migrated / source.relative_to(COLLECTOR_ROOT / "workflows")).read_bytes()


def _run_project_fixture(pythonpath: Path, migrated: bool, target: Path) -> dict:
    imports = (
        "from research_system.content_development.legacy import channel_workspace as cw, channel_projects as cp, channel_workflow as wf"
        if migrated else
        "from scripts import channel_workspace as cw, channel_projects as cp, channel_workflow as wf"
    )
    code = f"""
import json,sys
from pathlib import Path
{imports}
root=Path(sys.argv[1])
cw.utc_now_iso=lambda:'2026-07-17T12:00:00+00:00'
cp.utc_now_iso=lambda:'2026-07-17T12:00:00+00:00'
cw.create_channel_workspace(root,'mist_of_ages','Mist of Ages','UCALPHA001','@alpha')
(root/'channels/mist_of_ages/metrics/channel_metrics.csv').write_text('metric,status\\nreach,PENDING\\n',encoding='utf-8',newline='\\n')
binding=wf.resolve_explicit_channel_workflow_binding(root,'mist_of_ages','mist_of_ages_assisted_content','3')
project=cp.create_channel_project(root,'mist_of_ages','video_fixture_001','https://www.youtube.com/watch?v=video_fixture_001',{{'title':'Fixture competitor','channelTitle':'Competitor','duration':'PT10M'}},project_name='harbor machine',created_at='2026-07-17T12:00:00+00:00',workflow_binding=binding)
print(json.dumps(project,sort_keys=True))
"""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(pythonpath)
    result = subprocess.run([sys.executable, "-c", code, str(target)], capture_output=True, text=True, env=env, check=True)
    return json.loads(result.stdout)


def test_channel_and_project_creation_output_parity(tmp_path: Path) -> None:
    if not COLLECTOR_ROOT.exists():
        pytest.skip("Canonical Collector snapshot unavailable")
    canonical_root = tmp_path / "canonical"
    migrated_root = tmp_path / "migrated"
    shutil.copytree(COLLECTOR_ROOT / "workflows", canonical_root / "workflows")
    shutil.copytree(COLLECTOR_ROOT / "workflows", migrated_root / "workflows")
    canonical = _run_project_fixture(COLLECTOR_ROOT, False, canonical_root)
    migrated = _run_project_fixture(ROOT / "src", True, migrated_root)
    assert canonical == migrated
    project_rel = Path("channels/mist_of_ages/projects") / canonical["project_slug"]
    for relative in [
        "channel.json", "channel_profile.md", "channel_learnings_master.md",
        f"projects/{canonical['project_slug']}/project.json",
        f"projects/{canonical['project_slug']}/input/competitor_reference.md",
        f"projects/{canonical['project_slug']}/research/competitor_transcript.md",
    ]:
        assert (canonical_root / "channels/mist_of_ages" / relative).read_bytes() == (
            migrated_root / "channels/mist_of_ages" / relative
        ).read_bytes()
    assert (canonical_root / project_rel).is_dir()


def test_output_parser_markdown_contract_parity() -> None:
    definition = {
        "artifacts": [
            {"artifact_id": "content", "display_name": "Content", "relative_path": "content.md"},
            {"artifact_id": "publishing_package", "display_name": "Package", "relative_path": "publishing_package.md"},
        ]
    }
    contract = {
        "response_mode": "MULTI_ARTIFACT_PROMPT_NATIVE",
        "artifacts": [
            {"artifact_id": "content", "native_marker": "=== FILE 1: content.md ===", "required_headings": []},
            {"artifact_id": "publishing_package", "native_marker": "=== FILE 2: publishing_package.md ===", "required_headings": []},
        ],
    }
    output = "=== FILE 1: content.md ===\nFinal content.\n=== FILE 2: publishing_package.md ===\n# Package\n"
    artifacts, validation = channel_output_parser._parse_output_against_contract(output, contract, definition)
    assert validation["errors"] == []
    assert [item["filename"] for item in artifacts] == ["content.md", "publishing_package.md"]


def test_legacy_help_and_warning_streams_are_separate(capsys: pytest.CaptureFixture[str]) -> None:
    scripts_dir = str(ROOT)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from scripts import ui_server
    ui_server.main(["--help"])
    captured = capsys.readouterr()
    assert captured.out.startswith("usage:")
    assert "DEPRECATION" not in captured.out
    assert "DEPRECATION" in captured.err


def test_existing_workspace_reopen_does_not_change_channel_bytes(tmp_path: Path) -> None:
    from tests.fixtures.phase6_fixture import setup_channel
    setup_channel(tmp_path)
    path = tmp_path / "channels/channel_alpha/channel.json"
    before = path.read_bytes()
    open_channel(tmp_path, "channel_alpha")
    assert path.read_bytes() == before


def test_canonical_snapshot_zip_is_unchanged() -> None:
    if not CANONICAL_ZIP.exists():
        pytest.skip("Canonical Collector ZIP unavailable")
    import hashlib
    assert hashlib.sha256(CANONICAL_ZIP.read_bytes()).hexdigest().upper() == EXPECTED_ZIP_SHA256

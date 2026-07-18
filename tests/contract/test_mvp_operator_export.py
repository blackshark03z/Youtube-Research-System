from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from research_system.production_handoff.service import export_handoff
from research_system.production_package.format_contract import select_content_format
from research_system.production_package.service import PackageValidationError, export_operator_package
from research_system.shared.storage.atomic import sha256_file
from research_system.shared.storage.atomic import atomic_write_json, read_json
from tests.fixtures.phase6_fixture import FIXED_CLOCK, build_ready_project


EXPECTED_OPERATOR_FILES = {
    "00_STATUS.md",
    "ARTIFACT_PROVENANCE.json",
    "SHA256SUMS.txt",
    "content.md",
    "package_review.md",
    "package_validation_report.json",
    "production_handoff.json",
    "publishing_package.md",
}


def _handoff(tmp_path: Path) -> tuple[Path, Path]:
    project, manifest, _ = build_ready_project(tmp_path)
    export_handoff(
        project,
        workspace_root=tmp_path,
        portfolio_id="portfolio_fixture",
        export_relative_root=f"{manifest['workspace_location']}/production_handoff",
        clock=FIXED_CLOCK,
    )
    return project, project / "production_handoff/v1"


def test_valid_operator_export_is_complete_immutable_and_portable(tmp_path: Path) -> None:
    project, handoff = _handoff(tmp_path)
    output = tmp_path / "operator_outputs/channel/project/research_package_v1.0.0"
    result = export_operator_package(project, handoff, output, clock=FIXED_CLOCK)
    assert result["status"] == "PRODUCTION_PACKAGE_EXPORT_READY"
    assert {path.name for path in output.iterdir()} == EXPECTED_OPERATOR_FILES
    assert (output / "content.md").read_bytes() == (handoff / "content.md").read_bytes()
    assert (output / "publishing_package.md").read_bytes() == (handoff / "publishing_package.md").read_bytes()
    raw = "\n".join(path.read_text(encoding="utf-8", errors="ignore") for path in output.iterdir() if path.suffix in {".md", ".json", ".txt"})
    assert not any(marker in raw for marker in ("C:\\", "/mnt/", "api_key", "Bearer "))
    with pytest.raises(FileExistsError):
        export_operator_package(project, handoff, output, clock=FIXED_CLOCK)


def test_valid_long_form_project_can_export(tmp_path: Path) -> None:
    project, manifest, _ = build_ready_project(tmp_path)
    select_content_format(project, profile="LONG_FORM")
    narration = "\n".join(f"## Synthetic Chapter {index}\n" for index in range(1, 6))
    narration += "\nHarbor logistics " + " ".join("fixture" for _ in range(1200))
    (project / "workflow/narration_v1.md").write_text(narration, encoding="utf-8")
    (project / "content.md").write_text(narration, encoding="utf-8")
    identity_path = project / "final_output_identity.json"
    identity = read_json(identity_path)
    identity["content_checksum"] = sha256_file(project / "content.md")
    atomic_write_json(identity_path, identity)
    handoff_payload = export_handoff(
        project,
        workspace_root=tmp_path,
        portfolio_id="portfolio_fixture",
        export_relative_root=f"{manifest['workspace_location']}/production_handoff",
        clock=FIXED_CLOCK,
    )
    assert handoff_payload["handoff_status"] == "EXPORTED"
    output = tmp_path / "long-form-output"
    result = export_operator_package(project, project / "production_handoff/v1", output, clock=FIXED_CLOCK)
    assert result["status"] == "PRODUCTION_PACKAGE_EXPORT_READY"
    assert json.loads((output / "package_validation_report.json").read_text())["format_validation"]["selected_format_profile"] == "LONG_FORM"


def test_invalid_long_form_export_fails_closed(tmp_path: Path) -> None:
    project, handoff = _handoff(tmp_path)
    select_content_format(project, profile="LONG_FORM")
    output = tmp_path / "blocked"
    with pytest.raises(PackageValidationError, match="NARRATION_WORD_COUNT_BELOW_MINIMUM"):
        export_operator_package(project, handoff, output, clock=FIXED_CLOCK)
    assert not output.exists()


def test_checksums_and_provenance_verify(tmp_path: Path) -> None:
    project, handoff = _handoff(tmp_path)
    output = tmp_path / "output"
    export_operator_package(project, handoff, output, clock=FIXED_CLOCK)
    for line in (output / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ", 1)
        assert sha256_file(output / name).lower() == expected
    provenance = json.loads((output / "ARTIFACT_PROVENANCE.json").read_text(encoding="utf-8"))
    assert provenance["operator_output_is_source_of_truth"] is False
    assert all("path" not in item for item in provenance["source_files"])


@pytest.mark.skipif(
    not Path(r"D:\Youtube\youtube_auto_package_binding_pilot01\scripts\import_research_handoff.py").is_file(),
    reason="external read-only YouTube Auto pilot worktree is unavailable",
)
def test_current_youtube_auto_importer_accepts_canonical_three_file_fixture(tmp_path: Path) -> None:
    _, handoff = _handoff(tmp_path)
    script = Path(r"D:\Youtube\youtube_auto_package_binding_pilot01\scripts\import_research_handoff.py")
    result = subprocess.run(
        [sys.executable, str(script), "--handoff-dir", str(handoff), "--project", "compatibility-fixture", "--projects-root", str(tmp_path / "youtube-auto-projects")],
        cwd=script.parent.parent,
        capture_output=True,
        text=True,
        env=dict(os.environ),
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert "APPROVED_PACKAGE_BOUND" in result.stdout


@pytest.mark.skipif(
    not Path(r"D:\Youtube\youtube_content_operating_system\channel_workspaces\mist_of_ages\channels\mist_of_ages\projects\20260718_roman-veterans-land-loyalty\production_handoff\v1").is_dir(),
    reason="durable Pilot 01 package is unavailable",
)
def test_pilot01_canonical_package_is_byte_immutable_and_documented_not_for_publication() -> None:
    project = Path(r"D:\Youtube\youtube_content_operating_system\channel_workspaces\mist_of_ages\channels\mist_of_ages\projects\20260718_roman-veterans-land-loyalty")
    expected = {
        "content.md": "2825d95b684d6b5ce3b27b3f58853cd1a98a35ff757b6998d553a804479a99da",
        "publishing_package.md": "b659d1f0d378d2826fee46e56e776d0699470d75efa7ab8785117a0f5285004c",
        "production_handoff.json": "47f18aa5024e9706cc498c6eb4bfde078f9e54874e0c0f2048a9ea5553abbb7b",
    }
    handoff = project / "production_handoff/v1"
    assert {name: sha256_file(handoff / name).lower() for name in expected} == expected
    report = json.loads((Path(r"D:\Youtube\youtube_content_operating_system\operator_outputs\mist_of_ages\20260718_roman-veterans-land-loyalty\research_package_v1.0.0\package_validation_report.json")).read_text())
    assert report["publication_status"] == "NOT_FOR_PUBLICATION"
    assert report["format_validation"]["validation_verdict"] == "BLOCKED"

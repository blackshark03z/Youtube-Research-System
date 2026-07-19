from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from research_system.__main__ import status_payload
from research_system.offline_flow import run_offline_flow
from research_system.shared.schemas.registry import SchemaRegistry


ROOT = Path(__file__).resolve().parents[2]


def test_release_version_and_truthful_status() -> None:
    status = status_payload()
    assert status["research_system_version"] == "1.1.0"
    assert status["modules"]["production_system_youtube_auto"] == "EXTERNAL_UNCHANGED"
    assert status["modules"]["learning_system"] == "NOT_IMPLEMENTED"


def test_schema_registry_and_offline_fixtures_remain_source_portable(tmp_path: Path) -> None:
    registry = SchemaRegistry.from_repository()
    assert registry.readiness() == "READY"
    result = run_offline_flow(tmp_path / "flow", operator_verdict="HOLD")
    assert result["status"] == "HOLD_STOPPED"


def test_packaging_declares_runtime_data_and_excludes_nonportable_provenance() -> None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"schemas/1.0.0"' in text
    assert '"examples/valid"' in text
    assert "content_development/prompts/assets/workflows/*/*/source_provenance.json" in text
    assert (ROOT / "src/research_system/content_development/prompts/assets/workflows/mist_of_ages_assisted_content/v3/source_provenance.json").is_file()


def test_operator_document_set_is_complete_and_has_no_codex_path() -> None:
    required = {
        "QUICKSTART.md", "INSTALLATION.md", "OPERATOR_PLAYBOOK.md", "CLI_REFERENCE.md",
        "CONFIGURATION_GUIDE.md", "CHANNEL_SETUP_GUIDE.md", "DOMAIN_PROFILE_GUIDE.md",
        "RESEARCH_WORKFLOW_GUIDE.md", "PRODUCTION_HANDOFF_GUIDE.md", "LEGACY_MIGRATION_GUIDE.md",
        "TROUBLESHOOTING.md", "BACKUP_AND_RECOVERY.md", "RELEASE_NOTES_v0.5.0.md",
        "INTERNAL_LICENSE_STATUS.md",
    }
    for name in required:
        text = (ROOT / "docs" / name).read_text(encoding="utf-8")
        assert "C:\\Users\\ADMIN" not in text
        assert "referenced-chatgpt-conversation" not in text
        assert "canonical_audit_" not in text


def test_live_acceptance_is_conditional_and_does_not_name_youtube_auto_command() -> None:
    for suffix in ("ps1", "sh"):
        text = (ROOT / "scripts" / f"run_phase7_live_acceptance.{suffix}").read_text(encoding="utf-8")
        assert "SKIPPED_NO_API_KEY" in text
        assert "youtube_auto" not in text.casefold()


def test_cli_help_surface_is_stable() -> None:
    commands = (
        ("discover", "topic-scan"), ("discover", "market-scan"),
        ("competitor", "video-probe"), ("competitor", "dataset-build"),
        ("topic", "decide"), ("content", "project-create"), ("content", "status"),
        ("content", "prepare"), ("content", "validate"), ("handoff", "export"),
        ("package", "format-select"), ("package", "validate"), ("package", "export"),
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    for command in commands:
        result = subprocess.run(
            [sys.executable, "-m", "research_system", *command, "--help"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, command
        assert "usage:" in result.stdout.casefold()


def test_release_builder_uses_internal_manifest_contract() -> None:
    text = (ROOT / "scripts/build_phase7_release.py").read_text(encoding="utf-8")
    for field in (
        "release_name", "release_version", "release_status", "git_commit", "git_tag",
        "schema_catalog_version", "workflow_version", "supported_python_versions",
        "included_modules", "excluded_systems", "test_summary", "live_acceptance_status",
        "source_snapshot_checksums", "release_file_checksum", "created_at", "known_risks",
        "license_status",
    ):
        assert json.dumps(field) in text

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path


TOP_LEVEL_FILES = (
    ".env.example",
    ".gitattributes",
    ".gitignore",
    "CHANGELOG.md",
    "INTERNAL_LICENSE_STATUS.md",
    "README.md",
    "pyproject.toml",
    "market_queries.csv",
    "youtube_competitor_dataset.py",
    "youtube_competitor_probe.py",
    "youtube_topic_opportunity_scan.py",
    "yt_input_collector.py",
    "yt_market_scan.py",
)
DOC_FILES = (
    "QUICKSTART.md",
    "INSTALLATION.md",
    "OPERATOR_PLAYBOOK.md",
    "CLI_REFERENCE.md",
    "CONFIGURATION_GUIDE.md",
    "CHANNEL_SETUP_GUIDE.md",
    "DOMAIN_PROFILE_GUIDE.md",
    "RESEARCH_WORKFLOW_GUIDE.md",
    "PRODUCTION_HANDOFF_GUIDE.md",
    "LEGACY_MIGRATION_GUIDE.md",
    "TROUBLESHOOTING.md",
    "BACKUP_AND_RECOVERY.md",
    "RELEASE_NOTES_v0.5.0.md",
    "RELEASE_NOTES_v0.5.1.md",
    "PHASE_PATCH_ACCEPTANCE_v0.5.1.md",
    "INTERNAL_LICENSE_STATUS.md",
    "TEST_REPORT_PHASE7.md",
    "SECRET_SCAN_REPORT_PHASE7.md",
    "PHASE7_ACCEPTANCE_REPORT.md",
    "RISK_REGISTER.md",
)
SCRIPT_FILES = (
    "run_all_tests.ps1",
    "run_all_tests.sh",
    "run_fast_tests.ps1",
    "run_fast_tests.sh",
    "run_slow_tests.ps1",
    "run_slow_tests.sh",
    "run_phase7_clean_install.ps1",
    "run_phase7_clean_install.sh",
    "run_phase7_cli_acceptance.py",
    "run_phase7_live_acceptance.ps1",
    "run_phase7_live_acceptance.sh",
    "run_phase7_offline_acceptance.py",
    "run_phase7_offline_acceptance.ps1",
    "run_phase7_offline_acceptance.sh",
    "scan_release_secrets.py",
    "ui_server.py",
    "validate_phase7_outputs.py",
)
SKIP_NAMES = {".git", ".venv", "__pycache__", ".pytest_cache", "build", "dist", ".live_acceptance"}
FORBIDDEN_FILES = {".env", "youtube_api_key.txt", "youtube_api_keys.env", "youtube_oauth_client.json"}
FORBIDDEN_TEXT = ("C:\\Users\\ADMIN", "D:\\Youtube", "/mnt/data/")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def copy_tree(source: Path, target: Path, *, omit_provenance: bool = False) -> None:
    for path in source.rglob("*"):
        relative = path.relative_to(source)
        if any(part in SKIP_NAMES for part in relative.parts):
            continue
        if path.is_dir():
            continue
        if path.name in FORBIDDEN_FILES or path.suffix.lower() in {".zip", ".pyc", ".pyo"}:
            continue
        if omit_provenance and path.name == "source_provenance.json":
            continue
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)


def payload_manifest(root: Path) -> list[dict[str, str]]:
    return [
        {"path": path.relative_to(root).as_posix(), "sha256": sha256(path)}
        for path in sorted(root.rglob("*"))
        if path.is_file() and path.name not in {"CHECKSUM_MANIFEST_PHASE7.txt", "RELEASE_MANIFEST.json"}
    ]


def security_check(root: Path) -> None:
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.name in FORBIDDEN_FILES or any(part in SKIP_NAMES for part in path.relative_to(root).parts):
            raise ValueError(f"forbidden release path: {path.relative_to(root)}")
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if path.suffix.lower() in {".py", ".ps1", ".sh"}:
            continue
        for value in FORBIDDEN_TEXT:
            if value in text:
                raise ValueError(f"non-portable source reference in release: {path.relative_to(root)}")


def build(args: argparse.Namespace) -> dict[str, str]:
    source = args.source.resolve()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    release_slug = args.release_version.replace(".", "_")
    zip_path = output / f"research_system_v{args.release_version}_internal.zip"
    if zip_path.exists():
        raise FileExistsError(zip_path)
    with tempfile.TemporaryDirectory(prefix=f"research-system-v{args.release_version}-") as temporary:
        stage = Path(temporary) / f"research_system_v{release_slug}_internal"
        stage.mkdir()
        for name in TOP_LEVEL_FILES:
            shutil.copy2(source / name, stage / name)
        for directory in ("config", "examples", "schemas", "tests", "tests_slow"):
            copy_tree(source / directory, stage / directory)
        copy_tree(source / "src", stage / "src", omit_provenance=True)
        (stage / "docs").mkdir()
        for name in DOC_FILES:
            shutil.copy2(source / "docs" / name, stage / "docs" / name)
        (stage / "scripts").mkdir()
        for name in SCRIPT_FILES:
            shutil.copy2(source / "scripts" / name, stage / "scripts" / name)

        files = payload_manifest(stage)
        checksum_lines = ["PHASE 7 RELEASE PAYLOAD SHA256", *[f"{item['sha256']}  {item['path']}" for item in files]]
        (stage / "CHECKSUM_MANIFEST_PHASE7.txt").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8", newline="\n")
        manifest = {
            "release_name": "Research System Internal Release",
            "release_version": args.release_version,
            "release_status": "INTERNAL",
            "git_commit": args.git_commit,
            "git_tag": args.git_tag,
            "schema_catalog_version": "1.0.0",
            "workflow_version": "3",
            "supported_python_versions": ["3.11"],
            "included_modules": [
                "Shared Core", "Market Discovery", "Competitor Research", "Topic Decision",
                "Content Development", "Production Handoff",
            ],
            "excluded_systems": ["YouTube Auto", "Production implementation", "Learning System"],
            "test_summary": args.test_summary,
            "live_acceptance_status": args.live_status,
            "source_snapshot_checksums": {
                "research_system_sources.zip": "E0D8378D9BE9CBA4F1EC9416F2DA9BB38C28AD046FD13173AD05A17E87FF9739",
                "YT_input_collector_source_snapshot_2026-07-17.zip": "BF805F38E801AD250B89E0842883FD15B3A72CF47F9B247BE216F993D2D8BE5D",
            },
            "release_file_checksum": "EXTERNAL_SHA256_SIDECAR",
            "created_at": args.created_at,
            "known_risks": [
                "Live YouTube acceptance may be skipped when no API key is configured.",
                "Project-wide public licensing remains unresolved.",
                "Legacy non-portable source provenance metadata is intentionally excluded from the package.",
            ],
            "license_status": "INTERNAL_USE_ONLY_PUBLIC_LICENSE_UNRESOLVED",
        }
        (stage / "RELEASE_MANIFEST.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        security_check(stage)
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted(stage.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(stage).as_posix())

    release_sha = sha256(zip_path)
    external = dict(manifest)
    external["release_file_checksum"] = release_sha
    manifest_path = output / "RELEASE_MANIFEST.json"
    manifest_path.write_text(json.dumps(external, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    checksum_path = output / "CHECKSUM_MANIFEST_PHASE7.txt"
    checksum_path.write_text(f"SHA256  {release_sha}  {zip_path.name}\n", encoding="utf-8", newline="\n")
    (output / f"{zip_path.name}.sha256").write_text(f"{release_sha}  {zip_path.name}\n", encoding="ascii", newline="\n")
    return {"release_zip": str(zip_path), "release_sha256": release_sha, "manifest": str(manifest_path)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the whitelisted internal Research System release.")
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--release-version", default="0.5.1")
    parser.add_argument("--git-commit", required=True)
    parser.add_argument("--git-tag", required=True)
    parser.add_argument("--test-summary", default="207 fast + 39 subtests; 4 slow; Phase 7 acceptance PASS")
    parser.add_argument("--live-status", default="SKIPPED_NO_API_KEY")
    parser.add_argument("--created-at", default=datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"))
    args = parser.parse_args()
    print(json.dumps(build(args), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

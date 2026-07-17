from __future__ import annotations

from pathlib import Path
from typing import Any

from ..shared.storage.atomic import read_json, sha256_file


def evaluate_integrity(project_dir: Path | str) -> tuple[dict[str, bool], list[str], dict[str, Any]]:
    project_dir = Path(project_dir)
    project = read_json(project_dir / "content_project_manifest.json")
    package = read_json(project_dir / "workflow" / "locked_package_reference.json")
    identity = read_json(project_dir / "final_output_identity.json")
    red_team = read_json(project_dir / "workflow" / "red_team_report.json")
    channel_profile = read_json(project_dir / "input" / "channel_profile.json")
    content = project_dir / "content.md"
    publishing = project_dir / "publishing_package.md"
    content_exists = content.is_file()
    publishing_exists = publishing.is_file()
    content_checksum = sha256_file(content) if content_exists else None
    publishing_checksum = sha256_file(publishing) if publishing_exists else None
    same_project = (
        package.get("content_project_id") == project.get("content_project_id")
        == identity.get("content_project_id")
        and channel_profile.get("channel_id") == project.get("channel_id")
    )
    package_matches = (
        identity.get("package_id") == package.get("package_id")
        and identity.get("package_version") == package.get("package_version")
    )
    checksums_valid = (
        content_exists
        and publishing_exists
        and identity.get("content_checksum") == content_checksum
        and identity.get("publishing_package_checksum") == publishing_checksum
    )
    thumbnail = package.get("extensions", {}).get("thumbnail_concept")
    checks = {
        "content_exists": content_exists,
        "publishing_package_exists": publishing_exists,
        "package_approved": package.get("approval_status") == "APPROVED",
        "package_identity_matches": package_matches,
        "title_present": bool(str(package.get("primary_title", "")).strip()),
        "thumbnail_concept_present": bool(str(thumbnail or "").strip()),
        "narration_present": content_exists and bool(content.read_text(encoding="utf-8").strip()),
        "no_forbidden_claims_known": red_team.get("status") == "PASS"
        and not any(item.get("code") == "FORBIDDEN_CLAIM" for item in red_team.get("blocking_findings", [])),
        "artifacts_same_project": same_project,
        "checksums_valid": checksums_valid,
    }
    reasons = sorted(name for name, passed in checks.items() if not passed)
    context = {
        "project": project,
        "package": package,
        "identity": identity,
        "content_checksum": content_checksum,
        "publishing_checksum": publishing_checksum,
    }
    return checks, reasons, context

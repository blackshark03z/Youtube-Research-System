from __future__ import annotations

from pathlib import Path
from typing import Any

from ..shared.storage.atomic import atomic_write_json, read_json
from .exporters import write_artifact
from .projects.manifest import load_manifest
from .projects.service import transition_project


def _publishing_markdown(package: dict[str, Any], *, description: str, hashtags: list[str]) -> str:
    thumbnail = package.get("extensions", {}).get("thumbnail_concept", "")
    return (
        "# Publishing Package\n\n"
        f"- Project ID: {package['content_project_id']}\n"
        f"- Package ID: {package['package_id']}\n"
        f"- Package version: {package['package_version']}\n"
        f"- Primary title: {package['primary_title']}\n"
        f"- Thumbnail concept: {thumbnail}\n"
        f"- Package promise: {package['package_promise']}\n"
        f"- Demand anchor: {package['demand_anchor']}\n"
        f"- Opening proof: {package['first_15_second_proof']}\n"
        f"- Approval status: {package['approval_status']}\n\n"
        "## Description\n\n"
        f"{description.strip()}\n\n"
        "## Hashtags\n\n"
        f"{' '.join(hashtags)}\n"
    )


def finalize_content(
    project_dir: Path | str,
    *,
    description: str,
    hashtags: list[str] | None = None,
    content_format_version: str = "1.0.0",
) -> dict[str, Any]:
    project_dir = Path(project_dir)
    project = load_manifest(project_dir)
    if project["project_status"] != "RED_TEAM":
        raise ValueError("final content requires a passed RED_TEAM state")
    red_team = read_json(project_dir / "workflow" / "red_team_report.json")
    if red_team["status"] != "PASS":
        raise ValueError("blocking red-team findings prevent final content")
    package = read_json(project_dir / "workflow" / "locked_package_reference.json")
    narration = (project_dir / "workflow" / "narration_v1.md").read_text(encoding="utf-8")
    if package["approval_status"] != "APPROVED":
        raise ValueError("final content requires an approved package")

    content_entry = write_artifact(
        project_dir,
        "content.md",
        narration,
        artifact_id="content",
        artifact_type="content_md",
        approval_status="APPROVED",
        format_version=content_format_version,
    )
    publishing_entry = write_artifact(
        project_dir,
        "publishing_package.md",
        _publishing_markdown(package, description=description, hashtags=hashtags or []),
        artifact_id="publishing_package",
        artifact_type="publishing_package",
        approval_status="APPROVED",
    )
    identity = {
        "schema_version": "1.0.0",
        "content_project_id": project["content_project_id"],
        "package_id": package["package_id"],
        "package_version": package["package_version"],
        "workflow_version": project["workflow_version"],
        "content_format_version": content_format_version,
        "content_checksum": content_entry["checksum"],
        "publishing_package_checksum": publishing_entry["checksum"],
    }
    atomic_write_json(project_dir / "final_output_identity.json", identity, fsync=True)
    transition_project(project_dir, "READY_FOR_HANDOFF")
    return identity

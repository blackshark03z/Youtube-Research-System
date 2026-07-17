from __future__ import annotations

from pathlib import Path
from typing import Any

from ...shared.storage.atomic import read_json
from ..exporters import write_artifact
from ..projects.manifest import load_manifest


def write_narration(project_dir: Path | str, markdown: str, *, package: dict[str, Any] | None = None) -> dict:
    project = load_manifest(project_dir)
    locked = package or read_json(Path(project_dir) / "workflow" / "locked_package_reference.json")
    if locked["content_project_id"] != project["content_project_id"] or locked["approval_status"] != "APPROVED":
        raise ValueError("narration requires the approved package for this project")
    entry = write_artifact(
        project_dir,
        "workflow/narration_v1.md",
        markdown,
        artifact_id="narration_v1",
        artifact_type="narration",
        approval_status="REVIEW",
    )
    entry["package_id"] = locked["package_id"]
    entry["package_version"] = locked["package_version"]
    return entry

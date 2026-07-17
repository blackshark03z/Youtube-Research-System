from __future__ import annotations

from pathlib import Path

from ..exporters import write_artifact


def write_retention_outline(project_dir: Path | str, markdown: str) -> dict:
    return write_artifact(
        project_dir,
        "workflow/retention_outline.md",
        markdown,
        artifact_id="retention_outline",
        artifact_type="retention_outline",
        approval_status="REVIEW",
    )

from __future__ import annotations

from pathlib import Path
from typing import Any

from ...shared.identity.ids import deterministic_id
from ...shared.schemas.registry import SchemaRegistry
from ...shared.storage.atomic import atomic_write_json
from ...shared.time.utc import UtcClock
from ...shared.validation.policies import validate_instance
from ..exporters import write_artifact
from ..projects.manifest import load_manifest


def write_research_pack(
    project_dir: Path | str,
    markdown: str,
    *,
    source_references: list[str] | None = None,
    research_status: str = "COMPLETE",
    clock: UtcClock | None = None,
    registry: SchemaRegistry | None = None,
) -> dict[str, Any]:
    registry = registry or SchemaRegistry.from_repository()
    project = load_manifest(project_dir)
    artifact = write_artifact(
        project_dir,
        "workflow/research_pack.md",
        markdown,
        artifact_id="research_pack",
        artifact_type="research_pack",
        approval_status="REVIEW",
        clock=clock,
        registry=registry,
    )
    reference = {
        "schema_name": "research_pack_reference",
        "schema_version": "1.0.0",
        "created_at": artifact["created_at"],
        "artifact_id": deterministic_id("research_pack", project["content_project_id"], artifact["checksum"]),
        "content_project_id": project["content_project_id"],
        "storage_location": artifact["storage_location"],
        "domain_profile": project["domain_profile"],
        "checksum": artifact["checksum"],
        "research_status": research_status,
        "source_count": len(source_references or []),
        "source_index_location": "workflow/evidence_ledger.json",
    }
    validate_instance(registry, "research_pack_reference", reference)
    atomic_write_json(Path(project_dir) / "workflow" / "research_pack_reference.json", reference, fsync=True)
    return reference

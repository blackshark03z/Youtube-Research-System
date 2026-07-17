from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Any

from ..shared.schemas.registry import SchemaRegistry
from ..shared.storage.atomic import atomic_write_json, atomic_write_text, read_json, sha256_file
from ..shared.time.utc import UtcClock
from ..shared.validation.policies import validate_instance
from .projects.manifest import load_manifest, write_manifest


ARTIFACT_MANIFEST = "content_artifact_manifest.json"


def _portable_location(project_manifest: dict[str, Any], relative_path: str) -> str:
    pure = PurePosixPath(relative_path)
    if pure.is_absolute() or ".." in pure.parts:
        raise ValueError("artifact path must be portable and project-relative")
    return f"{project_manifest['workspace_location']}/{pure.as_posix()}"


def load_artifact_manifest(project_dir: Path | str) -> dict[str, Any]:
    path = Path(project_dir) / ARTIFACT_MANIFEST
    if path.exists():
        return read_json(path)
    project = load_manifest(project_dir)
    return {
        "schema_name": "content_artifact_manifest",
        "schema_version": "1.0.0",
        "created_at": project["created_at"],
        "content_project_id": project["content_project_id"],
        "workflow_version": project["workflow_version"],
        "artifact_index": [],
    }


def write_artifact(
    project_dir: Path | str,
    relative_path: str,
    content: str,
    *,
    artifact_id: str,
    artifact_type: str,
    approval_status: str = "DRAFT",
    format_version: str = "1.0.0",
    producer: str = "Research System",
    clock: UtcClock | None = None,
    registry: SchemaRegistry | None = None,
) -> dict[str, Any]:
    if not isinstance(content, str) or not content.strip():
        raise ValueError(f"{artifact_id} content must not be empty")
    registry = registry or SchemaRegistry.from_repository()
    project_dir = Path(project_dir)
    project = load_manifest(project_dir)
    target = project_dir / PurePosixPath(relative_path)
    atomic_write_text(target, content, fsync=True)
    created_at = (clock or UtcClock()).now_iso()
    entry = {
        "artifact_id": artifact_id,
        "artifact_type": artifact_type,
        "storage_location": _portable_location(project, relative_path),
        "checksum": sha256_file(target),
        "created_at": created_at,
        "producer": producer,
        "schema_version": "1.0.0",
        "format_version": format_version,
        "content_project_id": project["content_project_id"],
        "approval_status": approval_status,
    }
    artifact_manifest = load_artifact_manifest(project_dir)
    artifact_manifest["updated_at"] = created_at
    artifact_manifest["artifact_index"] = [
        item for item in artifact_manifest["artifact_index"] if item["artifact_id"] != artifact_id
    ] + [entry]
    validate_instance(registry, "content_artifact_manifest", artifact_manifest)
    atomic_write_json(project_dir / ARTIFACT_MANIFEST, artifact_manifest, fsync=True)

    project["artifact_index"] = list(artifact_manifest["artifact_index"])
    write_manifest(project_dir, project, registry)
    return entry

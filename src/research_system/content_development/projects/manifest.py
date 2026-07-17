from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from ...shared.schemas.registry import SchemaRegistry
from ...shared.storage.atomic import atomic_write_json, read_json
from ...shared.validation.policies import validate_instance


MANIFEST_NAME = "content_project_manifest.json"


def load_manifest(project_dir: Path | str) -> dict[str, Any]:
    return read_json(Path(project_dir) / MANIFEST_NAME)


def write_manifest(project_dir: Path | str, manifest: dict[str, Any], registry: SchemaRegistry | None = None) -> None:
    validate_instance(registry or SchemaRegistry.from_repository(), "content_project_manifest", manifest)
    atomic_write_json(Path(project_dir) / MANIFEST_NAME, manifest, fsync=True)


def with_status(manifest: dict[str, Any], status: str, at: str, reason: str | None = None) -> dict[str, Any]:
    updated = deepcopy(manifest)
    updated["project_status"] = status
    updated["updated_at"] = at
    legacy = updated.setdefault("legacy_extra_fields", {})
    history = legacy.setdefault("state_history", [])
    event = {"from": manifest["project_status"], "to": status, "at": at}
    if reason:
        event["reason"] = reason
    history.append(event)
    return updated

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..shared.paths.portable import normalize_relative_path
from ..shared.schemas.registry import SchemaRegistry
from ..shared.validation.policies import validate_instance, validate_production_handoff_files


def validate_handoff(
    handoff: dict[str, Any],
    workspace_root: Path | str,
    registry: SchemaRegistry | None = None,
) -> dict[str, Any]:
    registry = registry or SchemaRegistry.from_repository()
    normalize_relative_path(handoff["content_file"]["storage_location"])
    normalize_relative_path(handoff["publishing_package_file"]["storage_location"])
    validate_instance(registry, "production_handoff", handoff)
    validate_production_handoff_files(registry, handoff, workspace_root)
    return handoff

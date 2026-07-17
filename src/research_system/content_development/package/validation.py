from __future__ import annotations

from typing import Any

from ...shared.schemas.registry import SchemaRegistry
from ...shared.validation.policies import validate_instance


def validate_package(package: dict[str, Any], registry: SchemaRegistry | None = None) -> dict[str, Any]:
    return validate_instance(registry or SchemaRegistry.from_repository(), "locked_package_reference", package)

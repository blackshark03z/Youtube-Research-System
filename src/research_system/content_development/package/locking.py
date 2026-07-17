from __future__ import annotations

from typing import Any

from ...shared.schemas.registry import SchemaRegistry
from ...shared.validation.policies import enforce_approved_package_identity


def enforce_package_lock(existing: dict[str, Any], incoming: dict[str, Any], registry: SchemaRegistry | None = None) -> None:
    enforce_approved_package_identity(registry or SchemaRegistry.from_repository(), existing, incoming)

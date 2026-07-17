from __future__ import annotations

from copy import deepcopy
from typing import Any

from ..identity.ids import validate_stable_id
from ..secrets.safety import validate_no_secret_fields


def artifact_entry(*, artifact_id: str, artifact_type: str, storage_location: str, checksum: str, created_at: str, producer: str, schema_version: str = "1.0.0") -> dict[str, Any]:
    return {
        "artifact_id": validate_stable_id(artifact_id),
        "artifact_type": artifact_type,
        "storage_location": storage_location,
        "checksum": checksum,
        "schema_version": schema_version,
        "created_at": created_at,
        "producer": producer,
    }


def build_research_run_manifest(**values: Any) -> dict[str, Any]:
    manifest = {"schema_name": "research_run_manifest", "schema_version": "1.0.0", **deepcopy(values)}
    validate_no_secret_fields(manifest)
    return manifest


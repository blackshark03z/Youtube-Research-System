from __future__ import annotations

from pathlib import Path
from typing import Any

from ...shared.identity.ids import deterministic_id
from ...shared.schemas.registry import SchemaRegistry
from ...shared.storage.atomic import atomic_write_json, read_json
from ...shared.time.utc import UtcClock
from ..exporters import write_artifact
from ..projects.manifest import load_manifest
from ...production_package.format_contract import require_format_contract
from ...production_package.high_depth import validate_high_depth_project
from .locking import enforce_package_lock
from .validation import validate_package


PACKAGE_JSON = "workflow/locked_package_reference.json"


def _markdown(package: dict[str, Any], thumbnail_concept: str) -> str:
    return (
        "# Locked Creative Package\n\n"
        f"- Package ID: {package['package_id']}\n"
        f"- Package version: {package['package_version']}\n"
        f"- Primary title: {package['primary_title']}\n"
        f"- Thumbnail concept: {thumbnail_concept}\n"
        f"- Package promise: {package['package_promise']}\n"
        f"- First 15 second proof: {package['first_15_second_proof']}\n"
        f"- Demand anchor: {package['demand_anchor']}\n"
        f"- Approval status: {package['approval_status']}\n"
    )


def create_package(
    project_dir: Path | str,
    *,
    package_version: str,
    primary_title: str,
    thumbnail_concept: str,
    package_promise: str,
    first_15_second_proof: str,
    demand_anchor: str,
    approval_status: str = "DRAFT",
    operator_id: str | None = None,
    clock: UtcClock | None = None,
    registry: SchemaRegistry | None = None,
) -> dict[str, Any]:
    registry = registry or SchemaRegistry.from_repository()
    project = load_manifest(project_dir)
    if approval_status == "APPROVED":
        require_format_contract(project_dir)
        high_depth_report = validate_high_depth_project(project_dir, stage="PACKAGE_APPROVAL")
        if high_depth_report["overall_verdict"] == "BLOCKED":
            raise ValueError("package approval blocked by high-depth contract: " + ", ".join(
                item["code"] for item in high_depth_report["blockers"]
            ))
    now = (clock or UtcClock()).now_iso()
    package = {
        "schema_name": "locked_package_reference",
        "schema_version": "1.0.0",
        "created_at": now,
        "package_id": deterministic_id("package", project["content_project_id"], package_version),
        "content_project_id": project["content_project_id"],
        "package_version": package_version,
        "primary_title": primary_title,
        "primary_thumbnail_reference": deterministic_id(
            "thumbnail_concept", project["content_project_id"], package_version
        ),
        "package_promise": package_promise,
        "first_15_second_proof": first_15_second_proof,
        "demand_anchor": demand_anchor,
        "locked_at": now,
        "approval_status": approval_status,
        "extensions": {"thumbnail_concept": thumbnail_concept},
    }
    if approval_status == "APPROVED":
        if not operator_id:
            raise ValueError("APPROVED package requires operator_id")
        package["operator_approval"] = {"operator_id": operator_id, "approved_at": now}
    path = Path(project_dir) / PACKAGE_JSON
    if path.exists():
        enforce_package_lock(read_json(path), package, registry)
    validate_package(package, registry)
    write_artifact(
        project_dir,
        "workflow/locked_creative_package.md",
        _markdown(package, thumbnail_concept),
        artifact_id="locked_creative_package",
        artifact_type="locked_package",
        approval_status=approval_status,
        clock=clock,
        registry=registry,
    )
    atomic_write_json(path, package, fsync=True)
    return package

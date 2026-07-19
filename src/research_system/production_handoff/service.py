from __future__ import annotations

from pathlib import Path
from typing import Any

from ..shared.identity.ids import deterministic_id
from ..shared.paths.portable import normalize_relative_path
from ..shared.schemas.registry import SchemaRegistry
from ..shared.time.utc import UtcClock
from ..shared.validation.policies import validate_instance
from ..production_package.high_depth import validate_high_depth_project
from .exporters import export_three_files
from .integrity import evaluate_integrity
from .validation import validate_handoff


def _next_version(exports_root: Path) -> int:
    versions = [
        int(path.name.removeprefix("v"))
        for path in exports_root.glob("v*")
        if path.is_dir() and path.name.removeprefix("v").isdigit()
    ]
    return max(versions, default=0) + 1


def export_handoff(
    project_dir: Path | str,
    *,
    workspace_root: Path | str,
    portfolio_id: str,
    export_relative_root: str,
    clock: UtcClock | None = None,
    registry: SchemaRegistry | None = None,
) -> dict[str, Any]:
    registry = registry or SchemaRegistry.from_repository()
    project_dir = Path(project_dir).resolve()
    workspace_root = Path(workspace_root).resolve()
    export_relative_root = normalize_relative_path(export_relative_root)
    exports_root = workspace_root / export_relative_root
    version = _next_version(exports_root)
    target = exports_root / f"v{version}"
    portable_target = f"{export_relative_root}/v{version}"
    checks, reasons, context = evaluate_integrity(project_dir)
    validation_report = validate_high_depth_project(project_dir)
    if validation_report["overall_verdict"] == "BLOCKED":
        reasons = [*reasons, *[item["code"] for item in validation_report["blockers"]]]
    project = context["project"]
    package = context["package"]
    now = (clock or UtcClock()).now_iso()
    handoff = {
        "schema_name": "production_handoff",
        "schema_version": "1.0.0",
        "created_at": now,
        "production_handoff_id": deterministic_id(
            "handoff",
            project["content_project_id"],
            package["package_id"],
            version,
            context["content_checksum"],
            context["publishing_checksum"],
        ),
        "portfolio_id": portfolio_id,
        "channel_id": project["channel_id"],
        "content_project_id": project["content_project_id"],
        "topic_candidate_id": project["topic_candidate_id"],
        "domain_profile": project["domain_profile"],
        "workflow_version": project["workflow_version"],
        "package_id": package["package_id"],
        "content_file": {
            "storage_location": f"{portable_target}/content.md",
            "checksum": context["content_checksum"] or "0" * 64,
            "format_version": context["identity"].get("content_format_version", "1.0.0"),
            "content_project_id": project["content_project_id"],
        },
        "publishing_package_file": {
            "storage_location": f"{portable_target}/publishing_package.md",
            "checksum": context["publishing_checksum"] or "0" * 64,
            "format_version": "1.0.0",
            "content_project_id": project["content_project_id"],
            "package_id": package["package_id"],
        },
        "handoff_status": "EXPORTED" if not reasons else "BLOCKED",
        "integrity_checks": checks,
        "legacy_extra_fields": {
            "handoff_version": version,
            "package_version": package["package_version"],
            "blocked_reasons": reasons,
        },
        "downstream_compatibility": ["file_handoff_v1"],
    }
    validate_instance(registry, "production_handoff", handoff)
    if reasons:
        return handoff
    export_three_files(project_dir, target, handoff)
    validate_handoff(handoff, workspace_root, registry)
    return handoff

from __future__ import annotations

from pathlib import Path
from typing import Any

from ...shared.schemas.registry import SchemaRegistry
from ...shared.storage.atomic import atomic_write_json
from ...shared.time.utc import UtcClock
from ...shared.validation.policies import validate_instance
from ..exporters import write_artifact
from ..projects.manifest import load_manifest


def _markdown(entries: list[dict[str, Any]]) -> str:
    lines = ["# Evidence Ledger", ""]
    for entry in entries:
        lines.extend([
            f"## {entry['evidence_entry_id']}",
            f"- Claim: {entry['claim_text']}",
            f"- Status: {entry['claim_status']}",
            f"- Allowed wording: {entry['allowed_wording']}",
            f"- Sources: {', '.join(ref['reference_id'] for ref in entry['source_references']) or 'MISSING'}",
            "",
        ])
    return "\n".join(lines)


def write_evidence_ledger(
    project_dir: Path | str,
    entries: list[dict[str, Any]],
    *,
    clock: UtcClock | None = None,
    registry: SchemaRegistry | None = None,
) -> list[dict[str, Any]]:
    registry = registry or SchemaRegistry.from_repository()
    project = load_manifest(project_dir)
    validated: list[dict[str, Any]] = []
    for entry in entries:
        item = dict(entry)
        item.setdefault("schema_name", "evidence_ledger_entry")
        item.setdefault("schema_version", "1.0.0")
        item.setdefault("created_at", (clock or UtcClock()).now_iso())
        item.setdefault("content_project_id", project["content_project_id"])
        item.setdefault("domain_profile", project["domain_profile"])
        if item["content_project_id"] != project["content_project_id"]:
            raise ValueError("evidence entry belongs to a different project")
        validate_instance(registry, "evidence_ledger_entry", item)
        validated.append(item)
    write_artifact(
        project_dir,
        "workflow/evidence_ledger.md",
        _markdown(validated),
        artifact_id="evidence_ledger",
        artifact_type="evidence_ledger",
        approval_status="REVIEW",
        clock=clock,
        registry=registry,
    )
    atomic_write_json(Path(project_dir) / "workflow" / "evidence_ledger.json", validated, fsync=True)
    return validated

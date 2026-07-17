from __future__ import annotations

from pathlib import Path
from typing import Any

from ...shared.storage.atomic import read_json
from ..exporters import write_artifact
from ..projects.manifest import load_manifest
from ..projects.service import transition_project


PLACEHOLDERS = ("TODO", "TBD", "[PLACEHOLDER]", "Paste the manually collected transcript below.")


def run_red_team(
    project_dir: Path | str,
    *,
    forbidden_claim_statuses: set[str] | None = None,
    operator_warning_override: bool = False,
) -> dict[str, Any]:
    project_dir = Path(project_dir)
    project = load_manifest(project_dir)
    if project["project_status"] == "WRITING":
        project = transition_project(project_dir, "RED_TEAM")
    if project["project_status"] != "RED_TEAM":
        raise ValueError("red-team requires project state RED_TEAM")

    package = read_json(project_dir / "workflow" / "locked_package_reference.json")
    ledger = read_json(project_dir / "workflow" / "evidence_ledger.json")
    narration_path = project_dir / "workflow" / "narration_v1.md"
    narration = narration_path.read_text(encoding="utf-8") if narration_path.exists() else ""
    blocking: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    if package["content_project_id"] != project["content_project_id"]:
        blocking.append({"code": "PACKAGE_PROJECT_MISMATCH", "message": "Package belongs to another project."})
    if package["approval_status"] != "APPROVED":
        blocking.append({"code": "PACKAGE_NOT_APPROVED", "message": "Package is not approved."})
    if not narration.strip():
        blocking.append({"code": "EMPTY_CONTENT", "message": "Narration is empty."})
    if any(marker.casefold() in narration.casefold() for marker in PLACEHOLDERS):
        blocking.append({"code": "PLACEHOLDER_TEXT", "message": "Narration contains placeholder text."})
    forbidden = forbidden_claim_statuses or set()
    for entry in ledger:
        if entry["content_project_id"] != project["content_project_id"]:
            blocking.append({"code": "EVIDENCE_PROJECT_MISMATCH", "message": entry["evidence_entry_id"]})
        if entry["claim_status"] in forbidden:
            blocking.append({"code": "FORBIDDEN_CLAIM", "message": entry["evidence_entry_id"]})
        if not entry["source_references"]:
            warnings.append({"code": "MISSING_SOURCE_REFERENCE", "message": entry["evidence_entry_id"]})
        prohibited = entry.get("prohibited_wording") or []
        if any(word.casefold() in narration.casefold() for word in prohibited):
            blocking.append({"code": "PROHIBITED_WORDING", "message": entry["evidence_entry_id"]})
    if package["demand_anchor"].casefold() not in narration.casefold():
        warnings.append({"code": "DEMAND_ANCHOR_NOT_LITERAL", "message": "Demand anchor is not literal in narration."})
    warning_blocked = bool(warnings and not operator_warning_override)
    if warning_blocked:
        blocking.append({"code": "WARNING_OVERRIDE_REQUIRED", "message": "Warnings require explicit operator override."})

    lines = ["# Red-Team Report", "", f"- Project ID: {project['content_project_id']}", f"- Package ID: {package['package_id']}", ""]
    for heading, findings in (("Blocking Findings", blocking), ("Warnings", warnings)):
        lines.append(f"## {heading}")
        lines.extend([f"- {item['code']}: {item['message']}" for item in findings] or ["- None"])
        lines.append("")
    write_artifact(
        project_dir,
        "workflow/red_team_report.md",
        "\n".join(lines),
        artifact_id="red_team_report",
        artifact_type="red_team_report",
        approval_status="APPROVED" if not blocking else "REJECTED",
    )
    result = {"status": "BLOCKED" if blocking else "PASS", "blocking_findings": blocking, "warnings": warnings}
    from ...shared.storage.atomic import atomic_write_json
    atomic_write_json(project_dir / "workflow" / "red_team_report.json", result, fsync=True)
    if blocking:
        transition_project(project_dir, "BLOCKED", reason="; ".join(item["code"] for item in blocking))
    return result

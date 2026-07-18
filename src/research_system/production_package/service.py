from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from ..production_handoff.integrity import evaluate_integrity
from ..shared.storage.atomic import atomic_write_json, atomic_write_text, read_json, sha256_file
from ..shared.time.utc import UtcClock
from .format_contract import evaluate_format_duration


CANONICAL_FILES = ("content.md", "publishing_package.md", "production_handoff.json")


class PackageValidationError(ValueError):
    pass


def _verify_handoff_files(handoff_dir: Path) -> tuple[dict[str, Any] | None, list[dict[str, str]]]:
    failures: list[dict[str, str]] = []
    missing = [name for name in CANONICAL_FILES if not (handoff_dir / name).is_file()]
    for name in missing:
        failures.append({"code": "REQUIRED_CANONICAL_FILE_MISSING", "message": name})
    if missing:
        return None, failures
    handoff = read_json(handoff_dir / "production_handoff.json")
    if handoff.get("handoff_status") != "EXPORTED":
        failures.append({"code": "HANDOFF_NOT_EXPORTED", "message": "production_handoff.json is not EXPORTED"})
    for key, filename in (("content_file", "content.md"), ("publishing_package_file", "publishing_package.md")):
        expected = str(handoff.get(key, {}).get("checksum", "")).lower()
        actual = sha256_file(handoff_dir / filename).lower()
        if expected != actual:
            failures.append({"code": "CANONICAL_CHECKSUM_MISMATCH", "message": filename})
    return handoff, failures


def validate_operator_package(
    project_dir: Path | str,
    handoff_dir: Path | str,
    *,
    contract_override: dict[str, Any] | None = None,
    historical_not_for_publication: bool = False,
) -> dict[str, Any]:
    project_dir = Path(project_dir)
    handoff_dir = Path(handoff_dir)
    format_report = evaluate_format_duration(project_dir, contract_override=contract_override)
    checks, integrity_reasons, context = evaluate_integrity(project_dir)
    handoff, handoff_failures = _verify_handoff_files(handoff_dir)
    failures = list(format_report["validation_failures"])
    failures.extend({"code": "RESEARCH_INTEGRITY_FAILURE", "message": reason} for reason in integrity_reasons)
    failures.extend(handoff_failures)
    if handoff:
        if handoff.get("package_id") != context["package"].get("package_id"):
            failures.append({"code": "PACKAGE_IDENTITY_MISMATCH", "message": "package_id"})
        package_version = str(handoff.get("legacy_extra_fields", {}).get("package_version", ""))
        if package_version != str(context["package"].get("package_version", "")):
            failures.append({"code": "PACKAGE_IDENTITY_MISMATCH", "message": "package_version"})
    historical_duration_failures = {
        "NARRATION_WORD_COUNT_BELOW_MINIMUM",
        "ESTIMATED_DURATION_BELOW_MINIMUM",
        "CHAPTER_COUNT_BELOW_MINIMUM",
    }
    failure_codes = {item["code"] for item in failures}
    archival_allowed = historical_not_for_publication and bool(failure_codes) and failure_codes <= historical_duration_failures
    return {
        "schema": "operator-production-package-validation/v1",
        "validation_verdict": "PASS" if not failures else "BLOCKED",
        "export_allowed": not failures,
        "historical_archive_allowed": archival_allowed,
        "publication_status": "NOT_FOR_PUBLICATION" if historical_not_for_publication else "ELIGIBLE_AFTER_VALIDATION",
        "package_id": context["package"].get("package_id"),
        "package_version": context["package"].get("package_version"),
        "content_project_id": context["project"].get("content_project_id"),
        "format_validation": format_report,
        "research_integrity_checks": checks,
        "validation_failures": failures,
        "validation_warnings": format_report["validation_warnings"],
        "remediation": [item["message"] for item in failures],
    }


def _review_markdown(report: dict[str, Any]) -> str:
    format_report = report["format_validation"]
    failure_lines = "\n".join(
        f"- `{item['code']}`: {item['message']}" for item in report["validation_failures"]
    ) or "- None"
    warning_lines = "\n".join(
        f"- `{item['code']}`: {item['message']}" for item in report["validation_warnings"]
    ) or "- None"
    return (
        "# Production Package Review\n\n"
        f"- Package ID: `{report['package_id']}`\n"
        f"- Package version: `{report['package_version']}`\n"
        f"- Project: `{report['content_project_id']}`\n"
        f"- Format: `{format_report['selected_format_profile']}`\n"
        f"- Narration words: `{format_report['narration_word_count']}`\n"
        f"- Estimated duration: `{format_report['estimated_duration_seconds']}` seconds\n"
        f"- Chapters: `{format_report['chapter_count']}`\n"
        f"- Speaking rate: `{format_report['selected_speaking_rate_wpm']}` WPM\n"
        f"- Validation verdict: `{report['validation_verdict']}`\n"
        f"- Publication status: `{report['publication_status']}`\n\n"
        "## Blocking Failures\n\n"
        f"{failure_lines}\n\n"
        "## Warnings\n\n"
        f"{warning_lines}\n"
    )


def _status_markdown(report: dict[str, Any], historical: bool) -> str:
    if historical:
        return (
            "# Package Status\n\n"
            "TECHNICAL_INTEGRATION_PACKAGE\n\n"
            "NOT_FOR_PUBLICATION\n\n"
            "HISTORICAL_DURATION_GATE_FAIL\n\n"
            "This export preserves the accepted integration package. It is not a valid LONG_FORM publication package.\n"
        )
    return (
        "# Package Status\n\n"
        "PRODUCTION_PACKAGE_EXPORT_READY\n\n"
        f"Package `{report['package_id']}` version `{report['package_version']}` passed deterministic validation.\n"
    )


def export_operator_package(
    project_dir: Path | str,
    handoff_dir: Path | str,
    output_dir: Path | str,
    *,
    contract_override: dict[str, Any] | None = None,
    historical_not_for_publication: bool = False,
    clock: UtcClock | None = None,
) -> dict[str, Any]:
    project_dir = Path(project_dir)
    handoff_dir = Path(handoff_dir)
    output_dir = Path(output_dir)
    report = validate_operator_package(
        project_dir,
        handoff_dir,
        contract_override=contract_override,
        historical_not_for_publication=historical_not_for_publication,
    )
    if not report["export_allowed"] and not report["historical_archive_allowed"]:
        raise PackageValidationError("production package export blocked: " + ", ".join(
            item["code"] for item in report["validation_failures"]
        ))
    if output_dir.exists():
        raise FileExistsError(f"operator output already exists: {output_dir}")
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output_dir.name}.", dir=output_dir.parent))
    try:
        for filename in CANONICAL_FILES:
            shutil.copyfile(handoff_dir / filename, staging / filename)
        atomic_write_text(staging / "00_STATUS.md", _status_markdown(report, historical_not_for_publication))
        atomic_write_text(staging / "package_review.md", _review_markdown(report))
        atomic_write_json(staging / "package_validation_report.json", report, fsync=True)
        provenance = {
            "schema": "operator-package-provenance/v1",
            "created_at": (clock or UtcClock()).now_iso(),
            "source_role": "CANONICAL_RESEARCH_PROJECT",
            "source_files": [
                {"file": filename, "sha256": sha256_file(handoff_dir / filename).lower()}
                for filename in CANONICAL_FILES
            ],
            "package_id": report["package_id"],
            "package_version": report["package_version"],
            "content_project_id": report["content_project_id"],
            "operator_output_is_source_of_truth": False,
            "historical_not_for_publication": historical_not_for_publication,
        }
        atomic_write_json(staging / "ARTIFACT_PROVENANCE.json", provenance, fsync=True)
        checksum_names = sorted(path.name for path in staging.iterdir() if path.is_file())
        sums = "".join(f"{sha256_file(staging / name).lower()}  {name}\n" for name in checksum_names)
        atomic_write_text(staging / "SHA256SUMS.txt", sums, fsync=True)
        os.replace(staging, output_dir)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return {
        "status": "TECHNICAL_INTEGRATION_PACKAGE" if historical_not_for_publication else "PRODUCTION_PACKAGE_EXPORT_READY",
        "output": str(output_dir),
        "package_id": report["package_id"],
        "package_version": report["package_version"],
        "validation_verdict": report["validation_verdict"],
        "publication_status": report["publication_status"],
    }

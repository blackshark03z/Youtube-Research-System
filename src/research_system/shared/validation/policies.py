from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from ..paths.portable import resolve_within
from ..schemas.registry import SchemaRegistry
from ..secrets.safety import validate_no_secret_fields
from ..storage.atomic import sha256_file


class PolicyValidationError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _policy_errors(schema_name: str, instance: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    try:
        validate_no_secret_fields(instance)
    except ValueError as exc:
        errors.append(str(exc))
    if schema_name == "channel_baseline":
        ids = instance.get("baseline_video_ids", [])
        if not ids or instance.get("baseline_video_count", 0) < 1:
            errors.append("baseline must contain at least one video")
        if instance.get("baseline_video_count") != len(ids):
            errors.append("baseline_video_count must equal baseline_video_ids length")
    elif schema_name == "video_candidate":
        derived = instance.get("derived_metrics", {})
        if derived.get("outlier_score") is not None and (not derived.get("baseline_reference") or instance.get("baseline_confidence") == "NONE"):
            errors.append("outlier_score requires a valid baseline reference and confidence")
    elif schema_name == "video_probe":
        if instance.get("outlier_score") is not None and (not instance.get("baseline_reference") or instance.get("confidence") == "NONE"):
            errors.append("outlier_score requires a valid baseline reference and confidence")
        if instance.get("probe_status") == "INSUFFICIENT_BASELINE" and instance.get("outlier_score") is not None:
            errors.append("INSUFFICIENT_BASELINE cannot carry an outlier_score")
    elif schema_name == "production_handoff":
        project_ids = {instance.get("content_project_id"), instance.get("content_file", {}).get("content_project_id"), instance.get("publishing_package_file", {}).get("content_project_id")}
        if len(project_ids) != 1:
            errors.append("handoff artifacts must share content_project_id")
        if instance.get("package_id") != instance.get("publishing_package_file", {}).get("package_id"):
            errors.append("publishing package identity does not match handoff")
        if instance.get("handoff_status") in {"READY", "EXPORTED"}:
            failed = [name for name, passed in instance.get("integrity_checks", {}).items() if passed is not True]
            if failed:
                errors.append("READY/EXPORTED handoff has failed integrity checks: " + ", ".join(sorted(failed)))
    return errors


def validate_instance(registry: SchemaRegistry, schema_name: str, instance: dict[str, Any], schema_version: str = "1.0.0") -> dict[str, Any]:
    errors = registry.validate(schema_name, instance, schema_version)
    errors.extend(_policy_errors(schema_name, instance))
    if errors:
        raise PolicyValidationError(errors)
    return instance


def preserve_operator_verdict(registry: SchemaRegistry, existing: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    validate_instance(registry, "topic_decision_record", existing)
    validate_instance(registry, "topic_decision_record", incoming)
    if existing["decision_record_id"] == incoming["decision_record_id"] and existing["operator_verdict"] != incoming["operator_verdict"]:
        raise PolicyValidationError(["operator_verdict is immutable; create a new decision_record_id"])
    return deepcopy(incoming)


def enforce_approved_package_identity(registry: SchemaRegistry, existing: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    validate_instance(registry, "locked_package_reference", existing)
    validate_instance(registry, "locked_package_reference", incoming)
    identity_fields = ("package_id", "content_project_id", "package_version", "primary_title", "primary_thumbnail_reference", "package_promise", "first_15_second_proof", "demand_anchor")
    if existing["approval_status"] == "APPROVED" and existing["package_version"] == incoming["package_version"]:
        changed = [name for name in identity_fields if existing.get(name) != incoming.get(name)]
        if changed:
            raise PolicyValidationError(["approved package identity changed without a new version: " + ", ".join(changed)])
    return deepcopy(incoming)


def validate_production_handoff_files(registry: SchemaRegistry, instance: dict[str, Any], workspace_root: Path | str) -> None:
    validate_instance(registry, "production_handoff", instance)
    errors: list[str] = []
    for field_name in ("content_file", "publishing_package_file"):
        entry = instance[field_name]
        path = resolve_within(workspace_root, entry["storage_location"])
        if not path.exists() or not path.is_file():
            errors.append(f"{field_name}: required file is missing")
        elif sha256_file(path) != entry["checksum"].upper():
            errors.append(f"{field_name}: checksum mismatch")
    if errors:
        raise PolicyValidationError(errors)


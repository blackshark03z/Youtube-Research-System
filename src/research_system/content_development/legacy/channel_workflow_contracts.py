from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from . import channel_workflow


PREMISE_GATE_CONTRACT_ID = "premise_gate_contract"
PREMISE_GATE_RUNTIME_PARSER_ID = "premise_gate_v1"
CREATIVE_PACKAGE_GATE_CONTRACT_ID = "creative_package_gate_contract"
CREATIVE_PACKAGE_GATE_RUNTIME_PARSER_ID = "creative_package_gate_v1"
PACKAGE_APPEAL_CONTRACT_ID = "package_appeal_contract"
PACKAGE_APPEAL_RUNTIME_PARSER_ID = "package_appeal_v1"
FINAL_PACKAGE_AUTHORITY_CONTRACT_ID = "package_authority_contract"
FINAL_PACKAGE_AUTHORITY_RUNTIME_PARSER_ID = "final_package_authority_v1"
STRICT_JSON_MACHINE_BLOCK_PARSERS = {
    PREMISE_GATE_RUNTIME_PARSER_ID,
    CREATIVE_PACKAGE_GATE_RUNTIME_PARSER_ID,
    PACKAGE_APPEAL_RUNTIME_PARSER_ID,
}
RUNTIME_CONTRACT_DEFAULTS = {
    PREMISE_GATE_CONTRACT_ID: PREMISE_GATE_RUNTIME_PARSER_ID,
    CREATIVE_PACKAGE_GATE_CONTRACT_ID: CREATIVE_PACKAGE_GATE_RUNTIME_PARSER_ID,
    PACKAGE_APPEAL_CONTRACT_ID: PACKAGE_APPEAL_RUNTIME_PARSER_ID,
    FINAL_PACKAGE_AUTHORITY_CONTRACT_ID: FINAL_PACKAGE_AUTHORITY_RUNTIME_PARSER_ID,
}
PREMISE_GATE_BLOCKER_ORDER = [
    "PREMISE_MISSING",
    "PREMISE_TOO_LONG",
    "HUMAN_CONSEQUENCE_MISSING",
    "DEMAND_ANCHOR_MISSING",
    "DEMAND_ANCHOR_NOT_RETAINED",
    "REPLACEMENT_ANCHOR_JUSTIFICATION_MISSING",
    "NICHE_PROPER_NOUN_GATEWAY",
    "ONE_IMAGE_CONFLICT_MISSING",
    "VISUAL_ELEMENT_MISSING",
    "TOO_MANY_PRIMARY_VISUAL_ELEMENTS",
    "MOBILE_COMPREHENSION_FAILED",
    "INFORMATION_GAP_MISSING",
    "FIRST_15_SECOND_DELIVERY_FAILED",
    "OPENING_KEYFRAME_COUNT_INVALID",
    "HOOK_EVIDENCE_UNVERIFIED",
]
PREMISE_GATE_REQUIRED_FIELDS = {
    "candidate_id",
    "premise",
    "premise_word_count",
    "human_consequence",
    "demand_anchor",
    "title_keeps_anchor",
    "thumbnail_keeps_anchor",
    "replacement_anchor",
    "why_replacement_anchor_is_stronger",
    "gateway_requires_niche_proper_noun",
    "one_image_conflict",
    "primary_visual_element",
    "opposing_visual_element",
    "mobile_160px_comprehensible",
    "specific_information_gap",
    "first_15_second_deliverable",
    "opening_keyframe_count",
    "hook_evidence_status",
    "decision",
    "blocker_codes",
    "notes",
}
PREMISE_GATE_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['\u2019-][A-Za-z0-9]+)*")
JSON_FENCE_RE = re.compile(r"(?ms)^```json\s*\n(?P<body>.*?)\n```\s*$")

CREATIVE_PACKAGE_GATE_BLOCKER_ORDER = [
    "PACKAGE_PREMISE_MISSING",
    "PACKAGE_HUMAN_CONSEQUENCE_MISSING",
    "PACKAGE_DEMAND_ANCHOR_MISSING",
    "PACKAGE_DEMAND_ANCHOR_NOT_RETAINED",
    "PACKAGE_REPLACEMENT_ANCHOR_JUSTIFICATION_MISSING",
    "PACKAGE_NICHE_PROPER_NOUN_GATEWAY",
    "PACKAGE_ONE_IMAGE_CONFLICT_MISSING",
    "PACKAGE_VISUAL_ELEMENT_MISSING",
    "PACKAGE_TOO_MANY_VISUAL_ELEMENTS",
    "PACKAGE_INFORMATION_GAP_MISSING",
    "PACKAGE_MOBILE_READABILITY_FAILED",
    "PACKAGE_FIRST_15_SECOND_DELIVERY_FAILED",
    "PRIMARY_TITLE_MISSING",
    "PRIMARY_THUMBNAIL_CONCEPT_MISSING",
    "PACKAGE_VERSION_MISSING",
]
PACKAGE_APPEAL_BLOCKER_ORDER = [
    "PACKAGE_INTEGRITY_FAILED",
    "PACKAGE_AUTHORITY_HASH_MISMATCH",
    "PACKAGE_VERSION_MISMATCH",
    "APPEAL_CONCRETE_PREMISE_FAILED",
    "APPEAL_DEMAND_ANCHOR_FAILED",
    "APPEAL_ONE_IMAGE_CONFLICT_FAILED",
    "APPEAL_INFORMATION_GAP_FAILED",
    "APPEAL_MOBILE_READABILITY_FAILED",
    "APPEAL_FIRST_15_SECOND_DELIVERY_FAILED",
    "APPEAL_COMMON_SENSE_TEST_FAILED",
    "APPEAL_STRONGEST_ASSET_REMOVAL_TEST_FAILED",
]


class ChannelWorkflowContractError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class _PremiseGateJsonDecodeGuardError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class _RuntimeJsonDecodeGuardError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _error(code: str, message: str, status: int = 400) -> ChannelWorkflowContractError:
    return ChannelWorkflowContractError(code, message, status)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _canonical_json_bytes(payload: Any) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _load_runtime_contract_payload(contract_path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(contract_path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise _error("OUTPUT_CONTRACT_INVALID", "Workflow runtime contract metadata is malformed.", 409) from exc
    if not isinstance(payload, dict):
        raise _error("OUTPUT_CONTRACT_INVALID", "Workflow runtime contract metadata must be a JSON object.", 409)
    payload["contract_sha256"] = _sha256_bytes(contract_path.read_bytes())
    payload["contract_path"] = str(contract_path)
    payload.setdefault("runtime_parser_id", RUNTIME_CONTRACT_DEFAULTS.get(payload.get("contract_id")))
    return payload


def load_runtime_contract(
    root: Path | str,
    *,
    binding: dict[str, Any],
    definition: dict[str, Any],
    step_id: str,
) -> dict[str, Any] | None:
    from . import channel_prompt_bundle

    step = next((item for item in definition["steps"] if item["step_id"] == step_id), None)
    if step is None:
        return None
    version_dir = channel_workflow.resolve_workflow_definition_path(root, binding["workflow_id"], binding["workflow_version"]).parent
    if len(step["output_artifact_ids"]) == 1:
        artifact_id = step["output_artifact_ids"][0]
        direct_contract_path = version_dir / "contracts" / f"{artifact_id}.json"
        if direct_contract_path.exists():
            return _load_runtime_contract_payload(direct_contract_path)

    manifest = channel_prompt_bundle.load_prompt_manifest(root, binding["workflow_id"], binding["workflow_version"], definition)
    prompt_entry = manifest["prompts"].get(step["prompt_source_ref"])
    if not isinstance(prompt_entry, dict):
        return None
    contract_reference = prompt_entry.get("runtime_contract_reference") or prompt_entry.get("adapter_contract_reference")
    if not isinstance(contract_reference, str) or not contract_reference:
        return None
    contract_path = version_dir / contract_reference
    if not contract_path.exists():
        raise _error("OUTPUT_CONTRACT_INVALID", "Workflow runtime contract reference does not exist.", 409)
    return _load_runtime_contract_payload(contract_path)


def premise_word_count(text: str) -> int:
    if not text:
        return 0
    return len(PREMISE_GATE_WORD_RE.findall(text))


def _strict_json_loads(
    output_text: str,
    *,
    duplicate_code: str,
    duplicate_prefix: str,
    constant_code: str,
    constant_prefix: str,
    malformed_code: str,
    malformed_message: str,
) -> dict[str, Any]:
    try:
        payload = json.loads(
            output_text,
            object_pairs_hook=lambda pairs: _reject_duplicate_json_keys_generic(pairs, code=duplicate_code, prefix=duplicate_prefix),
            parse_constant=lambda value: _reject_nonstandard_json_constant_generic(value, code=constant_code, prefix=constant_prefix),
        )
    except _RuntimeJsonDecodeGuardError as exc:
        raise _error(exc.code, exc.message, 409) from exc
    except json.JSONDecodeError as exc:
        raise _error(malformed_code, malformed_message, 409) from exc
    if not isinstance(payload, dict):
        raise _error(malformed_code, malformed_message, 409)
    return payload


def _extract_markdown_json_block(
    markdown_text: str,
    *,
    heading: str,
    missing_code: str,
    missing_message: str,
) -> str:
    marker = f"{heading}\n```json\n"
    start = markdown_text.find(marker)
    if start == -1:
        raise _error(missing_code, missing_message, 409)
    block_start = start + len(heading) + 1
    block_text = markdown_text[block_start:].lstrip("\r\n")
    match = JSON_FENCE_RE.match(block_text)
    if match is None:
        raise _error(missing_code, missing_message, 409)
    return match.group("body")


def parse_premise_gate_output(output_text: str, runtime_contract: dict[str, Any]) -> dict[str, Any]:
    try:
        payload = json.loads(
            output_text,
            object_pairs_hook=_reject_duplicate_json_keys,
            parse_constant=_reject_nonstandard_json_constant,
        )
    except _PremiseGateJsonDecodeGuardError as exc:
        raise _error(exc.code, exc.message, 409) from exc
    except json.JSONDecodeError as exc:
        raise _error("PREMISE_GATE_MACHINE_BLOCK_INVALID", "Stage 0 output must be a single JSON object with no surrounding prose.", 409) from exc
    if not isinstance(payload, dict):
        raise _error("PREMISE_GATE_MACHINE_BLOCK_INVALID", "Stage 0 output must be a single JSON object with no surrounding prose.", 409)

    unknown = sorted(set(payload) - PREMISE_GATE_REQUIRED_FIELDS)
    missing = sorted(PREMISE_GATE_REQUIRED_FIELDS - set(payload))
    if missing:
        raise _error("PREMISE_GATE_REQUIRED_FIELD_MISSING", f"Stage 0 output is missing required fields: {', '.join(missing)}", 409)
    if unknown:
        raise _error("PREMISE_GATE_UNKNOWN_FIELD", f"Stage 0 output contains unknown fields: {', '.join(unknown)}", 409)

    _require_type(payload["candidate_id"], "candidate_id", str)
    _require_type(payload["premise"], "premise", str)
    _require_type(payload["premise_word_count"], "premise_word_count", int)
    _require_type(payload["human_consequence"], "human_consequence", str)
    _require_type(payload["demand_anchor"], "demand_anchor", str)
    _require_type(payload["title_keeps_anchor"], "title_keeps_anchor", bool)
    _require_type(payload["thumbnail_keeps_anchor"], "thumbnail_keeps_anchor", bool)
    _require_type(payload["replacement_anchor"], "replacement_anchor", str)
    _require_type(payload["why_replacement_anchor_is_stronger"], "why_replacement_anchor_is_stronger", str)
    _require_type(payload["gateway_requires_niche_proper_noun"], "gateway_requires_niche_proper_noun", bool)
    _require_type(payload["one_image_conflict"], "one_image_conflict", bool)
    primary_visual_element = _require_string_list(payload["primary_visual_element"], "primary_visual_element")
    opposing_visual_element = _require_string_list(payload["opposing_visual_element"], "opposing_visual_element")
    _require_type(payload["mobile_160px_comprehensible"], "mobile_160px_comprehensible", bool)
    _require_type(payload["specific_information_gap"], "specific_information_gap", str)
    _require_type(payload["first_15_second_deliverable"], "first_15_second_deliverable", bool)
    _require_type(payload["opening_keyframe_count"], "opening_keyframe_count", int)
    _require_type(payload["hook_evidence_status"], "hook_evidence_status", str)
    _require_type(payload["decision"], "decision", str)
    declared_blocker_codes = _require_string_list(payload["blocker_codes"], "blocker_codes")
    _require_type(payload["notes"], "notes", str)

    allowed_decisions = runtime_contract.get("allowed_enums", {}).get("decision", ["PASS", "HOLD", "REJECT"])
    allowed_hook_status = runtime_contract.get("allowed_enums", {}).get("hook_evidence_status", ["VERIFIED", "ATTRIBUTED", "UNVERIFIED"])
    if payload["decision"] not in allowed_decisions:
        raise _error("PREMISE_GATE_ENUM_INVALID", "Stage 0 decision uses an unsupported enum value.", 409)
    if payload["hook_evidence_status"] not in allowed_hook_status:
        raise _error("PREMISE_GATE_ENUM_INVALID", "Stage 0 hook_evidence_status uses an unsupported enum value.", 409)

    computed_premise_word_count = premise_word_count(payload["premise"])
    if payload["premise_word_count"] != computed_premise_word_count:
        raise _error("PREMISE_WORD_COUNT_MISMATCH", "Stage 0 premise_word_count does not match the deterministic backend count.", 409)

    computed_blocker_codes = _compute_premise_gate_blockers(
        payload,
        primary_visual_element=primary_visual_element,
        opposing_visual_element=opposing_visual_element,
    )

    status = "VALID"
    validation_code = None
    validation_errors: list[str] = []
    if payload["decision"] == "PASS" and declared_blocker_codes:
        status = "INVALID"
        validation_code = "DECLARED_PASS_WITH_BLOCKERS"
        validation_errors.append("Stage 0 declared PASS but also declared blocker_codes.")
    elif payload["decision"] == "PASS" and computed_blocker_codes:
        status = "INVALID"
        validation_code = "DECLARED_PASS_WITH_BLOCKERS"
        validation_errors.append("Stage 0 declared PASS but backend-computed blockers remain.")
    gate_passed = payload["decision"] == "PASS" and not declared_blocker_codes and not computed_blocker_codes

    return {
        "status": status,
        "validation_code": validation_code,
        "validation_errors": validation_errors,
        "runtime_validation": {
            "runtime_parser_id": runtime_contract.get("runtime_parser_id") or PREMISE_GATE_RUNTIME_PARSER_ID,
            "contract_id": runtime_contract.get("contract_id") or PREMISE_GATE_CONTRACT_ID,
            "contract_sha256": runtime_contract["contract_sha256"],
            "schema_valid": True,
            "validation_status": status,
            "decision": payload["decision"],
            "upstream_candidate_id": payload["candidate_id"],
            "declared_blocker_codes": declared_blocker_codes,
            "computed_blocker_codes": computed_blocker_codes,
            "declared_premise_word_count": payload["premise_word_count"],
            "computed_premise_word_count": computed_premise_word_count,
            "gate_passed": gate_passed,
            "parsed_fields": {
                "candidate_id": payload["candidate_id"],
                "premise": payload["premise"],
                "premise_word_count": payload["premise_word_count"],
                "human_consequence": payload["human_consequence"],
                "demand_anchor": payload["demand_anchor"],
                "title_keeps_anchor": payload["title_keeps_anchor"],
                "thumbnail_keeps_anchor": payload["thumbnail_keeps_anchor"],
                "replacement_anchor": payload["replacement_anchor"],
                "why_replacement_anchor_is_stronger": payload["why_replacement_anchor_is_stronger"],
                "gateway_requires_niche_proper_noun": payload["gateway_requires_niche_proper_noun"],
                "one_image_conflict": payload["one_image_conflict"],
                "primary_visual_element": primary_visual_element,
                "opposing_visual_element": opposing_visual_element,
                "mobile_160px_comprehensible": payload["mobile_160px_comprehensible"],
                "specific_information_gap": payload["specific_information_gap"],
                "first_15_second_deliverable": payload["first_15_second_deliverable"],
                "opening_keyframe_count": payload["opening_keyframe_count"],
                "hook_evidence_status": payload["hook_evidence_status"],
                "decision": payload["decision"],
                "blocker_codes": declared_blocker_codes,
                "notes": payload["notes"],
            },
        },
    }


def premise_gate_candidate_is_approvable(runtime_validation: dict[str, Any]) -> tuple[bool, str | None]:
    if runtime_validation.get("runtime_parser_id") != PREMISE_GATE_RUNTIME_PARSER_ID:
        return True, None
    if not runtime_validation.get("schema_valid"):
        return False, "PREMISE_GATE_NOT_PASSED"
    computed = runtime_validation.get("computed_blocker_codes") or []
    declared = runtime_validation.get("declared_blocker_codes") or []
    if runtime_validation.get("decision") != "PASS":
        return False, "PREMISE_GATE_NOT_PASSED"
    if declared:
        return False, "PREMISE_GATE_NOT_PASSED"
    if computed:
        return False, str(computed[0])
    return True, None


def _require_type(value: Any, field_name: str, expected_type: type) -> None:
    if expected_type is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise _error("PREMISE_GATE_FIELD_TYPE_INVALID", f"Stage 0 field {field_name} must be an integer.", 409)
        return
    if not isinstance(value, expected_type):
        kind = "boolean" if expected_type is bool else "string"
        raise _error("PREMISE_GATE_FIELD_TYPE_INVALID", f"Stage 0 field {field_name} must be a {kind}.", 409)


def _require_string_list(value: Any, field_name: str) -> list[str]:
    if not isinstance(value, list):
        raise _error("PREMISE_GATE_FIELD_TYPE_INVALID", f"Stage 0 field {field_name} must be an array of strings.", 409)
    normalized: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise _error("PREMISE_GATE_FIELD_TYPE_INVALID", f"Stage 0 field {field_name} must be an array of strings.", 409)
        normalized.append(item)
    return normalized


def _reject_duplicate_json_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for key, value in pairs:
        if key in payload:
            raise _PremiseGateJsonDecodeGuardError(
                "PREMISE_GATE_DUPLICATE_JSON_KEY",
                f"Stage 0 output contains duplicate JSON key: {key}",
            )
        payload[key] = value
    return payload


def _reject_nonstandard_json_constant(value: str) -> Any:
    raise _PremiseGateJsonDecodeGuardError(
        "PREMISE_GATE_NONSTANDARD_JSON_CONSTANT",
        f"Stage 0 output contains unsupported JSON constant: {value}",
    )


def _reject_duplicate_json_keys_generic(
    pairs: list[tuple[str, Any]],
    *,
    code: str,
    prefix: str,
) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for key, value in pairs:
        if key in payload:
            raise _RuntimeJsonDecodeGuardError(code, f"{prefix}: {key}")
        payload[key] = value
    return payload


def _reject_nonstandard_json_constant_generic(
    value: str,
    *,
    code: str,
    prefix: str,
) -> Any:
    raise _RuntimeJsonDecodeGuardError(code, f"{prefix}: {value}")


def _compute_premise_gate_blockers(
    payload: dict[str, Any],
    *,
    primary_visual_element: list[str],
    opposing_visual_element: list[str],
) -> list[str]:
    blocker_codes: list[str] = []

    if not payload["premise"].strip():
        blocker_codes.append("PREMISE_MISSING")
    elif premise_word_count(payload["premise"]) > 18:
        blocker_codes.append("PREMISE_TOO_LONG")

    if not payload["human_consequence"].strip():
        blocker_codes.append("HUMAN_CONSEQUENCE_MISSING")

    demand_anchor = payload["demand_anchor"].strip()
    if not demand_anchor:
        blocker_codes.append("DEMAND_ANCHOR_MISSING")
    if not payload["title_keeps_anchor"] and not payload["thumbnail_keeps_anchor"]:
        has_replacement_anchor = bool(payload["replacement_anchor"].strip())
        has_replacement_justification = bool(payload["why_replacement_anchor_is_stronger"].strip())
        if not has_replacement_anchor:
            blocker_codes.append("DEMAND_ANCHOR_NOT_RETAINED")
        if not has_replacement_anchor or not has_replacement_justification:
            blocker_codes.append("REPLACEMENT_ANCHOR_JUSTIFICATION_MISSING")

    if payload["gateway_requires_niche_proper_noun"]:
        blocker_codes.append("NICHE_PROPER_NOUN_GATEWAY")

    if not payload["one_image_conflict"]:
        blocker_codes.append("ONE_IMAGE_CONFLICT_MISSING")

    primary_count = sum(1 for item in primary_visual_element if item.strip())
    opposing_count = sum(1 for item in opposing_visual_element if item.strip())
    if primary_count == 0 or opposing_count == 0:
        blocker_codes.append("VISUAL_ELEMENT_MISSING")
    if primary_count > 1 or opposing_count > 1 or primary_count + opposing_count > 2:
        blocker_codes.append("TOO_MANY_PRIMARY_VISUAL_ELEMENTS")

    if not payload["mobile_160px_comprehensible"]:
        blocker_codes.append("MOBILE_COMPREHENSION_FAILED")

    if not payload["specific_information_gap"].strip():
        blocker_codes.append("INFORMATION_GAP_MISSING")

    if not payload["first_15_second_deliverable"]:
        blocker_codes.append("FIRST_15_SECOND_DELIVERY_FAILED")

    if payload["opening_keyframe_count"] < 3 or payload["opening_keyframe_count"] > 5:
        blocker_codes.append("OPENING_KEYFRAME_COUNT_INVALID")

    if payload["hook_evidence_status"] == "UNVERIFIED":
        blocker_codes.append("HOOK_EVIDENCE_UNVERIFIED")

    ordered = [code for code in PREMISE_GATE_BLOCKER_ORDER if code in blocker_codes]
    return ordered


def _require_fields(payload: dict[str, Any], required_fields: set[str], *, missing_code: str, unknown_code: str, label: str, allow_unknown: bool = False) -> None:
    missing = sorted(required_fields - set(payload))
    if missing:
        raise _error(missing_code, f"{label} is missing required fields: {', '.join(missing)}", 409)
    if not allow_unknown:
        unknown = sorted(set(payload) - required_fields)
        if unknown:
            raise _error(unknown_code, f"{label} contains unknown fields: {', '.join(unknown)}", 409)


def _validate_enum(value: str, allowed: list[str], *, code: str, message: str) -> None:
    if value not in allowed:
        raise _error(code, message, 409)


def _require_string(value: Any, field_name: str, *, code: str, label: str) -> str:
    if not isinstance(value, str):
        raise _error(code, f"{label} field {field_name} must be a string.", 409)
    return value


def _require_bool(value: Any, field_name: str, *, code: str, label: str) -> bool:
    if not isinstance(value, bool):
        raise _error(code, f"{label} field {field_name} must be a boolean.", 409)
    return value


def _require_string_array(value: Any, field_name: str, *, code: str, label: str) -> list[str]:
    if not isinstance(value, list):
        raise _error(code, f"{label} field {field_name} must be an array of strings.", 409)
    normalized: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise _error(code, f"{label} field {field_name} must be an array of strings.", 409)
        normalized.append(item)
    return normalized


def _require_backup_packages(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        raise _error("CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", "Creative package machine block field backup_packages must be an array.", 409)
    normalized: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {"backup_id", "title", "thumbnail_concept", "package_direction"}:
            raise _error("CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", "Creative package backup_packages entries must contain backup_id, title, thumbnail_concept, and package_direction.", 409)
        normalized.append(
            {
                "backup_id": _require_string(item["backup_id"], "backup_id", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
                "title": _require_string(item["title"], "title", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
                "thumbnail_concept": _require_string(item["thumbnail_concept"], "thumbnail_concept", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
                "package_direction": _require_string(item["package_direction"], "package_direction", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
            }
        )
    return normalized


def build_package_authority_payload(parsed_fields: dict[str, Any], runtime_contract: dict[str, Any]) -> dict[str, Any]:
    locked_fields = runtime_contract.get("authority_locked_fields") or []
    return {field: parsed_fields[field] for field in locked_fields if field in parsed_fields}


def compute_package_authority_sha256(authority_payload: dict[str, Any]) -> str:
    return _sha256_bytes(_canonical_json_bytes(authority_payload))


def parse_creative_package_gate_output(output_text: str, runtime_contract: dict[str, Any]) -> dict[str, Any]:
    machine_block = _extract_markdown_json_block(
        output_text,
        heading=runtime_contract.get("machine_block_heading") or "## Collector Machine Block",
        missing_code="CREATIVE_PACKAGE_GATE_MACHINE_BLOCK_INVALID",
        missing_message="Creative package output must include a deterministic Collector Machine Block JSON section.",
    )
    payload = _strict_json_loads(
        machine_block,
        duplicate_code="CREATIVE_PACKAGE_GATE_DUPLICATE_JSON_KEY",
        duplicate_prefix="Creative package machine block contains duplicate JSON key",
        constant_code="CREATIVE_PACKAGE_GATE_NONSTANDARD_JSON_CONSTANT",
        constant_prefix="Creative package machine block contains unsupported JSON constant",
        malformed_code="CREATIVE_PACKAGE_GATE_MACHINE_BLOCK_INVALID",
        malformed_message="Creative package machine block must be a single JSON object with no surrounding prose.",
    )
    required_fields = set((runtime_contract.get("fields") or {}).keys())
    _require_fields(
        payload,
        required_fields,
        missing_code="CREATIVE_PACKAGE_GATE_REQUIRED_FIELD_MISSING",
        unknown_code="CREATIVE_PACKAGE_GATE_UNKNOWN_FIELD",
        label="Creative package machine block",
        allow_unknown=not runtime_contract.get("strict_unknown_fields", False),
    )
    parsed_fields = {
        "topic_candidate_id": _require_string(payload["topic_candidate_id"], "topic_candidate_id", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "package_version": _require_string(payload["package_version"], "package_version", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "primary_package_id": _require_string(payload["primary_package_id"], "primary_package_id", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "primary_package_direction": _require_string(payload["primary_package_direction"], "primary_package_direction", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "concrete_premise": _require_string(payload["concrete_premise"], "concrete_premise", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "human_consequence": _require_string(payload["human_consequence"], "human_consequence", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "demand_anchor": _require_string(payload["demand_anchor"], "demand_anchor", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "title_keeps_anchor": _require_bool(payload["title_keeps_anchor"], "title_keeps_anchor", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "thumbnail_keeps_anchor": _require_bool(payload["thumbnail_keeps_anchor"], "thumbnail_keeps_anchor", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "replacement_anchor": _require_string(payload["replacement_anchor"], "replacement_anchor", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "why_replacement_anchor_is_stronger": _require_string(payload["why_replacement_anchor_is_stronger"], "why_replacement_anchor_is_stronger", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "gateway_requires_niche_proper_noun": _require_bool(payload["gateway_requires_niche_proper_noun"], "gateway_requires_niche_proper_noun", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "one_image_conflict": _require_bool(payload["one_image_conflict"], "one_image_conflict", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "primary_visual_element": _require_string_array(payload["primary_visual_element"], "primary_visual_element", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "opposing_visual_element": _require_string_array(payload["opposing_visual_element"], "opposing_visual_element", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "specific_information_gap": _require_string(payload["specific_information_gap"], "specific_information_gap", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "mobile_160px_comprehensible": _require_bool(payload["mobile_160px_comprehensible"], "mobile_160px_comprehensible", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "first_15_second_deliverable": _require_bool(payload["first_15_second_deliverable"], "first_15_second_deliverable", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "primary_title": _require_string(payload["primary_title"], "primary_title", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "primary_thumbnail_concept": _require_string(payload["primary_thumbnail_concept"], "primary_thumbnail_concept", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "package_promise": _require_string(payload["package_promise"], "package_promise", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "first_15_second_proof": _require_string(payload["first_15_second_proof"], "first_15_second_proof", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "deeper_unresolved_question": _require_string(payload["deeper_unresolved_question"], "deeper_unresolved_question", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "backup_packages": _require_backup_packages(payload["backup_packages"]),
        "decision": _require_string(payload["decision"], "decision", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "blocker_codes": _require_string_array(payload["blocker_codes"], "blocker_codes", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
        "notes": _require_string(payload["notes"], "notes", code="CREATIVE_PACKAGE_GATE_FIELD_TYPE_INVALID", label="Creative package machine block"),
    }
    _validate_enum(parsed_fields["decision"], runtime_contract.get("allowed_enums", {}).get("decision", ["PRODUCE", "REVISE", "TOPIC_REJECTED"]), code="CREATIVE_PACKAGE_GATE_ENUM_INVALID", message="Creative package decision uses an unsupported enum value.")
    computed_blocker_codes = _compute_creative_package_gate_blockers(parsed_fields)
    validation_code = None
    validation_errors: list[str] = []
    status = "VALID"
    if parsed_fields["decision"] == "PRODUCE" and parsed_fields["blocker_codes"]:
        status = "INVALID"
        validation_code = "DECLARED_PRODUCE_WITH_BLOCKERS"
        validation_errors.append("Creative package declared PRODUCE but also declared blocker_codes.")
    elif parsed_fields["decision"] == "PRODUCE" and computed_blocker_codes:
        status = "INVALID"
        validation_code = "DECLARED_PRODUCE_WITH_BLOCKERS"
        validation_errors.append("Creative package declared PRODUCE but backend-computed blockers remain.")
    authority_payload = build_package_authority_payload(parsed_fields, runtime_contract)
    return {
        "status": status,
        "validation_code": validation_code,
        "validation_errors": validation_errors,
        "runtime_validation": {
            "runtime_parser_id": runtime_contract.get("runtime_parser_id") or CREATIVE_PACKAGE_GATE_RUNTIME_PARSER_ID,
            "contract_id": runtime_contract.get("contract_id") or CREATIVE_PACKAGE_GATE_CONTRACT_ID,
            "contract_sha256": runtime_contract["contract_sha256"],
            "schema_valid": True,
            "validation_status": status,
            "decision": parsed_fields["decision"],
            "declared_blocker_codes": parsed_fields["blocker_codes"],
            "computed_blocker_codes": computed_blocker_codes,
            "gate_passed": parsed_fields["decision"] == "PRODUCE" and not parsed_fields["blocker_codes"] and not computed_blocker_codes,
            "package_version": parsed_fields["package_version"],
            "package_authority_sha256": compute_package_authority_sha256(authority_payload),
            "package_authority_payload": authority_payload,
            "upstream_candidate_id": parsed_fields["topic_candidate_id"],
            "parsed_fields": parsed_fields,
        },
    }


def parse_package_appeal_output(output_text: str, runtime_contract: dict[str, Any]) -> dict[str, Any]:
    machine_block = _extract_markdown_json_block(
        output_text,
        heading=runtime_contract.get("machine_block_heading") or "## Collector Machine Block",
        missing_code="PACKAGE_APPEAL_MACHINE_BLOCK_INVALID",
        missing_message="Package appeal output must include a deterministic Collector Machine Block JSON section.",
    )
    payload = _strict_json_loads(
        machine_block,
        duplicate_code="PACKAGE_APPEAL_DUPLICATE_JSON_KEY",
        duplicate_prefix="Package appeal machine block contains duplicate JSON key",
        constant_code="PACKAGE_APPEAL_NONSTANDARD_JSON_CONSTANT",
        constant_prefix="Package appeal machine block contains unsupported JSON constant",
        malformed_code="PACKAGE_APPEAL_MACHINE_BLOCK_INVALID",
        malformed_message="Package appeal machine block must be a single JSON object with no surrounding prose.",
    )
    required_fields = set((runtime_contract.get("fields") or {}).keys())
    _require_fields(payload, required_fields, missing_code="PACKAGE_APPEAL_REQUIRED_FIELD_MISSING", unknown_code="PACKAGE_APPEAL_UNKNOWN_FIELD", label="Package appeal machine block", allow_unknown=not runtime_contract.get("strict_unknown_fields", False))
    parsed_fields = {
        "evaluated_package_version": _require_string(payload["evaluated_package_version"], "evaluated_package_version", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "evaluated_package_authority_sha256": _require_string(payload["evaluated_package_authority_sha256"], "evaluated_package_authority_sha256", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "package_integrity_result": _require_string(payload["package_integrity_result"], "package_integrity_result", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "package_appeal_result": _require_string(payload["package_appeal_result"], "package_appeal_result", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "concrete_premise_pass": _require_bool(payload["concrete_premise_pass"], "concrete_premise_pass", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "demand_anchor_retained": _require_bool(payload["demand_anchor_retained"], "demand_anchor_retained", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "one_image_conflict_pass": _require_bool(payload["one_image_conflict_pass"], "one_image_conflict_pass", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "specific_information_gap_pass": _require_bool(payload["specific_information_gap_pass"], "specific_information_gap_pass", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "mobile_160px_readability_pass": _require_bool(payload["mobile_160px_readability_pass"], "mobile_160px_readability_pass", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "first_15_second_deliverability_pass": _require_bool(payload["first_15_second_deliverability_pass"], "first_15_second_deliverability_pass", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "common_sense_answer_test_pass": _require_bool(payload["common_sense_answer_test_pass"], "common_sense_answer_test_pass", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "strongest_topic_asset_removal_test_pass": _require_bool(payload["strongest_topic_asset_removal_test_pass"], "strongest_topic_asset_removal_test_pass", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "decision": _require_string(payload["decision"], "decision", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "blocker_codes": _require_string_array(payload["blocker_codes"], "blocker_codes", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
        "notes": _require_string(payload["notes"], "notes", code="PACKAGE_APPEAL_FIELD_TYPE_INVALID", label="Package appeal machine block"),
    }
    enums = runtime_contract.get("allowed_enums", {})
    _validate_enum(parsed_fields["package_integrity_result"], enums.get("package_integrity_result", ["PASS", "FAIL"]), code="PACKAGE_APPEAL_ENUM_INVALID", message="Package appeal integrity result uses an unsupported enum value.")
    _validate_enum(parsed_fields["package_appeal_result"], enums.get("package_appeal_result", ["PASS", "REJECT"]), code="PACKAGE_APPEAL_ENUM_INVALID", message="Package appeal result uses an unsupported enum value.")
    _validate_enum(parsed_fields["decision"], enums.get("decision", ["PASS", "REVISE", "REJECT"]), code="PACKAGE_APPEAL_ENUM_INVALID", message="Package appeal decision uses an unsupported enum value.")
    computed_blocker_codes = _compute_package_appeal_blockers(parsed_fields)
    validation_code = None
    validation_errors: list[str] = []
    status = "VALID"
    if parsed_fields["decision"] == "PASS" and parsed_fields["blocker_codes"]:
        status = "INVALID"
        validation_code = "DECLARED_PASS_WITH_BLOCKERS"
        validation_errors.append("Package appeal declared PASS but also declared blocker_codes.")
    elif parsed_fields["decision"] == "PASS" and (computed_blocker_codes or parsed_fields["package_appeal_result"] != "PASS"):
        status = "INVALID"
        validation_code = "DECLARED_PASS_WITH_BLOCKERS"
        validation_errors.append("Package appeal declared PASS but backend-computed blockers remain.")
    return {
        "status": status,
        "validation_code": validation_code,
        "validation_errors": validation_errors,
        "runtime_validation": {
            "runtime_parser_id": runtime_contract.get("runtime_parser_id") or PACKAGE_APPEAL_RUNTIME_PARSER_ID,
            "contract_id": runtime_contract.get("contract_id") or PACKAGE_APPEAL_CONTRACT_ID,
            "contract_sha256": runtime_contract["contract_sha256"],
            "schema_valid": True,
            "validation_status": status,
            "decision": parsed_fields["decision"],
            "declared_blocker_codes": parsed_fields["blocker_codes"],
            "computed_blocker_codes": computed_blocker_codes,
            "gate_passed": parsed_fields["decision"] == "PASS" and parsed_fields["package_integrity_result"] == "PASS" and parsed_fields["package_appeal_result"] == "PASS" and not parsed_fields["blocker_codes"] and not computed_blocker_codes,
            "package_version": parsed_fields["evaluated_package_version"],
            "package_authority_sha256": parsed_fields["evaluated_package_authority_sha256"].strip().upper(),
            "parsed_fields": parsed_fields,
        },
    }


def parse_final_package_authority_output(artifacts: dict[str, str], runtime_contract: dict[str, Any]) -> dict[str, Any]:
    publishing_package = artifacts.get("publishing_package")
    if not isinstance(publishing_package, str):
        raise _error("FINAL_PUBLISHING_PACKAGE_MISSING", "Finalizer output is missing publishing_package.md.", 409)
    if "content" not in artifacts:
        raise _error("FINAL_CONTENT_ARTIFACT_MISSING", "Finalizer output is missing content.md.", 409)
    machine_block = _extract_markdown_json_block(
        publishing_package,
        heading=runtime_contract.get("machine_block_heading") or "## Collector Authority Block",
        missing_code="FINAL_PACKAGE_AUTHORITY_BLOCK_INVALID",
        missing_message="Publishing package must include a deterministic Collector Authority Block JSON section.",
    )
    payload = _strict_json_loads(
        machine_block,
        duplicate_code="FINAL_PACKAGE_DUPLICATE_JSON_KEY",
        duplicate_prefix="Final package authority block contains duplicate JSON key",
        constant_code="FINAL_PACKAGE_NONSTANDARD_JSON_CONSTANT",
        constant_prefix="Final package authority block contains unsupported JSON constant",
        malformed_code="FINAL_PACKAGE_AUTHORITY_BLOCK_INVALID",
        malformed_message="Final package authority block must be a single JSON object with no surrounding prose.",
    )
    required_fields = set(runtime_contract.get("authority_locked_fields") or [])
    _require_fields(payload, required_fields, missing_code="FINAL_PACKAGE_REQUIRED_FIELD_MISSING", unknown_code="FINAL_PACKAGE_UNKNOWN_FIELD", label="Final package authority block", allow_unknown=not runtime_contract.get("strict_unknown_fields", False))
    parsed_fields = {
        "package_version": _require_string(payload["package_version"], "package_version", code="FINAL_PACKAGE_FIELD_TYPE_INVALID", label="Final package authority block"),
        "package_authority_sha256": _require_string(payload["package_authority_sha256"], "package_authority_sha256", code="FINAL_PACKAGE_FIELD_TYPE_INVALID", label="Final package authority block").strip().upper(),
        "primary_package_id": _require_string(payload["primary_package_id"], "primary_package_id", code="FINAL_PACKAGE_FIELD_TYPE_INVALID", label="Final package authority block"),
        "primary_package_direction": _require_string(payload["primary_package_direction"], "primary_package_direction", code="FINAL_PACKAGE_FIELD_TYPE_INVALID", label="Final package authority block"),
        "primary_title": _require_string(payload["primary_title"], "primary_title", code="FINAL_PACKAGE_FIELD_TYPE_INVALID", label="Final package authority block"),
        "primary_thumbnail_concept": _require_string(payload["primary_thumbnail_concept"], "primary_thumbnail_concept", code="FINAL_PACKAGE_FIELD_TYPE_INVALID", label="Final package authority block"),
    }
    return {
        "status": "VALID",
        "validation_code": None,
        "validation_errors": [],
        "runtime_validation": {
            "runtime_parser_id": runtime_contract.get("runtime_parser_id") or FINAL_PACKAGE_AUTHORITY_RUNTIME_PARSER_ID,
            "contract_id": runtime_contract.get("contract_id") or FINAL_PACKAGE_AUTHORITY_CONTRACT_ID,
            "contract_sha256": runtime_contract["contract_sha256"],
            "schema_valid": True,
            "validation_status": "VALID",
            "decision": "PASS",
            "declared_blocker_codes": [],
            "computed_blocker_codes": [],
            "gate_passed": True,
            "package_version": parsed_fields["package_version"],
            "package_authority_sha256": parsed_fields["package_authority_sha256"],
            "parsed_fields": parsed_fields,
        },
    }


def runtime_candidate_is_approvable(runtime_validation: dict[str, Any]) -> tuple[bool, str | None]:
    parser_id = runtime_validation.get("runtime_parser_id")
    if parser_id == PREMISE_GATE_RUNTIME_PARSER_ID:
        return premise_gate_candidate_is_approvable(runtime_validation)
    if parser_id == CREATIVE_PACKAGE_GATE_RUNTIME_PARSER_ID:
        if runtime_validation.get("decision") != "PRODUCE":
            return False, "CREATIVE_PACKAGE_NOT_READY"
    elif parser_id == PACKAGE_APPEAL_RUNTIME_PARSER_ID:
        if runtime_validation.get("decision") != "PASS":
            return False, "PACKAGE_APPEAL_NOT_PASSED"
    elif parser_id == FINAL_PACKAGE_AUTHORITY_RUNTIME_PARSER_ID:
        return True, None
    else:
        return True, None
    declared = runtime_validation.get("declared_blocker_codes") or []
    computed = runtime_validation.get("computed_blocker_codes") or []
    if declared:
        return False, str(declared[0])
    if computed:
        return False, str(computed[0])
    if not runtime_validation.get("gate_passed"):
        return False, "RUNTIME_GATE_NOT_PASSED"
    return True, None


def _compute_creative_package_gate_blockers(payload: dict[str, Any]) -> list[str]:
    blocker_codes: list[str] = []
    if not payload["concrete_premise"].strip():
        blocker_codes.append("PACKAGE_PREMISE_MISSING")
    if not payload["human_consequence"].strip():
        blocker_codes.append("PACKAGE_HUMAN_CONSEQUENCE_MISSING")
    if not payload["demand_anchor"].strip():
        blocker_codes.append("PACKAGE_DEMAND_ANCHOR_MISSING")
    if not payload["title_keeps_anchor"] and not payload["thumbnail_keeps_anchor"]:
        has_replacement_anchor = bool(payload["replacement_anchor"].strip())
        has_replacement_justification = bool(payload["why_replacement_anchor_is_stronger"].strip())
        if not has_replacement_anchor:
            blocker_codes.append("PACKAGE_DEMAND_ANCHOR_NOT_RETAINED")
        if not has_replacement_anchor or not has_replacement_justification:
            blocker_codes.append("PACKAGE_REPLACEMENT_ANCHOR_JUSTIFICATION_MISSING")
    if payload["gateway_requires_niche_proper_noun"]:
        blocker_codes.append("PACKAGE_NICHE_PROPER_NOUN_GATEWAY")
    if not payload["one_image_conflict"]:
        blocker_codes.append("PACKAGE_ONE_IMAGE_CONFLICT_MISSING")
    primary_count = sum(1 for item in payload["primary_visual_element"] if item.strip())
    opposing_count = sum(1 for item in payload["opposing_visual_element"] if item.strip())
    if primary_count == 0 or opposing_count == 0:
        blocker_codes.append("PACKAGE_VISUAL_ELEMENT_MISSING")
    if primary_count != 1 or opposing_count != 1 or primary_count + opposing_count > 2:
        blocker_codes.append("PACKAGE_TOO_MANY_VISUAL_ELEMENTS")
    if not payload["specific_information_gap"].strip():
        blocker_codes.append("PACKAGE_INFORMATION_GAP_MISSING")
    if not payload["mobile_160px_comprehensible"]:
        blocker_codes.append("PACKAGE_MOBILE_READABILITY_FAILED")
    if not payload["first_15_second_deliverable"]:
        blocker_codes.append("PACKAGE_FIRST_15_SECOND_DELIVERY_FAILED")
    if not payload["primary_title"].strip():
        blocker_codes.append("PRIMARY_TITLE_MISSING")
    if not payload["primary_thumbnail_concept"].strip():
        blocker_codes.append("PRIMARY_THUMBNAIL_CONCEPT_MISSING")
    if not payload["package_version"].strip():
        blocker_codes.append("PACKAGE_VERSION_MISSING")
    return [code for code in CREATIVE_PACKAGE_GATE_BLOCKER_ORDER if code in blocker_codes]


def _compute_package_appeal_blockers(payload: dict[str, Any]) -> list[str]:
    blocker_codes: list[str] = []
    if payload["package_integrity_result"] != "PASS":
        blocker_codes.append("PACKAGE_INTEGRITY_FAILED")
    if not payload["concrete_premise_pass"]:
        blocker_codes.append("APPEAL_CONCRETE_PREMISE_FAILED")
    if not payload["demand_anchor_retained"]:
        blocker_codes.append("APPEAL_DEMAND_ANCHOR_FAILED")
    if not payload["one_image_conflict_pass"]:
        blocker_codes.append("APPEAL_ONE_IMAGE_CONFLICT_FAILED")
    if not payload["specific_information_gap_pass"]:
        blocker_codes.append("APPEAL_INFORMATION_GAP_FAILED")
    if not payload["mobile_160px_readability_pass"]:
        blocker_codes.append("APPEAL_MOBILE_READABILITY_FAILED")
    if not payload["first_15_second_deliverability_pass"]:
        blocker_codes.append("APPEAL_FIRST_15_SECOND_DELIVERY_FAILED")
    if not payload["common_sense_answer_test_pass"]:
        blocker_codes.append("APPEAL_COMMON_SENSE_TEST_FAILED")
    if not payload["strongest_topic_asset_removal_test_pass"]:
        blocker_codes.append("APPEAL_STRONGEST_ASSET_REMOVAL_TEST_FAILED")
    return [code for code in PACKAGE_APPEAL_BLOCKER_ORDER if code in blocker_codes]

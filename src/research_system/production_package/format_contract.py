from __future__ import annotations

import json
import re
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

from ..shared.storage.atomic import atomic_write_json, read_json


FORMAT_CONTRACT_PATH = "workflow/content_format_contract.json"
HIGH_DEPTH_PROFILE = "LONG_FORM_HIGH_DEPTH_V1"
PROFILE_NAMES = ("LONG_FORM", HIGH_DEPTH_PROFILE, "SHORT_FORM", "CUSTOM")
WORD_PATTERN = re.compile(r"\b[\w]+(?:['-][\w]+)*\b", flags=re.UNICODE)
HEADING_PATTERN = re.compile(r"^#{1,3}\s+\S", flags=re.MULTILINE)

# Historical contracts are validated against their recorded v1.0.0 policy and
# are never silently migrated to the v1.1.0 channel default.
LEGACY_LONG_FORM_PROFILE = {
    "target_duration_seconds": {"minimum": 480, "maximum": 720},
    "minimum_duration_seconds": 480,
    "target_narration_words": {"minimum": 1200, "maximum": 1800},
    "minimum_narration_words": 1100,
    "minimum_chapters": 5,
    "recommended_chapters": {"minimum": 5, "maximum": 8},
    "default_estimated_speaking_rate_wpm": 150,
}


def _find_config(filename: str) -> Path:
    source = Path(__file__).resolve()
    for candidate in (source.parent, *source.parents, Path(sys.prefix)):
        path = candidate / "config" / filename
        if path.is_file():
            return path
    raise FileNotFoundError(f"could not locate config/{filename}")


def _normalize_profile(value: dict[str, Any]) -> dict[str, Any]:
    profile = deepcopy(value)
    if "target_duration_minutes" in profile:
        profile["target_duration_seconds"] = {
            key: number * 60 for key, number in profile.pop("target_duration_minutes").items()
        }
    if "minimum_duration_minutes" in profile:
        profile["minimum_duration_seconds"] = profile.pop("minimum_duration_minutes") * 60
    if "soft_maximum_duration_minutes" in profile:
        profile["soft_maximum_duration_seconds"] = profile.pop("soft_maximum_duration_minutes") * 60
    profile.pop("explicit_selection_required", None)
    return profile


def _load_profile_config() -> tuple[dict[str, dict[str, Any]], dict[str, str], dict[str, str]]:
    raw = json.loads(_find_config("content_format_profiles.json").read_text(encoding="utf-8"))
    profiles = {
        name: _normalize_profile(value)
        for name, value in raw["profiles"].items()
        if name != "CUSTOM"
    }
    aliases = {str(key).upper(): str(value).upper() for key, value in raw.get("aliases", {}).items()}
    defaults_raw = json.loads(_find_config("channel_format_defaults.json").read_text(encoding="utf-8"))
    defaults = {
        channel_id: value["default_format_profile"]
        for channel_id, value in defaults_raw["channels"].items()
    }
    return profiles, defaults, aliases


DEFAULT_PROFILES, CHANNEL_DEFAULTS, PROFILE_ALIASES = _load_profile_config()


def _positive_number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError(f"{field} must be a positive number")
    return float(value)


def _positive_integer(value: Any, field: str, *, allow_zero: bool = False) -> int:
    minimum = 0 if allow_zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        qualifier = "a non-negative integer" if allow_zero else "a positive integer"
        raise ValueError(f"{field} must be {qualifier}")
    return value


def _custom_profile(custom: dict[str, Any]) -> dict[str, Any]:
    required = (
        "target_duration_seconds",
        "minimum_duration_seconds",
        "target_narration_words",
        "minimum_narration_words",
        "minimum_chapters",
        "estimated_speaking_rate_wpm",
    )
    missing = [name for name in required if custom.get(name) is None]
    if missing:
        raise ValueError(f"CUSTOM profile missing required thresholds: {', '.join(missing)}")
    target_duration = custom["target_duration_seconds"]
    target_words = custom["target_narration_words"]
    if not isinstance(target_duration, dict) or not isinstance(target_words, dict):
        raise ValueError("CUSTOM target duration and word count must have minimum and maximum")
    return {
        "target_duration_seconds": {
            "minimum": _positive_number(target_duration.get("minimum"), "target_duration_seconds.minimum"),
            "maximum": _positive_number(target_duration.get("maximum"), "target_duration_seconds.maximum"),
        },
        "minimum_duration_seconds": _positive_number(
            custom["minimum_duration_seconds"], "minimum_duration_seconds"
        ),
        "target_narration_words": {
            "minimum": _positive_integer(target_words.get("minimum"), "target_narration_words.minimum"),
            "maximum": _positive_integer(target_words.get("maximum"), "target_narration_words.maximum"),
        },
        "minimum_narration_words": _positive_integer(
            custom["minimum_narration_words"], "minimum_narration_words"
        ),
        "minimum_chapters": _positive_integer(custom["minimum_chapters"], "minimum_chapters"),
        "recommended_chapters": deepcopy(
            custom.get("recommended_chapters")
            or {"minimum": custom["minimum_chapters"], "maximum": custom["minimum_chapters"]}
        ),
        "default_estimated_speaking_rate_wpm": _positive_number(
            custom["estimated_speaking_rate_wpm"], "estimated_speaking_rate_wpm"
        ),
    }


def build_format_contract(
    profile: str,
    *,
    speaking_rate_wpm: float | None = None,
    custom: dict[str, Any] | None = None,
    selection_source: str = "EXPLICIT_OPERATOR_SELECTION",
) -> dict[str, Any]:
    requested = str(profile or "").strip().upper()
    if requested not in PROFILE_NAMES:
        raise ValueError(f"content format must be one of: {', '.join(PROFILE_NAMES)}")
    selected = PROFILE_ALIASES.get(requested, requested)
    if selected == "CUSTOM":
        profile_values = _custom_profile(custom or {})
    else:
        if custom:
            raise ValueError("custom thresholds are only valid with CUSTOM profile")
        profile_values = deepcopy(DEFAULT_PROFILES[selected])
    rate = _positive_number(
        speaking_rate_wpm or profile_values["default_estimated_speaking_rate_wpm"],
        "estimated_speaking_rate_wpm",
    )
    allowed = profile_values.get("allowed_estimated_speaking_rate_wpm")
    if allowed and not float(allowed["minimum"]) <= rate <= float(allowed["maximum"]):
        raise ValueError(
            "estimated_speaking_rate_wpm must be between "
            f"{allowed['minimum']} and {allowed['maximum']} for {selected}"
        )
    contract = {
        "schema_name": "content_format_contract",
        "schema_version": "1.1.0" if selected == HIGH_DEPTH_PROFILE else "1.0.0",
        "selected_format_profile": selected,
        "selection_source": selection_source,
        **profile_values,
        "estimated_speaking_rate_wpm": rate,
    }
    _validate_threshold_order(contract)
    return contract


def _validate_threshold_order(contract: dict[str, Any]) -> None:
    duration = contract["target_duration_seconds"]
    words = contract["target_narration_words"]
    chapters = contract["recommended_chapters"]
    if duration["minimum"] > duration["maximum"]:
        raise ValueError("target duration minimum cannot exceed maximum")
    if words["minimum"] > words["maximum"]:
        raise ValueError("target word-count minimum cannot exceed maximum")
    if chapters["minimum"] > chapters["maximum"]:
        raise ValueError("recommended chapter minimum cannot exceed maximum")
    if contract["minimum_duration_seconds"] > duration["minimum"]:
        raise ValueError("minimum duration cannot exceed target duration minimum")
    if contract["minimum_narration_words"] > words["minimum"]:
        raise ValueError("minimum narration words cannot exceed target word-count minimum")
    if contract["minimum_chapters"] > chapters["minimum"]:
        raise ValueError("minimum chapters cannot exceed recommended chapter minimum")


def channel_default_profile(channel_id: str) -> str | None:
    return CHANNEL_DEFAULTS.get(str(channel_id).strip())


def select_content_format(
    project_dir: Path | str,
    *,
    profile: str | None = None,
    speaking_rate_wpm: float | None = None,
    custom: dict[str, Any] | None = None,
) -> dict[str, Any]:
    project_dir = Path(project_dir)
    manifest = read_json(project_dir / "content_project_manifest.json")
    selected = profile or channel_default_profile(manifest["channel_id"])
    if not selected:
        raise ValueError("content format is required; no channel default is configured")
    source = "EXPLICIT_OPERATOR_SELECTION" if profile else "CHANNEL_DEFAULT_OPERATOR_CONFIRMED"
    contract = build_format_contract(
        selected,
        speaking_rate_wpm=speaking_rate_wpm,
        custom=custom,
        selection_source=source,
    )
    contract["content_project_id"] = manifest["content_project_id"]
    contract["channel_id"] = manifest["channel_id"]
    atomic_write_json(project_dir / FORMAT_CONTRACT_PATH, contract, fsync=True)
    return contract


def _validate_legacy_long_form(contract: dict[str, Any]) -> None:
    expected = {
        "schema_name": "content_format_contract",
        "schema_version": "1.0.0",
        "selected_format_profile": "LONG_FORM",
        "selection_source": contract.get("selection_source", "EXPLICIT_OPERATOR_SELECTION"),
        **LEGACY_LONG_FORM_PROFILE,
        "estimated_speaking_rate_wpm": float(contract.get("estimated_speaking_rate_wpm", 0)),
    }
    for field, value in expected.items():
        if contract.get(field) != value:
            raise ValueError(f"historical content format contract field is invalid: {field}")


def validate_format_contract(contract: dict[str, Any]) -> dict[str, Any]:
    if contract.get("selected_format_profile") == "LONG_FORM" and contract.get("schema_version") == "1.0.0":
        _validate_legacy_long_form(contract)
        return contract
    selected = contract.get("selected_format_profile", "")
    rebuilt = build_format_contract(
        selected,
        speaking_rate_wpm=contract.get("estimated_speaking_rate_wpm"),
        custom=contract if selected == "CUSTOM" else None,
        selection_source=contract.get("selection_source", "EXPLICIT_OPERATOR_SELECTION"),
    )
    for field, value in rebuilt.items():
        if contract.get(field) != value:
            raise ValueError(f"content format contract field is invalid: {field}")
    return contract


def require_format_contract(project_dir: Path | str) -> dict[str, Any]:
    path = Path(project_dir) / FORMAT_CONTRACT_PATH
    if not path.is_file():
        raise ValueError("approved package requires an explicit content format contract")
    return validate_format_contract(read_json(path))


def narration_word_count(markdown: str) -> int:
    text = re.sub(r"`[^`]*`", " ", markdown)
    text = re.sub(r"https?://\S+", " ", text)
    return len(WORD_PATTERN.findall(text))


def narration_chapter_count(markdown: str) -> int:
    return len(HEADING_PATTERN.findall(markdown))


def _evidence_bearing_count(project_dir: Path, *, high_depth: bool) -> int | None:
    coverage_path = project_dir / "workflow" / "evidence_coverage_contract.json"
    if coverage_path.is_file():
        coverage = read_json(coverage_path)
        return len({
            str(claim.get("section_id"))
            for claim in coverage.get("major_claims", [])
            if claim.get("section_id") and claim.get("evidence_entry_ids")
        })
    if high_depth:
        return 0
    path = project_dir / "workflow" / "evidence_ledger.json"
    if not path.is_file():
        return None
    entries = read_json(path)
    if not isinstance(entries, list):
        return None
    return sum(1 for entry in entries if entry.get("source_references"))


def evaluate_format_duration(
    project_dir: Path | str,
    *,
    contract_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    project_dir = Path(project_dir)
    failures: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    try:
        contract = validate_format_contract(contract_override) if contract_override else require_format_contract(project_dir)
    except (OSError, ValueError) as exc:
        return {
            "schema": "research-package-validation/v1.1",
            "validation_verdict": "BLOCKED",
            "selected_format_profile": None,
            "narration_word_count": 0,
            "estimated_duration_seconds": 0.0,
            "chapter_count": 0,
            "evidence_bearing_section_count": 0,
            "selected_speaking_rate_wpm": None,
            "validation_failures": [{"code": "CONTENT_FORMAT_MISSING_OR_INVALID", "message": str(exc)}],
            "validation_warnings": [],
            "remediation": ["Select and save a valid high-depth LONG_FORM, SHORT_FORM, or CUSTOM format."],
        }
    high_depth = contract["selected_format_profile"] == HIGH_DEPTH_PROFILE
    narration_path = project_dir / "workflow" / "narration_v1.md"
    if not narration_path.is_file():
        narration_path = project_dir / "content.md"
    narration = narration_path.read_text(encoding="utf-8") if narration_path.is_file() else ""
    words = narration_word_count(narration)
    chapters = narration_chapter_count(narration)
    evidence_sections = _evidence_bearing_count(project_dir, high_depth=high_depth)
    rate = float(contract["estimated_speaking_rate_wpm"])
    duration = round((words / rate) * 60, 3) if words else 0.0

    if not narration.strip():
        failures.append({"code": "NARRATION_MISSING", "message": "Narration is required."})
    if words < int(contract["minimum_narration_words"]):
        failures.append({
            "code": "NARRATION_WORD_COUNT_BELOW_MINIMUM",
            "message": f"Narration has {words} words; minimum is {contract['minimum_narration_words']}.",
        })
    if duration < float(contract["minimum_duration_seconds"]):
        failures.append({
            "code": "ESTIMATED_DURATION_BELOW_MINIMUM",
            "message": f"Estimated duration is {duration} seconds; minimum is {contract['minimum_duration_seconds']}.",
        })
    if chapters < int(contract["minimum_chapters"]):
        failures.append({
            "code": "CHAPTER_COUNT_BELOW_MINIMUM",
            "message": f"Narration has {chapters} chapters; minimum is {contract['minimum_chapters']}.",
        })
    minimum_evidence = contract.get("minimum_evidence_bearing_sections")
    if minimum_evidence is not None and int(evidence_sections or 0) < int(minimum_evidence):
        failures.append({
            "code": "EVIDENCE_BEARING_SECTIONS_BELOW_MINIMUM",
            "message": f"Evidence-bearing sections total {evidence_sections or 0}; minimum is {minimum_evidence}.",
        })
    if not failures:
        if words < int(contract["target_narration_words"]["minimum"]):
            warnings.append({"code": "BELOW_TARGET_WORD_RANGE", "message": "Narration passes minimum but is below target."})
        if duration < float(contract["target_duration_seconds"]["minimum"]):
            warnings.append({"code": "BELOW_TARGET_DURATION_RANGE", "message": "Duration passes minimum but is below target."})
        if chapters < int(contract["recommended_chapters"]["minimum"]):
            warnings.append({"code": "BELOW_RECOMMENDED_CHAPTERS", "message": "Chapter count passes minimum but is below recommendation."})
    soft_max = contract.get("soft_maximum_duration_seconds")
    if soft_max and duration > float(soft_max):
        warnings.append({
            "code": "SOFT_MAXIMUM_DURATION_EXCEEDED",
            "message": f"Estimated duration {duration} seconds exceeds soft maximum {soft_max}.",
        })

    return {
        "schema": "research-package-validation/v1.1",
        "validation_verdict": "BLOCKED" if failures else "PASS",
        "selected_format_profile": contract["selected_format_profile"],
        "format_selection_source": contract["selection_source"],
        "target_duration_seconds": contract["target_duration_seconds"],
        "minimum_duration_seconds": contract["minimum_duration_seconds"],
        "soft_maximum_duration_seconds": contract.get("soft_maximum_duration_seconds"),
        "target_narration_words": contract["target_narration_words"],
        "minimum_narration_words": contract["minimum_narration_words"],
        "minimum_chapters": contract["minimum_chapters"],
        "recommended_chapters": contract["recommended_chapters"],
        "minimum_evidence_bearing_sections": minimum_evidence,
        "narration_word_count": words,
        "estimated_duration_seconds": duration,
        "chapter_count": chapters,
        "evidence_bearing_section_count": evidence_sections,
        "selected_speaking_rate_wpm": rate,
        "validation_failures": failures,
        "validation_warnings": warnings,
        "remediation": [item["message"] for item in failures],
    }

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import mimetypes
import os
import re
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from jsonschema import Draft202012Validator


SCHEMA_NAME = "research_mode_workspace"
SCHEMA_VERSION = "1.0.0"
ANALYSIS_SCHEMA_NAME = "external_analysis_import"
ANALYSIS_SCHEMA_VERSION = "1.0.0"
PACK_SCHEMA_NAME = "combined_chatgpt_input_pack_manifest"
PACK_SCHEMA_VERSION = "1.0.0"
MODES = {"CHANNEL_CONTINUATION", "MARKET_DISCOVERY"}
DISPOSITIONS = {
    "KEEP_FOR_REVIEW",
    "REJECT",
    "NEEDS_SOURCE_VERIFICATION",
    "READY_FOR_MANUAL_RESEARCH_INTAKE",
}
WORKSPACE_CONFIRMATION = "CONFIRM_RESEARCH_MODE_WORKSPACE"
INTAKE_CONFIRMATION = "CONFIRM_DRAFT_RESEARCH_INTAKE"
MAX_IMPORT_BYTES = 262_144
DEFAULT_EXPORT_ID = "combined_chatgpt_export:d8883663fda260c075a3"
DEFAULT_EXPORT_SHA256 = "d679cf58a05206e1f91b97573f1b3b298f85aecbe99b33fd96946837262e4fba"
DEFAULT_EXPORT_PATH = Path(
    r"D:\Youtube\_outputs\studio\milestone-4-combined-chatgpt-export"
) / "combined_chatgpt_input_pack.zip"
DEFAULT_STUDIO_EXPORT_RUNTIME_ROOT = Path(
    r"D:\Youtube\_runtime\studio-control\combined_chatgpt_export\exports"
)
DEFAULT_OUTPUT_ROOT = Path(r"D:\Youtube\_outputs\research\milestone-5-dual-mode")
NON_ASCII_SOURCE_LABEL_CORRECTIONS = {
    "UCXwOVioPSL6T3mBvcGFuOYg": {
        "display_label": "경제초고수",
        "corrupt_aliases": {"?????", "ê²½ì œì´ˆê³ ìˆ˜", "\ufffd"},
    },
}
ALLOWED_SECTIONS = (
    "observations",
    "hypotheses",
    "recommendations",
    "possible_topics",
    "source_research_requirements",
    "factual_claims_requiring_verification",
    "provisional_outlines",
    "unresolved_questions",
)

WORKSPACE_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": [
        "schema_name",
        "schema_version",
        "workspace_id",
        "mode",
        "title",
        "created_at",
        "updated_at",
        "selected_combined_export_id",
        "selected_dataset_ids",
        "target_owned_channel",
        "selected_public_sources",
        "dataset_purpose_context",
        "source_manifest_checksums",
        "refresh_lineage",
        "workspace_status",
        "external_analysis_import_count",
        "owner_review_status",
        "no_analysis_declaration",
        "pack_sha256",
    ],
    "additionalProperties": False,
    "properties": {
        "schema_name": {"const": SCHEMA_NAME},
        "schema_version": {"const": SCHEMA_VERSION},
        "workspace_id": {"type": "string", "pattern": "^research_workspace:[a-f0-9]{20}$"},
        "mode": {"enum": sorted(MODES)},
        "title": {"type": "string", "minLength": 1, "maxLength": 160},
        "created_at": {"type": "string"},
        "updated_at": {"type": "string"},
        "selected_combined_export_id": {"type": "string"},
        "selected_dataset_ids": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
        "target_owned_channel": {
            "anyOf": [
                {"type": "null"},
                {
                    "type": "object",
                    "required": ["label", "channel_id"],
                    "additionalProperties": False,
                    "properties": {
                        "label": {"type": "string"},
                        "channel_id": {"type": "string"},
                    },
                },
            ]
        },
        "selected_public_sources": {"type": "array", "items": {"type": "string"}, "uniqueItems": True},
        "dataset_purpose_context": {"type": "object"},
        "source_manifest_checksums": {"type": "object", "additionalProperties": {"type": "string"}},
        "refresh_lineage": {"type": "object"},
        "workspace_status": {"enum": ["READY", "SENT_EXTERNALLY", "RESPONSE_IMPORTED"]},
        "external_analysis_import_count": {"type": "integer", "minimum": 0},
        "owner_review_status": {"enum": ["NOT_STARTED", "PENDING", "IN_REVIEW"]},
        "no_analysis_declaration": {
            "type": "object",
            "required": [
                "analysis_performed",
                "embedded_ai",
                "external_model_called",
                "recommendations_generated",
                "automatic_approval",
            ],
            "additionalProperties": False,
            "properties": {
                "analysis_performed": {"const": False},
                "embedded_ai": {"const": False},
                "external_model_called": {"const": False},
                "recommendations_generated": {"const": False},
                "automatic_approval": {"const": False},
            },
        },
        "pack_sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
    },
}

STRICT_JSON_IMPORT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": ["schema_name", "schema_version", "sections"],
    "additionalProperties": False,
    "properties": {
        "schema_name": {"const": ANALYSIS_SCHEMA_NAME},
        "schema_version": {"const": ANALYSIS_SCHEMA_VERSION},
        "sections": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                key: {
                    "type": "array",
                    "maxItems": 200,
                    "items": {"type": "string", "minLength": 1, "maxLength": 4000},
                }
                for key in ALLOWED_SECTIONS
            },
        },
    },
}


class ResearchModesError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _error(code: str, message: str, status: int = 400) -> ResearchModesError:
    return ResearchModesError(code, message, status)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _safe_component(value: str) -> str:
    return value.replace(":", "_")


def _atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(_canonical_bytes(value) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def _validate_member_name(name: str) -> None:
    if not name or "\\" in name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise _error("SOURCE_PACK_INVALID", "Source pack contains an unsafe path.")
    path = PurePosixPath(name)
    if any(part in {"", ".", ".."} for part in path.parts):
        raise _error("SOURCE_PACK_INVALID", "Source pack contains an unsafe path.")


def _zip_bytes(files: dict[str, bytes]) -> bytes:
    import io

    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, files[name])
    return output.getvalue()


def _parse_checksums(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"([a-f0-9]{64})  (.+)", line.strip())
        if not match:
            raise _error("SOURCE_PACK_INVALID", "Source checksum manifest is malformed.")
        digest, name = match.groups()
        _validate_member_name(name)
        if name in result:
            raise _error("SOURCE_PACK_INVALID", "Source checksum manifest has duplicate paths.")
        result[name] = digest
    return result


def _require_text(value: Any, label: str, maximum: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _error("INVALID_REQUEST", f"{label} is required.")
    normalized = value.strip()
    if len(normalized) > maximum or any(token in normalized for token in ("\x00", "\r")):
        raise _error("INVALID_REQUEST", f"{label} is invalid.")
    return normalized


def _normalized_list(value: Any, label: str, *, required: bool = False) -> list[str]:
    if not isinstance(value, list):
        raise _error("INVALID_REQUEST", f"{label} must be a list.")
    result = sorted(
        {
            _require_text(item, label, 256)
            for item in value
        }
    )
    if required and not result:
        raise _error("INVALID_REQUEST", f"{label} requires at least one selection.")
    return result


def _dataset_purpose_context(source: dict[str, Any], selected_dataset_ids: list[str]) -> dict[str, Any]:
    selected = [
        item for item in source.get("selected_datasets", [])
        if item.get("dataset_id") in selected_dataset_ids
    ]
    contexts: dict[str, Any] = {}
    for item in selected:
        dataset_id = str(item.get("dataset_id") or "")
        purpose = item.get("purpose") if isinstance(item.get("purpose"), dict) else None
        lineage = item.get("research_plan_lineage") if isinstance(item.get("research_plan_lineage"), dict) else None
        if purpose:
            contexts[dataset_id] = {
                "provenance_status": str(purpose.get("provenance_status") or "RECORDED_IN_SOURCE_DATASET"),
                "research_objective": str(
                    purpose.get("why_this_dataset_exists", {}).get("research_objective")
                    if isinstance(purpose.get("why_this_dataset_exists"), dict)
                    else purpose.get("research_objective") or ""
                ),
                "research_questions": [
                    str(value) for value in (
                        purpose.get("why_this_dataset_exists", {}).get("research_questions", [])
                        if isinstance(purpose.get("why_this_dataset_exists"), dict)
                        else purpose.get("research_questions", [])
                    )
                ],
                "intended_use": [str(value) for value in purpose.get("what_it_can_support", [])],
            }
        elif lineage:
            contexts[dataset_id] = {
                "provenance_status": "PLAN_BACKED",
                "plan_id": str(lineage.get("plan_id") or ""),
                "revision": lineage.get("revision"),
                "research_objective": str(lineage.get("objective_statement") or ""),
                "research_questions": [str(value) for value in lineage.get("research_questions", [])],
                "intended_use": [str(value) for value in lineage.get("intended_downstream_use", [])],
            }
        elif dataset_id == "public_dataset:611d48bc7b06125b9a6e":
            contexts[dataset_id] = {
                "provenance_status": "CREATED_BEFORE_RESEARCH_PLAN_REQUIREMENT",
                "purpose_at_creation": "NOT_FORMALLY_RECORDED",
                "known_boundary": "owner authorized collection; exact source identities; latest-100 boundary; public viewCount > 1000; request budget 20",
            }
    return {
        "schema_name": "research_modes_dataset_purpose_context",
        "schema_version": "1.0.0",
        "contexts": contexts,
        "automatic_workspace_creation": False,
    }


def _guide(mode: str) -> str:
    common = """# Evidence and analysis boundaries

- Owned analytics and public observations are different evidence classes.
- Hidden or missing values are not zero.
- Public competitors expose no CTR, retention, watch time, or private analytics.
- The Research >1000 public-view threshold is only an inclusion filter, not a viral classification.
- External ChatGPT outputs are unverified analysis.
- Competitor metadata is not a factual source for a script.
- Factual claims require independent verification.
- Distinctive wording and scripts must not be reproduced.
- No conclusion is automatically approved.
"""
    if mode == "CHANNEL_CONTINUATION":
        return common + """
## Channel Continuation Research

Compare authorized owned-channel observations with selected public references without
treating private and public metrics as equivalent. Map recurring topics and title
structures, identify hypotheses for possible directions, list missing independent
evidence, and propose a source-research plan. Do not choose the next video, copy a
competitor script, or imitate one channel's distinctive voice.
"""
    return common + """
## Market and Trend Discovery

Keep public YouTube metadata snapshots, YouTube search-result ordering snapshots,
external search-trend signals, and channel-fit assessments separate.
Search-result ordering is not search volume, total demand, market size, trend certainty,
or a guaranteed opportunity. Propose niche clusters, recurring topic patterns, content-gap
hypotheses, and source-research plans without acquiring new data.
"""


def _task(mode: str) -> str:
    subject = "current-channel continuation" if mode == "CHANNEL_CONTINUATION" else "market and trend discovery"
    return f"""# External ChatGPT task

Review the validated input pack for {subject}. Return analysis using these neutral
sections when applicable: observations, hypotheses, recommendations, possible topics,
source-research requirements, factual claims requiring verification, provisional
outlines, and unresolved questions.

Do not invent facts, treat missing values as zero, reproduce scripts or distinctive
wording, or present your output as verified evidence. Mark claims that require
independent sources. The owner will review every item manually.
"""


def _templates() -> dict[str, bytes]:
    return {
        "review_templates/EXTERNAL_ANALYSIS_TEMPLATE.md": (
            "# Observations\n\n- \n\n# Hypotheses\n\n- \n\n# Recommendations\n\n- \n\n"
            "# Possible topics\n\n- \n\n# Source-research requirements\n\n- \n\n"
            "# Factual claims requiring verification\n\n- \n\n# Provisional outlines\n\n- \n\n"
            "# Unresolved questions\n\n- \n"
        ).encode("utf-8"),
        "review_templates/SOURCE_RESEARCH_PLAN_TEMPLATE.md": (
            "# Source research plan\n\n- Claim to verify:\n- Independent source class:\n"
            "- Search approach:\n- Stop condition:\n- Unresolved limitation:\n"
        ).encode("utf-8"),
        "review_templates/OWNER_REVIEW_CHECKLIST.md": (
            "# Owner review checklist\n\n- [ ] Evidence classes remain separate.\n"
            "- [ ] Missing values were not treated as zero.\n- [ ] No factual claim is accepted without an independent source.\n"
            "- [ ] No distinctive wording or script was reproduced.\n- [ ] Every retained item has an explicit disposition.\n"
        ).encode("utf-8"),
    }


class ResearchModesManager:
    def __init__(
        self,
        root: Path | str,
        *,
        source_pack_path: Path | str | None = None,
        output_root: Path | str | None = None,
        accepted_export_id: str = DEFAULT_EXPORT_ID,
        accepted_export_sha256: str | None = DEFAULT_EXPORT_SHA256,
        studio_export_runtime_root: Path | str | None = None,
    ):
        self.root = Path(root).resolve()
        self.runtime_root = self.root / "research_modes"
        self.source_pack_path = Path(source_pack_path or DEFAULT_EXPORT_PATH).resolve()
        self.output_root = Path(output_root or DEFAULT_OUTPUT_ROOT).resolve()
        self.accepted_export_id = accepted_export_id
        self.accepted_export_sha256 = accepted_export_sha256
        self.studio_export_runtime_root = Path(
            studio_export_runtime_root or DEFAULT_STUDIO_EXPORT_RUNTIME_ROOT
        ).resolve()

    def _workspace_dir(self, workspace_id: str) -> Path:
        if not re.fullmatch(r"research_workspace:[a-f0-9]{20}", workspace_id):
            raise _error("WORKSPACE_NOT_FOUND", "Research workspace was not found.", 404)
        return self.runtime_root / "workspaces" / _safe_component(workspace_id)

    def _analysis_dir(self, workspace_id: str, analysis_id: str) -> Path:
        if not re.fullmatch(r"external_analysis:[a-f0-9]{20}", analysis_id):
            raise _error("ANALYSIS_NOT_FOUND", "External analysis was not found.", 404)
        return self._workspace_dir(workspace_id) / "imports" / _safe_component(analysis_id)

    def _source_pack_identity(self, export_id: str | None) -> tuple[str, Path, str | None]:
        selected = export_id or self.accepted_export_id
        if selected == self.accepted_export_id:
            return selected, self.source_pack_path, self.accepted_export_sha256
        if not re.fullmatch(r"combined_chatgpt_export:[a-f0-9]{20}", selected):
            raise _error("SOURCE_PACK_NOT_FOUND", "The selected Studio combined export is unavailable.", 404)
        path = (
            self.studio_export_runtime_root
            / _safe_component(selected)
            / "combined_chatgpt_input_pack.zip"
        ).resolve()
        if path.parent.parent != self.studio_export_runtime_root:
            raise _error("SOURCE_PACK_NOT_FOUND", "The selected Studio combined export is unavailable.", 404)
        return selected, path, None

    def _validate_source_pack(self, export_id: str | None = None) -> dict[str, Any]:
        selected_export_id, source_pack_path, accepted_sha256 = self._source_pack_identity(export_id)
        if not source_pack_path.is_file():
            raise _error("SOURCE_PACK_NOT_FOUND", "The accepted Studio combined export is unavailable.", 409)
        zip_sha = _sha256_file(source_pack_path)
        if accepted_sha256 and zip_sha != accepted_sha256:
            raise _error("SOURCE_PACK_INVALID", "The accepted Studio combined export checksum does not match.", 409)
        try:
            with zipfile.ZipFile(source_pack_path) as archive:
                names = archive.namelist()
                if len(names) != len(set(names)):
                    raise _error("SOURCE_PACK_INVALID", "Source pack contains duplicate paths.")
                for name in names:
                    _validate_member_name(name)
                if "manifest.json" not in names or "checksums.sha256" not in names:
                    raise _error("SOURCE_PACK_INVALID", "Source pack is missing its manifest or checksums.")
                manifest_bytes = archive.read("manifest.json")
                manifest = json.loads(manifest_bytes.decode("utf-8"))
                checksums = _parse_checksums(archive.read("checksums.sha256").decode("utf-8"))
                for name, digest in checksums.items():
                    if name not in names or _sha256_bytes(archive.read(name)) != digest:
                        raise _error("SOURCE_PACK_INVALID", "Source pack checksum validation failed.")
        except (zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise _error("SOURCE_PACK_INVALID", "The accepted Studio combined export is malformed.", 409) from exc
        if (
            manifest.get("schema_name") != PACK_SCHEMA_NAME
            or manifest.get("schema_version") != PACK_SCHEMA_VERSION
            or manifest.get("combined_export_id") != selected_export_id
            or manifest.get("status") != "COMPLETE"
        ):
            raise _error("SOURCE_PACK_INVALID", "The Studio combined export identity is not accepted.", 409)
        return {
            "export_id": selected_export_id,
            "created_at": manifest.get("created_at") or manifest.get("generated_at") or manifest.get("export_created_at"),
            "zip_sha256": zip_sha,
            "manifest_sha256": _sha256_bytes(manifest_bytes),
            "selected_datasets": manifest.get("selected_datasets", []),
            "source_packs": manifest.get("source_packs", []),
            "combined_coverage": manifest.get("combined_coverage", {}),
            "known_missing_data": manifest.get("known_missing_data", []),
            "entry_count": len(names),
            "_source_pack_path": source_pack_path,
        }

    @staticmethod
    def _source_identity_labels(source: dict[str, Any]) -> dict[str, str]:
        labels: dict[str, str] = {}
        try:
            with zipfile.ZipFile(source["_source_pack_path"]) as archive:
                for name in ("index/channel_identity_map.csv", "index/source_index.csv"):
                    if name not in archive.namelist():
                        continue
                    rows = csv.DictReader(io.StringIO(archive.read(name).decode("utf-8")))
                    for row in rows:
                        channel_id = str(row.get("canonical_channel_id") or "")
                        label = str(row.get("source_label") or "")
                        if channel_id and label and channel_id not in labels:
                            labels[channel_id] = label
                    if labels:
                        break
        except (UnicodeDecodeError, zipfile.BadZipFile, KeyError):
            return {}
        return labels

    @classmethod
    def _correct_public_source_labels(
        cls, selected: list[str], source: dict[str, Any]
    ) -> tuple[list[str], list[dict[str, str]]]:
        identity_labels = cls._source_identity_labels(source)
        if not identity_labels:
            return selected, []
        selected_set = set(selected)
        corrections: list[dict[str, str]] = []
        corrected = list(selected)
        for channel_id, correction in NON_ASCII_SOURCE_LABEL_CORRECTIONS.items():
            canonical_label = identity_labels.get(channel_id)
            if canonical_label != correction["display_label"]:
                continue
            aliases = correction["corrupt_aliases"]
            for index, value in enumerate(corrected):
                if value not in aliases or canonical_label in selected_set:
                    continue
                corrected[index] = canonical_label
                corrections.append({
                    "canonical_channel_id": channel_id,
                    "original_label_state": (
                        "QUESTION_MARK_SUBSTITUTION"
                        if "?" in value
                        else "REPLACEMENT_CHARACTER_OR_MOJIBAKE"
                    ),
                    "corrected_label": canonical_label,
                    "reason": "NON_ASCII_SOURCE_LABEL_ENCODING_FIX",
                })
                selected_set.discard(value)
                selected_set.add(canonical_label)
        return sorted(set(corrected)), corrections

    def list_sources(self) -> dict[str, Any]:
        export_ids = [self.accepted_export_id]
        if self.studio_export_runtime_root.is_dir():
            for path in sorted(self.studio_export_runtime_root.glob("*/combined_chatgpt_input_pack.zip")):
                candidate = "combined_chatgpt_export:" + path.parent.name.removeprefix(
                    "combined_chatgpt_export_"
                )
                if re.fullmatch(r"combined_chatgpt_export:[a-f0-9]{20}", candidate):
                    export_ids.append(candidate)
        sources = []
        for export_id in dict.fromkeys(export_ids):
            try:
                sources.append(self._validate_source_pack(export_id))
            except ResearchModesError:
                if export_id == self.accepted_export_id:
                    raise
        return {
            "combined_exports": [{
                "export_id": source["export_id"],
                "status": "COMPLETE",
                "created_at": source.get("created_at"),
                "zip_sha256": source["zip_sha256"],
                "selected_datasets": source["selected_datasets"],
                "source_revisions": [
                    {
                        "dataset_id": item.get("dataset_id"),
                        "source_manifest_sha256": item.get("source_manifest_sha256"),
                    }
                    for item in source["source_packs"]
                    if item.get("dataset_id")
                ],
                "coverage": source["combined_coverage"],
                "known_missing_data": source["known_missing_data"],
            } for source in sources]
        }

    def list_workspaces(self) -> dict[str, Any]:
        items = []
        root = self.runtime_root / "workspaces"
        if root.is_dir():
            for path in sorted(root.glob("*/workspace.json")):
                items.append(json.loads(path.read_text(encoding="utf-8")))
        return {"workspaces": sorted(items, key=lambda item: item["created_at"], reverse=True)}

    def get_workspace(self, workspace_id: str) -> dict[str, Any]:
        path = self._workspace_dir(workspace_id) / "workspace.json"
        if not path.is_file():
            raise _error("WORKSPACE_NOT_FOUND", "Research workspace was not found.", 404)
        record = json.loads(path.read_text(encoding="utf-8"))
        record["imports"] = self.list_imports(workspace_id)["imports"]
        return record

    def create_workspace(self, payload: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        if not isinstance(payload, dict):
            raise _error("INVALID_REQUEST", "Workspace request must be an object.")
        mode = _require_text(payload.get("mode"), "Mode", 64)
        if mode not in MODES:
            raise _error("INVALID_REQUEST", "Choose Channel Continuation or Market Discovery.")
        if payload.get("confirmation") != WORKSPACE_CONFIRMATION:
            raise _error("CONFIRMATION_REQUIRED", f"Type {WORKSPACE_CONFIRMATION} to generate the workspace.")
        title = _require_text(payload.get("title"), "Workspace title", 160)
        selected_dataset_ids = _normalized_list(payload.get("selected_dataset_ids"), "Selected datasets", required=True)
        selected_public_sources = _normalized_list(payload.get("selected_public_sources", []), "Selected public sources")
        target = payload.get("target_owned_channel")
        if mode == "CHANNEL_CONTINUATION":
            if not isinstance(target, dict):
                raise _error("INVALID_REQUEST", "Channel Continuation requires an owned channel.")
            target = {
                "label": _require_text(target.get("label"), "Channel label", 160),
                "channel_id": _require_text(target.get("channel_id"), "Channel ID", 128),
            }
        elif target not in (None, {}):
            raise _error("INVALID_REQUEST", "Market Discovery does not accept an owned-channel target.")
        else:
            target = None
        selected_export_id = str(payload.get("selected_combined_export_id") or self.accepted_export_id)
        source = self._validate_source_pack(selected_export_id)
        selected_public_sources, source_label_corrections = self._correct_public_source_labels(
            selected_public_sources, source
        )
        refresh_lineage = payload.get("refresh_lineage") or {}
        if not isinstance(refresh_lineage, dict):
            raise _error("INVALID_REQUEST", "Refresh lineage must be an object.")
        if source_label_corrections or payload.get("correction_reason"):
            refresh_lineage = dict(refresh_lineage)
            refresh_lineage["correction_reason"] = str(
                payload.get("correction_reason") or "NON_ASCII_SOURCE_LABEL_ENCODING_FIX"
            )
            if source_label_corrections:
                refresh_lineage["source_label_corrections"] = source_label_corrections
        available = {item.get("dataset_id") for item in source["selected_datasets"]}
        if not set(selected_dataset_ids).issubset(available):
            raise _error("INVALID_REQUEST", "A selected dataset is not present in the accepted export.")
        domains = {item["dataset_id"]: item.get("domain") for item in source["selected_datasets"]}
        if mode == "CHANNEL_CONTINUATION" and "OWNED_CHANNEL" not in {domains[item] for item in selected_dataset_ids}:
            raise _error("INVALID_REQUEST", "Channel Continuation requires an owned-channel dataset.")
        if mode == "MARKET_DISCOVERY" and "PUBLIC_RESEARCH" not in {domains[item] for item in selected_dataset_ids}:
            raise _error("INVALID_REQUEST", "Market Discovery requires a public Research dataset.")

        identity = {
            "mode": mode,
            "title": title,
            "selected_combined_export_id": source["export_id"],
            "selected_dataset_ids": selected_dataset_ids,
            "target_owned_channel": target,
            "selected_public_sources": selected_public_sources,
            "refresh_lineage": refresh_lineage,
        }
        workspace_id = "research_workspace:" + _sha256_bytes(_canonical_bytes(identity))[:20]
        workspace_dir = self._workspace_dir(workspace_id)
        existing = workspace_dir / "workspace.json"
        if existing.is_file():
            return self.get_workspace(workspace_id), False

        created_at = _now()
        manifest = {
            "schema_name": SCHEMA_NAME,
            "schema_version": SCHEMA_VERSION,
            "workspace_id": workspace_id,
            "mode": mode,
            "title": title,
            "created_at": created_at,
            "updated_at": created_at,
            "selected_combined_export_id": source["export_id"],
            "selected_dataset_ids": selected_dataset_ids,
            "target_owned_channel": target,
            "selected_public_sources": selected_public_sources,
            "dataset_purpose_context": _dataset_purpose_context(source, selected_dataset_ids),
            "refresh_lineage": refresh_lineage,
            "source_manifest_checksums": {
                "combined_export_zip_sha256": source["zip_sha256"],
                "combined_export_manifest_sha256": source["manifest_sha256"],
                **{
                    item["dataset_id"]: item["source_manifest_sha256"]
                    for item in source["source_packs"]
                    if item.get("dataset_id") in selected_dataset_ids
                },
            },
            "workspace_status": "READY",
            "external_analysis_import_count": 0,
            "owner_review_status": "NOT_STARTED",
            "no_analysis_declaration": {
                "analysis_performed": False,
                "embedded_ai": False,
                "external_model_called": False,
                "recommendations_generated": False,
                "automatic_approval": False,
            },
            "pack_sha256": "0" * 64,
        }
        Draft202012Validator(WORKSPACE_SCHEMA).validate(manifest)
        with zipfile.ZipFile(source["_source_pack_path"]) as source_archive:
            files = {
                f"input/{name}": source_archive.read(name)
                for name in source_archive.namelist()
            }
        files.update(_templates())
        files.update({
            "README.md": (
                f"# {title}\n\nMode: {mode}\n\nThis pack prepares a manual external ChatGPT review. "
                "It performs no analysis and grants no evidence or approval authority.\n"
            ).encode("utf-8"),
            "MODE_GUIDE.md": _guide(mode).encode("utf-8"),
            "CHATGPT_TASK.md": _task(mode).encode("utf-8"),
            "SOURCE_BOUNDARIES.md": _guide(mode).encode("utf-8"),
        })
        files["workspace_manifest.json"] = _canonical_bytes(manifest) + b"\n"
        checksum_text = "\n".join(
            f"{_sha256_bytes(files[name])}  {name}" for name in sorted(files)
        ) + "\n"
        files["checksums.sha256"] = checksum_text.encode("utf-8")
        pack_bytes = _zip_bytes(files)
        manifest["pack_sha256"] = _sha256_bytes(pack_bytes)
        files["workspace_manifest.json"] = _canonical_bytes(manifest) + b"\n"
        checksum_text = "\n".join(
            f"{_sha256_bytes(files[name])}  {name}"
            for name in sorted(files)
            if name != "checksums.sha256"
        ) + "\n"
        files["checksums.sha256"] = checksum_text.encode("utf-8")
        pack_bytes = _zip_bytes(files)
        manifest["pack_sha256"] = _sha256_bytes(pack_bytes)
        # The pack hash is authoritative in the external record; the embedded
        # manifest intentionally describes source lineage and owner boundaries.
        Draft202012Validator(WORKSPACE_SCHEMA).validate(manifest)

        workspace_dir.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".workspace.", dir=workspace_dir.parent))
        try:
            (staging / "research_workspace_pack.zip").write_bytes(pack_bytes)
            _atomic_json(staging / "workspace.json", manifest)
            os.replace(staging, workspace_dir)
        finally:
            if staging.exists():
                shutil.rmtree(staging)

        mode_folder = "channel-continuation" if mode == "CHANNEL_CONTINUATION" else "market-discovery"
        output = self.output_root / mode_folder
        output.mkdir(parents=True, exist_ok=True)
        temp_zip = output / ".research_workspace_pack.zip.tmp"
        temp_zip.write_bytes(pack_bytes)
        os.replace(temp_zip, output / "research_workspace_pack.zip")
        _atomic_json(output / "workspace_manifest.json", manifest)
        summary = (
            f"Workspace: {title}\nMode: {mode}\nStatus: READY\n"
            f"Combined export: {source['export_id']}\nDatasets: {', '.join(selected_dataset_ids)}\n"
            f"Pack SHA-256: {manifest['pack_sha256']}\nAnalysis performed: NO\n"
            "External analysis authority: UNVERIFIED / PENDING\n"
        )
        temp_summary = output / ".WORKSPACE_SUMMARY.txt.tmp"
        temp_summary.write_text(summary, encoding="utf-8")
        os.replace(temp_summary, output / "WORKSPACE_SUMMARY.txt")
        return self.get_workspace(workspace_id), True

    def create_market_discovery_workspace(
        self, payload: dict[str, Any]
    ) -> tuple[dict[str, Any], bool]:
        """Create an immutable Research Modes revision from a Research-owned market pack."""
        if payload.get("confirmation") != WORKSPACE_CONFIRMATION:
            raise _error(
                "CONFIRMATION_REQUIRED",
                f"Type {WORKSPACE_CONFIRMATION} to generate the workspace.",
            )
        title = _require_text(payload.get("title"), "Workspace title", 160)
        pack_id = _require_text(
            payload.get("market_discovery_pack_id"),
            "Market Discovery Pack",
            160,
        )
        if not re.fullmatch(r"market_discovery_pack:[a-f0-9]{20}", pack_id):
            raise _error("INVALID_REQUEST", "Market Discovery Pack identity is invalid.")
        pack_path = Path(payload.get("market_discovery_pack_path") or "").resolve()
        expected_pack_root = (self.root / "public_research_data" / "market_discovery_packs").resolve()
        try:
            pack_path.relative_to(expected_pack_root)
        except ValueError as exc:
            raise _error("SOURCE_PACK_INVALID", "Market Discovery Pack path is outside Research runtime.") from exc
        if not pack_path.is_file():
            raise _error("SOURCE_PACK_NOT_FOUND", "Market Discovery Pack was not found.", 409)
        pack_sha256 = _sha256_file(pack_path)
        if pack_sha256 != str(payload.get("market_discovery_pack_sha256") or ""):
            raise _error("SOURCE_PACK_INVALID", "Market Discovery Pack checksum does not match.", 409)
        try:
            with zipfile.ZipFile(pack_path) as archive:
                names = archive.namelist()
                for name in names:
                    _validate_member_name(name)
                if "manifest.json" not in names or "checksums.sha256" not in names:
                    raise _error("SOURCE_PACK_INVALID", "Market Discovery Pack is incomplete.", 409)
                pack_manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
                checksums = _parse_checksums(
                    archive.read("checksums.sha256").decode("utf-8")
                )
                for name, digest in checksums.items():
                    if name not in names or _sha256_bytes(archive.read(name)) != digest:
                        raise _error("SOURCE_PACK_INVALID", "Market Discovery Pack checksum validation failed.", 409)
        except (zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise _error("SOURCE_PACK_INVALID", "Market Discovery Pack is malformed.", 409) from exc
        if (
            pack_manifest.get("schema_name") != "market_discovery_pack"
            or pack_manifest.get("schema_version") != "1.0.0"
            or pack_manifest.get("market_discovery_pack_id") != pack_id
            or pack_manifest.get("status") != "COMPLETE"
        ):
            raise _error("SOURCE_PACK_INVALID", "Market Discovery Pack identity is not accepted.", 409)
        selected_dataset_ids = _normalized_list(
            payload.get("selected_dataset_ids"),
            "Selected datasets",
            required=True,
        )
        if set(selected_dataset_ids) != set(pack_manifest.get("selected_dataset_ids") or []):
            raise _error("INVALID_REQUEST", "Workspace datasets must match the Market Discovery Pack.")
        selected_public_sources = _normalized_list(
            payload.get("selected_public_sources") or [],
            "Selected public sources",
        )
        market_context = payload.get("market_context")
        if not isinstance(market_context, dict):
            raise _error("INVALID_REQUEST", "Market discovery context is required.")
        identity = {
            "mode": "MARKET_DISCOVERY",
            "title": title,
            "market_discovery_pack_id": pack_id,
            "selected_dataset_ids": selected_dataset_ids,
            "selected_public_sources": selected_public_sources,
            "market_context": market_context,
        }
        workspace_id = "research_workspace:" + _sha256_bytes(_canonical_bytes(identity))[:20]
        workspace_dir = self._workspace_dir(workspace_id)
        if (workspace_dir / "workspace.json").is_file():
            return self.get_workspace(workspace_id), False
        created_at = _now()
        manifest = {
            "schema_name": SCHEMA_NAME,
            "schema_version": SCHEMA_VERSION,
            "workspace_id": workspace_id,
            "mode": "MARKET_DISCOVERY",
            "title": title,
            "created_at": created_at,
            "updated_at": created_at,
            "selected_combined_export_id": pack_id,
            "selected_dataset_ids": selected_dataset_ids,
            "target_owned_channel": None,
            "selected_public_sources": selected_public_sources,
            "dataset_purpose_context": {
                "schema_name": "research_modes_dataset_purpose_context",
                "schema_version": "1.0.0",
                "contexts": {
                    dataset_id: {
                        "provenance_status": "MARKET_DISCOVERY_PLAN_BACKED",
                        "research_objective": str(market_context.get("objective") or ""),
                        "research_questions": list(market_context.get("research_questions") or []),
                        "intended_use": ["MARKET_DISCOVERY_WORKSPACE"],
                    }
                    for dataset_id in selected_dataset_ids
                },
                "automatic_workspace_creation": False,
            },
            "source_manifest_checksums": {
                "market_discovery_pack_sha256": pack_sha256,
                **{
                    str(item.get("dataset_id")): str(item.get("source_manifest_sha256") or "")
                    for item in pack_manifest.get("source_packs") or []
                    if item.get("dataset_id") in selected_dataset_ids
                },
            },
            "refresh_lineage": {
                "workflow_type": "MARKET_DISCOVERY",
                "market_discovery_pack_id": pack_id,
                **market_context,
            },
            "workspace_status": "READY",
            "external_analysis_import_count": 0,
            "owner_review_status": "NOT_STARTED",
            "no_analysis_declaration": {
                "analysis_performed": False,
                "embedded_ai": False,
                "external_model_called": False,
                "recommendations_generated": False,
                "automatic_approval": False,
            },
            "pack_sha256": "0" * 64,
        }
        Draft202012Validator(WORKSPACE_SCHEMA).validate(manifest)
        with zipfile.ZipFile(pack_path) as source_archive:
            files = {
                f"input/{name}": source_archive.read(name)
                for name in source_archive.namelist()
            }
        files.update(_templates())
        files.update(
            {
                "README.md": (
                    f"# {title}\n\n"
                    "Workspace nay chua snapshot tim kiem, quyet dinh chon nguon "
                    "va du lieu cong khai da thu. Khong co phan tich tu dong.\n"
                ).encode("utf-8"),
                "MODE_GUIDE.md": _guide("MARKET_DISCOVERY").encode("utf-8"),
                "CHATGPT_TASK.md": _task("MARKET_DISCOVERY").encode("utf-8"),
                "SOURCE_BOUNDARIES.md": _guide("MARKET_DISCOVERY").encode("utf-8"),
            }
        )
        files["workspace_manifest.json"] = _canonical_bytes(manifest) + b"\n"
        files["checksums.sha256"] = (
            "\n".join(
                f"{_sha256_bytes(files[name])}  {name}"
                for name in sorted(files)
            )
            + "\n"
        ).encode("utf-8")
        pack_bytes = _zip_bytes(files)
        manifest["pack_sha256"] = _sha256_bytes(pack_bytes)
        files["workspace_manifest.json"] = _canonical_bytes(manifest) + b"\n"
        files["checksums.sha256"] = (
            "\n".join(
                f"{_sha256_bytes(files[name])}  {name}"
                for name in sorted(files)
                if name != "checksums.sha256"
            )
            + "\n"
        ).encode("utf-8")
        pack_bytes = _zip_bytes(files)
        manifest["pack_sha256"] = _sha256_bytes(pack_bytes)
        Draft202012Validator(WORKSPACE_SCHEMA).validate(manifest)
        workspace_dir.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".market-workspace.", dir=workspace_dir.parent))
        try:
            (staging / "research_workspace_pack.zip").write_bytes(pack_bytes)
            _atomic_json(staging / "workspace.json", manifest)
            os.replace(staging, workspace_dir)
        finally:
            if staging.exists():
                shutil.rmtree(staging)
        return self.get_workspace(workspace_id), True

    def mark_sent(self, workspace_id: str) -> dict[str, Any]:
        path = self._workspace_dir(workspace_id) / "workspace.json"
        record = self.get_workspace(workspace_id)
        record.pop("imports", None)
        if record["workspace_status"] == "READY":
            record["workspace_status"] = "SENT_EXTERNALLY"
            record["updated_at"] = _now()
            _atomic_json(path, record)
        return self.get_workspace(workspace_id)

    def download_pack(self, workspace_id: str) -> dict[str, Any]:
        path = self._workspace_dir(workspace_id) / "research_workspace_pack.zip"
        if not path.is_file():
            raise _error("WORKSPACE_NOT_FOUND", "Research workspace pack was not found.", 404)
        return {
            "__binary__": path.read_bytes(),
            "content_type": "application/zip",
            "filename": "research_workspace_pack.zip",
        }

    def _parse_text_sections(self, text: str) -> dict[str, list[str]]:
        aliases = {
            key.replace("_", " "): key for key in ALLOWED_SECTIONS
        }
        sections = {key: [] for key in ALLOWED_SECTIONS}
        current = "unresolved_questions"
        buffer: list[str] = []

        def flush() -> None:
            value = "\n".join(buffer).strip().lstrip("- ").strip()
            if value:
                sections[current].append(value[:4000])
            buffer.clear()

        for line in text.splitlines():
            heading = re.sub(r"^#+\s*", "", line).strip().lower().replace("-", " ")
            heading = re.sub(r"\s+", " ", heading)
            if heading in aliases:
                flush()
                current = aliases[heading]
            elif re.match(r"^\s*[-*]\s+", line):
                flush()
                buffer.append(re.sub(r"^\s*[-*]\s+", "", line))
                flush()
            else:
                buffer.append(line)
        flush()
        return {key: values for key, values in sections.items() if values}

    def import_analysis(self, workspace_id: str, payload: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        workspace = self.get_workspace(workspace_id)
        filename = _require_text(payload.get("filename"), "Filename", 160)
        if filename != Path(filename).name or "/" in filename or "\\" in filename or ".." in filename:
            raise _error("IMPORT_REJECTED", "The import filename is unsafe.")
        extension = Path(filename).suffix.lower()
        if extension not in {".md", ".txt", ".json"}:
            raise _error("IMPORT_REJECTED", "Only UTF-8 Markdown, text, or strict JSON is accepted.")
        encoded = payload.get("content_base64")
        if not isinstance(encoded, str):
            raise _error("IMPORT_REJECTED", "Import content is required.")
        try:
            raw = base64.b64decode(encoded, validate=True)
        except Exception as exc:
            raise _error("IMPORT_REJECTED", "Import content is malformed.") from exc
        if not raw or len(raw) > MAX_IMPORT_BYTES or b"\x00" in raw or raw.startswith((b"PK\x03\x04", b"MZ")):
            raise _error("IMPORT_REJECTED", "Import content is empty, binary, archived, executable, or oversized.")
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise _error("IMPORT_REJECTED", "Import content must be valid UTF-8.") from exc
        lowered = text.casefold()
        if re.search(r"<\s*/?\s*[a-z][^>]*>", lowered) or "<!doctype" in lowered:
            raise _error("IMPORT_REJECTED", "HTML and script payloads are not accepted.")
        if extension == ".json":
            try:
                parsed_json = json.loads(text)
                Draft202012Validator(STRICT_JSON_IMPORT_SCHEMA).validate(parsed_json)
            except Exception as exc:
                raise _error("IMPORT_REJECTED", "JSON import does not match the strict template.") from exc
            sections = {
                key: [item.strip() for item in values if item.strip()]
                for key, values in parsed_json["sections"].items()
                if values
            }
        else:
            sections = self._parse_text_sections(text)
        digest = _sha256_bytes(raw)
        analysis_id = "external_analysis:" + _sha256_bytes(
            _canonical_bytes({"workspace_id": workspace_id, "sha256": digest})
        )[:20]
        analysis_dir = self._analysis_dir(workspace_id, analysis_id)
        if (analysis_dir / "analysis.json").is_file():
            return self.get_analysis(workspace_id, analysis_id), False
        imported_at = _now()
        items = []
        for section in ALLOWED_SECTIONS:
            for value in sections.get(section, []):
                items.append({
                    "item_id": "analysis_item:" + _sha256_bytes(
                        _canonical_bytes({"section": section, "content": value})
                    )[:16],
                    "section": section,
                    "content": value,
                    "disposition": None,
                    "reviewed_at": None,
                })
        record = {
            "schema_name": ANALYSIS_SCHEMA_NAME,
            "schema_version": ANALYSIS_SCHEMA_VERSION,
            "analysis_id": analysis_id,
            "workspace_id": workspace_id,
            "original_filename": filename,
            "content_sha256": digest,
            "imported_at": imported_at,
            "model_session_label": (
                _require_text(payload["model_session_label"], "Model/session label", 160)
                if isinstance(payload.get("model_session_label"), str)
                and payload["model_session_label"].strip()
                else None
            ),
            "source_export_ids": [workspace["selected_combined_export_id"]],
            "source_dataset_ids": workspace["selected_dataset_ids"],
            "parsing_result": {"format": extension.lstrip("."), "item_count": len(items), "sections": sections},
            "items": items,
            "artifact_class": "EXTERNAL_ANALYSIS",
            "verification": "UNVERIFIED",
            "approval": "PENDING",
            "owner_review_status": "PENDING",
            "draft_research_intake_id": None,
        }
        analysis_dir.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".import.", dir=analysis_dir.parent))
        try:
            (staging / f"original{extension}").write_bytes(raw)
            _atomic_json(staging / "analysis.json", record)
            os.replace(staging, analysis_dir)
        finally:
            if staging.exists():
                shutil.rmtree(staging)
        workspace_path = self._workspace_dir(workspace_id) / "workspace.json"
        workspace.pop("imports", None)
        workspace["workspace_status"] = "RESPONSE_IMPORTED"
        workspace["external_analysis_import_count"] += 1
        workspace["owner_review_status"] = "PENDING"
        workspace["updated_at"] = imported_at
        _atomic_json(workspace_path, workspace)
        return self.get_analysis(workspace_id, analysis_id), True

    def list_imports(self, workspace_id: str) -> dict[str, Any]:
        items = []
        root = self._workspace_dir(workspace_id) / "imports"
        if root.is_dir():
            for path in sorted(root.glob("*/analysis.json")):
                items.append(json.loads(path.read_text(encoding="utf-8")))
        return {"imports": sorted(items, key=lambda item: item["imported_at"], reverse=True)}

    def get_analysis(self, workspace_id: str, analysis_id: str) -> dict[str, Any]:
        path = self._analysis_dir(workspace_id, analysis_id) / "analysis.json"
        if not path.is_file():
            raise _error("ANALYSIS_NOT_FOUND", "External analysis was not found.", 404)
        return json.loads(path.read_text(encoding="utf-8"))

    def download_original_analysis(self, workspace_id: str, analysis_id: str) -> dict[str, Any]:
        analysis = self.get_analysis(workspace_id, analysis_id)
        analysis_dir = self._analysis_dir(workspace_id, analysis_id)
        original_files = sorted(analysis_dir.glob("original.*"))
        if not original_files:
            raise _error("ANALYSIS_NOT_FOUND", "External analysis original file was not found.", 404)
        original_path = original_files[0]
        suffix = original_path.suffix.lower()
        content_type = {
            ".md": "text/markdown; charset=utf-8",
            ".txt": "text/plain; charset=utf-8",
            ".json": "application/json; charset=utf-8",
        }.get(suffix, mimetypes.guess_type(original_path.name)[0] or "application/octet-stream")
        return {
            "body_bytes": original_path.read_bytes(),
            "content_type": content_type,
            "filename": analysis.get("original_filename", original_path.name),
        }

    def review_item(self, workspace_id: str, analysis_id: str, item_id: str, disposition: str) -> dict[str, Any]:
        if disposition not in DISPOSITIONS:
            raise _error("INVALID_REQUEST", "Choose a supported review disposition.")
        record = self.get_analysis(workspace_id, analysis_id)
        matched = False
        for item in record["items"]:
            if item["item_id"] == item_id:
                item["disposition"] = disposition
                item["reviewed_at"] = _now()
                matched = True
                break
        if not matched:
            raise _error("ANALYSIS_ITEM_NOT_FOUND", "External analysis item was not found.", 404)
        record["owner_review_status"] = "IN_REVIEW"
        _atomic_json(self._analysis_dir(workspace_id, analysis_id) / "analysis.json", record)
        workspace_path = self._workspace_dir(workspace_id) / "workspace.json"
        workspace = self.get_workspace(workspace_id)
        workspace.pop("imports", None)
        workspace["owner_review_status"] = "IN_REVIEW"
        workspace["updated_at"] = _now()
        _atomic_json(workspace_path, workspace)
        return record

    def prepare_draft_intake(self, workspace_id: str, analysis_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if payload.get("confirmation") != INTAKE_CONFIRMATION:
            raise _error("CONFIRMATION_REQUIRED", f"Type {INTAKE_CONFIRMATION} to prepare a draft intake.")
        analysis = self.get_analysis(workspace_id, analysis_id)
        selected = [
            item for item in analysis["items"]
            if item["disposition"] == "READY_FOR_MANUAL_RESEARCH_INTAKE"
        ]
        if not selected:
            raise _error("INVALID_REQUEST", "Mark at least one item ready for manual research intake.")
        intake_id = "draft_research_intake:" + _sha256_bytes(
            _canonical_bytes({"workspace_id": workspace_id, "analysis_id": analysis_id, "items": [x["item_id"] for x in selected]})
        )[:20]
        intake = {
            "schema_name": "draft_research_intake",
            "schema_version": "1.0.0",
            "intake_id": intake_id,
            "created_at": _now(),
            "workspace_id": workspace_id,
            "analysis_id": analysis_id,
            "source_export_ids": analysis["source_export_ids"],
            "source_dataset_ids": analysis["source_dataset_ids"],
            "artifact_class": "EXTERNAL_ANALYSIS",
            "verification": "UNVERIFIED",
            "approval": "PENDING",
            "target_manual_boundary": "owner-research-brief-input/1.0.0",
            "automatic_submission": False,
            "items": selected,
        }
        path = self._workspace_dir(workspace_id) / "draft_intakes" / f"{_safe_component(intake_id)}.json"
        if not path.is_file():
            _atomic_json(path, intake)
        analysis["draft_research_intake_id"] = intake_id
        _atomic_json(self._analysis_dir(workspace_id, analysis_id) / "analysis.json", analysis)
        return intake

from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping

from jsonschema import Draft202012Validator

from ..shared.identity.ids import deterministic_id, generated_run_id
from ..shared.storage.atomic import atomic_write_json
from ..shared.validation.policies import validate_no_secret_fields
from .service import PUBLIC_API, PublicDataError, _BoundedClient, iso, normalize_channel_reference


SCHEMA_NAME = "public_research_plan"
SCHEMA_VERSION = "1.0.0"
ANNOTATION_SCHEMA_NAME = "public_dataset_owner_purpose_annotation"
ANNOTATION_SCHEMA_VERSION = "1.0.0"
CONFIRMATION_PHRASE = "XAC_NHAN_KE_HOACH_VA_THU_DU_LIEU"
PLAN_STATUSES = {
    "DRAFT",
    "READY_FOR_REVIEW",
    "CONFIRMED",
    "COLLECTING",
    "PARTIAL",
    "COMPLETED",
    "CANCELLED",
    "BLOCKED",
}
OBJECTIVE_TYPES = {
    "CHANNEL_CONTINUATION",
    "MARKET_DISCOVERY",
    "HISTORICAL_TOPIC_RESEARCH",
    "PACKAGING_COMPARISON",
    "CUSTOM",
}
SOURCE_ROLES = {
    "TARGET_CHANNEL",
    "COMPARISON_CHANNEL",
    "PACKAGING_REFERENCE",
    "MARKET_REFERENCE",
    "TOPIC_REFERENCE",
    "DIRECT_VIDEO_REFERENCE",
    "OWNER_SPECIFIED_OTHER",
}
INTENDED_USES = {
    "CHANNEL_CONTINUATION_WORKSPACE",
    "MARKET_DISCOVERY_WORKSPACE",
    "STUDIO_COMBINED_CHATGPT_EXPORT",
    "INDEPENDENT_SOURCE_RESEARCH_PLAN",
    "MANUAL_RESEARCH_WORKFLOW_INPUT",
    "SNAPSHOT_FOR_TRACKING_ONLY",
    "OTHER",
}
REQUESTED_PUBLIC_DATA_CATEGORIES = {
    "CHANNEL_PUBLIC_METADATA",
    "VIDEO_PUBLIC_METADATA",
    "SEARCH_SNAPSHOT",
}
EXCLUDED_CATEGORIES = {
    "CTR",
    "IMPRESSIONS",
    "RETENTION",
    "WATCH_TIME",
    "TRAFFIC_SOURCES",
    "SUBSCRIBER_ANALYTICS",
    "PRIVATE_COMPETITOR_METRICS",
    "TRANSCRIPTS",
    "CAPTIONS",
    "COMMENTS_CONTENT",
    "VIDEO",
    "AUDIO",
    "DOWNLOADED_THUMBNAILS",
}
GENERIC_OBJECTIVES = {
    "test",
    "niche",
    "market",
    "research",
    "collect data",
    "data",
    "collect",
    "nghien cuu",
    "thu du lieu",
}
DEFAULT_EXCLUDED_CATEGORIES = sorted(EXCLUDED_CATEGORIES)

PLAN_SCHEMA = {
    "type": "object",
    "required": [
        "schema_name",
        "schema_version",
        "plan_id",
        "revision",
        "title",
        "objective_type",
        "objective_statement",
        "research_questions",
        "target",
        "source_selection_strategy",
        "owner_supplied_public_inputs",
        "selected_sources",
        "candidate_source_snapshot_ids",
        "requested_public_data_categories",
        "explicitly_excluded_categories",
        "collection_scope",
        "request_budget",
        "expected_candidate_boundary",
        "threshold_rule",
        "intended_downstream_use",
        "owner_confirmation",
        "status",
        "created_at",
        "updated_at",
        "confirmed_at",
        "associated_collection_jobs",
        "resulting_datasets",
        "no_analysis_declaration",
    ],
    "additionalProperties": False,
    "properties": {
        "schema_name": {"const": SCHEMA_NAME},
        "schema_version": {"const": SCHEMA_VERSION},
        "plan_id": {"type": "string", "pattern": "^public_research_plan:[a-f0-9]{20}$"},
        "revision": {"type": "integer", "minimum": 1},
        "title": {"type": "string", "minLength": 1, "maxLength": 160},
        "objective_type": {"enum": sorted(OBJECTIVE_TYPES)},
        "objective_statement": {"type": "string", "minLength": 12, "maxLength": 1000},
        "research_questions": {"type": "array", "minItems": 1, "items": {"type": "string", "minLength": 8, "maxLength": 500}},
        "target": {"type": ["object", "null"]},
        "source_selection_strategy": {"type": "string", "minLength": 1, "maxLength": 80},
        "owner_supplied_public_inputs": {"type": "array", "items": {"type": "object"}},
        "selected_sources": {"type": "array", "items": {"type": "object"}},
        "candidate_source_snapshot_ids": {"type": "array", "items": {"type": "string"}},
        "requested_public_data_categories": {"type": "array", "minItems": 1, "items": {"enum": sorted(REQUESTED_PUBLIC_DATA_CATEGORIES)}},
        "explicitly_excluded_categories": {"type": "array", "items": {"enum": sorted(EXCLUDED_CATEGORIES)}},
        "collection_scope": {"type": "object"},
        "request_budget": {"type": "integer", "minimum": 1, "maximum": 100},
        "expected_candidate_boundary": {"type": "string", "minLength": 1},
        "threshold_rule": {"type": ["object", "null"]},
        "intended_downstream_use": {"type": "array", "minItems": 1, "items": {"enum": sorted(INTENDED_USES)}},
        "owner_confirmation": {"type": "object"},
        "status": {"enum": sorted(PLAN_STATUSES)},
        "created_at": {"type": "string"},
        "updated_at": {"type": "string"},
        "confirmed_at": {"type": ["string", "null"]},
        "associated_collection_jobs": {"type": "array", "items": {"type": "string"}},
        "resulting_datasets": {"type": "array", "items": {"type": "string"}},
        "no_analysis_declaration": {"type": "object"},
        "workflow_type": {"enum": ["MARKET_DISCOVERY"]},
        "market_discovery": {"type": "object"},
        "previous_revision": {
            "anyOf": [
                {"type": "null"},
                {
                    "type": "object",
                    "required": ["plan_id", "revision"],
                    "additionalProperties": False,
                    "properties": {
                        "plan_id": {"type": "string"},
                        "revision": {"type": "integer", "minimum": 1},
                    },
                },
            ]
        },
    },
}


def default_data_categories(objective_type: str) -> dict[str, Any]:
    requested = ["CHANNEL_PUBLIC_METADATA", "VIDEO_PUBLIC_METADATA"]
    if objective_type in {"MARKET_DISCOVERY", "HISTORICAL_TOPIC_RESEARCH", "CUSTOM"}:
        requested.append("SEARCH_SNAPSHOT")
    return {
        "suggestion_label": "Cau hinh goi y theo loai nghien cuu",
        "requested_public_data_categories": requested,
        "explicitly_excluded_categories": DEFAULT_EXCLUDED_CATEGORIES,
        "explanation": "Deterministic template only. This is not an analytical recommendation.",
    }


def _safe_component(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value)


def _text(value: Any, field: str, limit: int, *, minimum: int = 1) -> str:
    if not isinstance(value, str):
        raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", f"{field} must be text.")
    value = value.strip()
    if len(value) < minimum or len(value) > limit or "\x00" in value:
        raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", f"{field} is not owner-readable.")
    if re.search(r"(^|[\\/])[A-Za-z]:[\\/]", value) or re.search(r"[A-Za-z]:\\", value):
        raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", f"{field} cannot contain local paths.")
    return value


def _objective(value: Any) -> str:
    if not isinstance(value, str):
        raise PublicDataError("PUBLIC_DATA_INPUT_INVALID", "Research objective must be text.")
    candidate = value.strip()
    compact = re.sub(r"\s+", " ", candidate).casefold()
    if compact in GENERIC_OBJECTIVES:
        raise PublicDataError(
            "PUBLIC_RESEARCH_PLAN_GENERIC_OBJECTIVE",
            "Hay viet muc tieu cu the hon, vi du: Tim huong video tiep theo cho Mist of Ages.",
        )
    text = _text(candidate, "Research objective", 1000, minimum=12)
    compact = re.sub(r"\s+", " ", text).casefold()
    if compact in GENERIC_OBJECTIVES:
        raise PublicDataError(
            "PUBLIC_RESEARCH_PLAN_GENERIC_OBJECTIVE",
            "Hay viet muc tieu cu the hon, vi du: Tim huong video tiep theo cho Mist of Ages.",
        )
    return text


def _string_list(value: Any, field: str, *, required: bool = True, limit: int = 500) -> list[str]:
    if not isinstance(value, list):
        raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", f"{field} must be a list.")
    items = [_text(item, field, limit, minimum=1) for item in value if str(item or "").strip()]
    if required and not items:
        raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", f"{field} is required.")
    return list(dict.fromkeys(items))


def _enum_list(value: Any, field: str, allowed: set[str], *, required: bool = True) -> list[str]:
    items = _string_list(value, field, required=required, limit=120)
    invalid = [item for item in items if item not in allowed]
    if invalid:
        raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", f"{field} contains an unsupported value.")
    return items


def _scope(payload: Mapping[str, Any]) -> dict[str, Any]:
    requested = payload.get("collection_scope") if isinstance(payload.get("collection_scope"), Mapping) else {}
    raw_source_ids = requested.get("source_ids") or payload.get("source_ids") or []
    source_ids = _string_list(raw_source_ids, "Collection sources", required=False, limit=160)
    source_id = _text(
        requested.get("source_id") or payload.get("source_id") or (source_ids[0] if source_ids else ""),
        "Collection source",
        160,
    )
    if source_id not in source_ids:
        source_ids.insert(0, source_id)
    def bounded_int(key: str, default: int, maximum: int) -> int:
        try:
            value = int(requested.get(key, payload.get(key, default)) or default)
        except (TypeError, ValueError) as exc:
            raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", f"{key} must be a whole number.") from exc
        if not 1 <= value <= maximum:
            raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", f"{key} is outside the supported range.")
        return value
    request_budget = bounded_int("request_budget", 20, 100)
    max_pages = bounded_int("max_pages", 5, 50)
    max_results = bounded_int("max_results", 50, 50)
    threshold = requested.get("threshold_rule") or payload.get("threshold_rule") or {
        "field": "public_viewCount",
        "operator": ">",
        "value": 1000,
        "explanation": "Exactly 1000 is excluded. Missing or hidden is unavailable, not zero.",
    }
    return {
        "source_id": source_id,
        "source_ids": source_ids,
        "latest_video_limit": max_results,
        "max_pages": max_pages,
        "max_results": max_results,
        "request_budget": request_budget,
        "playlist_collection": bool(requested.get("playlist_collection", True)),
        "threshold_rule": threshold,
    }


def _validate_source(source: Mapping[str, Any], questions: list[str]) -> dict[str, Any]:
    role = _text(source.get("source_role"), "Source role", 80)
    if role not in SOURCE_ROLES:
        raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", "Choose a supported source role.")
    rationale = _text(source.get("rationale"), "Source rationale", 500, minimum=6)
    supports = _string_list(source.get("supports_questions", []), "Supported questions", required=True, limit=500)
    if not set(supports).issubset(set(questions)):
        raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", "Each source must support a listed research question.")
    identity = _text(source.get("source_identity") or source.get("source_id") or "", "Source identity", 240)
    return {
        "source_id": _text(source.get("source_id") or identity, "Source ID", 160),
        "source_identity": identity,
        "source_label": _text(source.get("source_label") or source.get("label") or identity, "Source label", 160),
        "source_mode": _text(source.get("source_mode") or "CHANNEL_SOURCE", "Source mode", 80),
        "source_origin": _text(source.get("source_origin") or "Owner supplied", "Source origin", 120),
        "source_role": role,
        "owner_rationale": rationale,
        "supports_questions": supports,
    }


def _owner_supplied_inputs(value: Any) -> list[dict[str, Any]]:
    if value in (None, ""):
        return []
    if not isinstance(value, list):
        raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", "Owner supplied sources must be a list.")
    items: list[dict[str, Any]] = []
    for index, item in enumerate(value, start=1):
        if not isinstance(item, Mapping):
            raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", "Owner supplied source entry is invalid.")
        raw_input = _text(item.get("raw_input") or item.get("input") or "", "Owner supplied source", 500, minimum=2)
        detected_type = _text(item.get("detected_type") or "UNKNOWN_PUBLIC_YOUTUBE_REFERENCE", "Detected source type", 80)
        normalized = _text(item.get("locally_normalized_identity") or raw_input, "Local source identity", 500, minimum=2)
        status = _text(item.get("local_validation_status") or "LOCAL_PREVIEW", "Local validation status", 80)
        items.append({
            "input_index": index,
            "raw_input": raw_input,
            "detected_type": detected_type,
            "locally_normalized_identity": normalized,
            "local_validation_status": status,
            "api_called": False,
            "job_created": False,
            "dataset_created": False,
        })
    return items


class PublicResearchPlanService:
    def __init__(
        self,
        root: Path | str,
        *,
        clock: Callable[[], Any],
        source_lookup: Callable[[str], dict[str, Any] | None],
        dataset_lookup: Callable[[str], dict[str, Any]],
        job_lookup: Callable[[], list[dict[str, Any]]],
    ):
        self.root = Path(root).resolve()
        self.clock = clock
        self.source_lookup = source_lookup
        self.dataset_lookup = dataset_lookup
        self.job_lookup = job_lookup
        self.plan_root = self.root / "research_plans"
        self.snapshot_root = self.root / "candidate_source_snapshots"
        self.annotation_root = self.root / "dataset_purpose_annotations"

    def _now(self) -> str:
        return iso(self.clock())

    def _path(self, plan_id: str, revision: int) -> Path:
        if not re.fullmatch(r"public_research_plan:[a-f0-9]{20}", plan_id):
            raise PublicDataError("PUBLIC_RESEARCH_PLAN_NOT_FOUND", "Research Plan was not found.", 404)
        return self.plan_root / _safe_component(plan_id) / f"revision_{revision}.json"

    def _latest_path(self, plan_id: str) -> Path:
        folder = self.plan_root / _safe_component(plan_id)
        revisions = sorted(folder.glob("revision_*.json"))
        if not revisions:
            raise PublicDataError("PUBLIC_RESEARCH_PLAN_NOT_FOUND", "Research Plan was not found.", 404)
        return revisions[-1]

    def _write_new(self, record: dict[str, Any]) -> None:
        Draft202012Validator(PLAN_SCHEMA).validate(record)
        validate_no_secret_fields(record)
        path = self._path(record["plan_id"], record["revision"])
        if path.exists():
            raise PublicDataError("PUBLIC_RESEARCH_PLAN_COLLISION", "Research Plan revision already exists.", 409)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_dir = Path(tempfile.mkdtemp(prefix=".plan.", dir=str(path.parent)))
        try:
            atomic_write_json(temp_dir / path.name, record)
            shutil.move(str(temp_dir / path.name), str(path))
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def _read_path(self, path: Path) -> dict[str, Any]:
        record = json.loads(path.read_text(encoding="utf-8"))
        Draft202012Validator(PLAN_SCHEMA).validate(record)
        validate_no_secret_fields(record)
        return record

    def list_plans(self) -> list[dict[str, Any]]:
        if not self.plan_root.exists():
            return []
        values = []
        for folder in sorted(self.plan_root.iterdir()):
            if folder.is_dir():
                revisions = sorted(folder.glob("revision_*.json"))
                if revisions:
                    values.append(self._read_path(revisions[-1]))
        return sorted(values, key=lambda item: item["updated_at"], reverse=True)

    def get_plan(self, plan_id: str, revision: int | None = None) -> dict[str, Any]:
        path = self._path(plan_id, revision) if revision else self._latest_path(plan_id)
        return self._read_path(path)

    def create_or_update_draft(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        objective_type = _text(payload.get("objective_type") or "CUSTOM", "Objective type", 80)
        if objective_type not in OBJECTIVE_TYPES:
            raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", "Choose a supported objective template.")
        title = _text(payload.get("title") or payload.get("objective_statement") or "", "Plan title", 160)
        objective_statement = _objective(payload.get("objective_statement"))
        questions = _string_list(payload.get("research_questions"), "Research questions", required=True, limit=500)
        intended = _enum_list(payload.get("intended_downstream_use"), "Intended use", INTENDED_USES)
        strategy = _text(payload.get("source_selection_strategy") or "OWNER_SUPPLIED_LINKS", "Source strategy", 80)
        selected_sources = [_validate_source(item, questions) for item in payload.get("selected_sources") or []]
        if not selected_sources:
            raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", "At least one source with rationale is required.")
        categories = default_data_categories(objective_type)
        requested = _enum_list(
            payload.get("requested_public_data_categories") or categories["requested_public_data_categories"],
            "Requested public data",
            REQUESTED_PUBLIC_DATA_CATEGORIES,
        )
        excluded = _enum_list(
            payload.get("explicitly_excluded_categories") or DEFAULT_EXCLUDED_CATEGORIES,
            "Excluded data",
            EXCLUDED_CATEGORIES,
        )
        scope = _scope(payload)
        source_ids = {source["source_id"] for source in selected_sources}
        if not set(scope["source_ids"]).issubset(source_ids):
            raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", "Collection scope must use selected sources only.")
        now = self._now()
        plan_id = str(payload.get("plan_id") or "")
        revision = 1
        if plan_id:
            latest = self.get_plan(plan_id)
            if latest["status"] in {"CONFIRMED", "COLLECTING", "PARTIAL", "COMPLETED", "CANCELLED", "BLOCKED"}:
                revision = int(latest["revision"]) + 1
            elif latest["status"] in {"DRAFT", "READY_FOR_REVIEW"}:
                revision = int(latest["revision"])
                path = self._path(plan_id, revision)
                path.unlink(missing_ok=True)
            else:
                revision = int(latest["revision"]) + 1
        else:
            plan_id = "public_research_plan:" + deterministic_id("public_research_plan", title, objective_statement, now).split(":", 1)[1][:20]
        record = {
            "schema_name": SCHEMA_NAME,
            "schema_version": SCHEMA_VERSION,
            "plan_id": plan_id,
            "revision": revision,
            "title": title,
            "objective_type": objective_type,
            "objective_statement": objective_statement,
            "research_questions": questions,
            "target": payload.get("target") if isinstance(payload.get("target"), dict) else None,
            "source_selection_strategy": strategy,
            "owner_supplied_public_inputs": _owner_supplied_inputs(payload.get("owner_supplied_public_inputs")),
            "selected_sources": selected_sources,
            "candidate_source_snapshot_ids": _string_list(payload.get("candidate_source_snapshot_ids", []), "Candidate snapshots", required=False, limit=160),
            "requested_public_data_categories": requested,
            "explicitly_excluded_categories": excluded,
            "collection_scope": scope,
            "request_budget": scope["request_budget"],
            "expected_candidate_boundary": _text(payload.get("expected_candidate_boundary") or f"Up to {scope['max_results']} latest public results for the selected source.", "Expected boundary", 300),
            "threshold_rule": scope["threshold_rule"],
            "intended_downstream_use": intended,
            "owner_confirmation": {"confirmed": False, "phrase": None, "confirmed_by": None},
            "status": "DRAFT",
            "created_at": latest["created_at"] if plan_id and "latest" in locals() else now,
            "updated_at": now,
            "confirmed_at": None,
            "associated_collection_jobs": [],
            "resulting_datasets": [],
            "no_analysis_declaration": {
                "embedded_ai": False,
                "model_called": False,
                "automatic_recommendation": False,
                "automatic_workspace_creation": False,
                "automatic_research_brief": False,
                "automatic_production_package": False,
            },
        }
        self._write_new(record)
        return record

    def confirm_plan(self, plan_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        record = self.get_plan(plan_id)
        if record["status"] not in {"DRAFT", "READY_FOR_REVIEW"}:
            return record
        if not bool(payload.get("accepted")) and payload.get("confirmation") != CONFIRMATION_PHRASE:
            raise PublicDataError("PUBLIC_RESEARCH_PLAN_CONFIRMATION_REQUIRED", "Tick the confirmation box before starting collection.")
        now = self._now()
        record["status"] = "CONFIRMED"
        record["updated_at"] = now
        record["confirmed_at"] = now
        record["owner_confirmation"] = {
            "confirmed": True,
            "phrase": CONFIRMATION_PHRASE,
            "confirmed_by": "owner",
        }
        path = self._path(plan_id, record["revision"])
        atomic_write_json(path, record)
        return record

    def mark_collecting(self, plan_id: str, revision: int, job_id: str) -> dict[str, Any]:
        record = self.get_plan(plan_id, revision)
        record["status"] = "COLLECTING"
        record["updated_at"] = self._now()
        record["associated_collection_jobs"] = list(dict.fromkeys(record["associated_collection_jobs"] + [job_id]))
        atomic_write_json(self._path(plan_id, revision), record)
        return record

    def finalize_collection(self, plan_id: str, revision: int, job: Mapping[str, Any], dataset: Mapping[str, Any] | None) -> dict[str, Any]:
        record = self.get_plan(plan_id, revision)
        status = str(job.get("status") or "")
        record["status"] = "COMPLETED" if status == "COMPLETED" else "PARTIAL" if status == "PARTIAL" else "CANCELLED" if status == "CANCELLED" else "BLOCKED"
        record["updated_at"] = self._now()
        if job.get("job_id"):
            record["associated_collection_jobs"] = list(dict.fromkeys(record["associated_collection_jobs"] + [str(job["job_id"])]))
        manifest = dataset.get("manifest") if isinstance(dataset, Mapping) else None
        if isinstance(manifest, Mapping) and manifest.get("dataset_id"):
            record["resulting_datasets"] = list(dict.fromkeys(record["resulting_datasets"] + [str(manifest["dataset_id"])]))
        atomic_write_json(self._path(plan_id, revision), record)
        return record

    def require_confirmed_plan(self, plan_id: str, revision: int | None = None) -> dict[str, Any]:
        record = self.get_plan(plan_id, revision)
        if record["status"] != "CONFIRMED":
            raise PublicDataError("PUBLIC_COLLECTION_PLAN_REQUIRED", "Start from a confirmed Research Plan before collecting data.", 409)
        if record["owner_confirmation"].get("confirmed") is not True:
            raise PublicDataError("PUBLIC_COLLECTION_PLAN_REQUIRED", "Research Plan confirmation is missing.", 409)
        return record

    def discover_candidates(self, payload: Mapping[str, Any], *, client: Any | None, client_factory: Callable[[Any | None], Any], record_usage: Callable[[_BoundedClient], None]) -> dict[str, Any]:
        query = _text(payload.get("query"), "Search phrase", 240, minimum=2)
        region = str(payload.get("region_code") or "US").strip().upper()
        result_limit = int(payload.get("result_limit") or 10)
        request_budget = int(payload.get("request_budget") or 5)
        if not re.fullmatch(r"[A-Z]{2}", region) or not 1 <= result_limit <= 50 or not 1 <= request_budget <= 25:
            raise PublicDataError("PUBLIC_RESEARCH_PLAN_INVALID", "Search region, result limit, or request budget is invalid.")
        api = _BoundedClient(client_factory(client), request_budget)
        try:
            response = api.get("search", part="snippet", q=query, type="channel,video", regionCode=region, maxResults=result_limit)
        finally:
            record_usage(api)
        snapshot_at = self._now()
        items = []
        for index, item in enumerate(response.get("items", [])[:result_limit], 1):
            identity = item.get("id", {}) if isinstance(item.get("id"), Mapping) else {}
            snippet = item.get("snippet", {}) if isinstance(item.get("snippet"), Mapping) else {}
            channel_id = str(identity.get("channelId") or snippet.get("channelId") or "")
            video_id = str(identity.get("videoId") or "")
            result_type = "CHANNEL" if channel_id and not video_id else "VIDEO" if video_id else "UNSUPPORTED"
            canonical = channel_id or video_id
            existing = any(source.get("canonical_channel_id") == channel_id for source in self._existing_sources())
            items.append({
                "result_position": index,
                "result_type": result_type,
                "title": str(snippet.get("title") or ""),
                "canonical_channel_id": channel_id,
                "canonical_video_id": video_id,
                "canonical_identity": canonical,
                "originating_query": query,
                "snapshot_at": snapshot_at,
                "public_metadata": {
                    "published_at": str(snippet.get("publishedAt") or ""),
                    "channel_title": str(snippet.get("channelTitle") or ""),
                    "description": str(snippet.get("description") or ""),
                },
                "selection_state": "NOT_SELECTED",
                "deterministic_flags": {
                    "duplicate_of_existing_source": existing,
                    "unsupported_resource_type": result_type == "UNSUPPORTED",
                },
            })
        snapshot_id = "candidate_source_snapshot:" + deterministic_id("candidate_source_snapshot", query, region, snapshot_at).split(":", 1)[1][:20]
        record = {
            "schema_name": "candidate_source_snapshot",
            "schema_version": "1.0.0",
            "snapshot_id": snapshot_id,
            "query": query,
            "region_code": region,
            "result_limit": result_limit,
            "request_budget": request_budget,
            "official_request_count": api.requests,
            "quota_units": api.quota_units,
            "snapshot_at": snapshot_at,
            "items": items,
            "no_analysis_declaration": {
                "ranking_is_public_search_order_only": True,
                "no_demand_claim": True,
                "no_recommendation": True,
                "no_collection_started": True,
                "no_source_registered": True,
            },
        }
        validate_no_secret_fields(record)
        self.snapshot_root.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self.snapshot_root / f"{_safe_component(snapshot_id)}.json", record)
        return record

    def _existing_sources(self) -> list[dict[str, Any]]:
        try:
            return [source for source in (self.source_lookup("") or {}).get("__all__", [])]
        except Exception:
            return []

    def dataset_purpose(self, dataset_id: str) -> dict[str, Any]:
        plans = [plan for plan in self.list_plans() if dataset_id in plan.get("resulting_datasets", [])]
        annotations = self.list_annotations(dataset_id)
        if plans:
            plan = sorted(plans, key=lambda item: item["updated_at"], reverse=True)[0]
            return {
                "provenance_status": "PLAN_BACKED",
                "why_this_dataset_exists": {
                    "research_objective": plan["objective_statement"],
                    "research_questions": plan["research_questions"],
                    "target": plan["target"],
                    "source_strategy": plan["source_selection_strategy"],
                    "selected_sources": plan["selected_sources"],
                    "intended_use": plan["intended_downstream_use"],
                    "confirmed_plan_revision": {"plan_id": plan["plan_id"], "revision": plan["revision"]},
                    "originating_jobs": plan["associated_collection_jobs"],
                },
                "what_it_can_support": plan["intended_downstream_use"],
                "what_it_cannot_prove": [
                    "topic demand",
                    "niche profitability",
                    "factual historical truth",
                    "competitor private performance",
                    "guaranteed content success",
                ],
                "annotations": annotations,
            }
        if dataset_id == "public_dataset:611d48bc7b06125b9a6e":
            jobs = [job for job in self.job_lookup() if job.get("result_dataset_id") == dataset_id]
            job = jobs[-1] if jobs else {}
            return {
                "provenance_status": "CREATED_BEFORE_RESEARCH_PLAN_REQUIREMENT",
                "purpose_at_creation": "NOT_FORMALLY_RECORDED",
                "known_facts": {
                    "owner_authorized_collection": True,
                    "operation_delegated_through_worker": True,
                    "source_identities": [
                        "Kokishin",
                        "Deep Epoch",
                        "Venn Stories",
                        "경제초고수",
                    ],
                    "latest_100_boundary": True,
                    "public_viewCount_rule": "public viewCount > 1000",
                    "request_budget": 20,
                    "originating_job": job.get("job_id"),
                    "creation_timestamp": job.get("completed_at") or job.get("updated_at"),
                    "later_used_by": ["Channel Continuation workspace", "Market Discovery workspace"],
                },
                "what_it_cannot_prove": [
                    "topic demand",
                    "niche profitability",
                    "factual historical truth",
                    "competitor private performance",
                    "guaranteed content success",
                ],
                "annotations": annotations,
            }
        return {
            "provenance_status": "LEGACY_WITHOUT_RESEARCH_PLAN",
            "purpose_at_creation": "NOT_FORMALLY_RECORDED",
            "known_facts": {},
            "what_it_cannot_prove": [
                "topic demand",
                "niche profitability",
                "factual historical truth",
                "competitor private performance",
                "guaranteed content success",
            ],
            "annotations": annotations,
        }

    def annotate_dataset(self, dataset_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        self.dataset_lookup(dataset_id)
        purpose = _text(payload.get("purpose"), "Owner purpose annotation", 1000, minimum=12)
        now = self._now()
        annotation_id = "dataset_purpose_annotation:" + deterministic_id("dataset_purpose_annotation", dataset_id, purpose, now).split(":", 1)[1][:20]
        record = {
            "schema_name": ANNOTATION_SCHEMA_NAME,
            "schema_version": ANNOTATION_SCHEMA_VERSION,
            "annotation_id": annotation_id,
            "dataset_id": dataset_id,
            "purpose": purpose,
            "created_at": now,
            "retrospective": True,
            "does_not_rewrite_dataset": True,
            "does_not_change_checksums": True,
        }
        validate_no_secret_fields(record)
        self.annotation_root.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self.annotation_root / f"{_safe_component(annotation_id)}.json", record)
        return record

    def list_annotations(self, dataset_id: str) -> list[dict[str, Any]]:
        if not self.annotation_root.exists():
            return []
        values = []
        for path in sorted(self.annotation_root.glob("dataset_purpose_annotation_*.json")):
            item = json.loads(path.read_text(encoding="utf-8"))
            if item.get("dataset_id") == dataset_id:
                values.append(item)
        return values

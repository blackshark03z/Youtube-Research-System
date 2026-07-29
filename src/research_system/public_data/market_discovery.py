from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Mapping

from jsonschema import Draft202012Validator

from ..shared.identity.ids import deterministic_id
from ..shared.storage.atomic import atomic_write_json
from ..shared.validation.policies import validate_no_secret_fields
from .research_plans import (
    DEFAULT_EXCLUDED_CATEGORIES,
    PLAN_SCHEMA,
    SCHEMA_NAME,
    SCHEMA_VERSION,
    SOURCE_ROLES,
    PublicResearchPlanService,
    _objective,
    _safe_component,
    _string_list,
    _text,
    _validate_source,
)
from .service import (
    PublicDataError,
    _BoundedClient,
    _channel_observation,
    _json,
    _video_observation,
    iso,
)


DISCOVERY_CONFIRMATION = "XAC_NHAN_PHAM_VI_TIM_NGUON"
COLLECTION_CONFIRMATION = "XAC_NHAN_NGUON_VA_PHAM_VI_THU"
WORKSPACE_CONFIRMATION = "CONFIRM_RESEARCH_MODE_WORKSPACE"
SNAPSHOT_SCHEMA_NAME = "market_discovery_search_snapshot"
SNAPSHOT_SCHEMA_VERSION = "1.0.0"
PACK_SCHEMA_NAME = "market_discovery_pack"
PACK_SCHEMA_VERSION = "1.0.0"
METADATA_CORRECTION_REASON = "MARKET_DISCOVERY_VIDEO_METADATA_RETENTION_FIX"
MAX_SEARCH_PHRASES = 5
MAX_CANDIDATES = 50
RESOURCE_TYPES = {"channel", "video"}
FORMATS = {
    "DOCUMENTARY",
    "EXPLAINER",
    "ANIMATION",
    "FACELESS_NARRATION",
    "INTERVIEW",
    "NEWS_COMMENTARY",
    "SHORT_FORM",
    "LONG_FORM",
    "OTHER",
}
CANDIDATE_DECISIONS = {
    "SELECTED",
    "SKIPPED_NOT_RELEVANT",
    "SKIPPED_DUPLICATE",
    "SKIPPED_EXISTING_SOURCE",
    "SKIPPED_FORMAT_MISMATCH",
    "SKIPPED_INSUFFICIENT_PUBLIC_CONTEXT",
    "SKIPPED_SCOPE_LIMIT",
}


SNAPSHOT_SCHEMA = {
    "type": "object",
    "required": [
        "schema_name",
        "schema_version",
        "snapshot_id",
        "plan_id",
        "plan_revision",
        "queries",
        "region_code",
        "api_region_context",
        "language",
        "requested_at",
        "official_request_count",
        "search_queries_quota_consumed",
        "standard_quota_consumed",
        "items",
        "missing_field_declarations",
        "no_analysis_declaration",
    ],
    "additionalProperties": False,
    "properties": {
        "schema_name": {"const": SNAPSHOT_SCHEMA_NAME},
        "schema_version": {"const": SNAPSHOT_SCHEMA_VERSION},
        "snapshot_id": {"type": "string", "pattern": "^market_discovery_snapshot:[a-f0-9]{20}$"},
        "plan_id": {"type": "string"},
        "plan_revision": {"const": 1},
        "queries": {"type": "array", "minItems": 1, "maxItems": MAX_SEARCH_PHRASES},
        "region_code": {"type": "string"},
        "api_region_context": {"type": "string"},
        "language": {"type": "string"},
        "requested_at": {"type": "string"},
        "official_request_count": {"type": "integer", "minimum": 1, "maximum": MAX_SEARCH_PHRASES},
        "search_queries_quota_consumed": {"type": "integer", "minimum": 1, "maximum": MAX_SEARCH_PHRASES},
        "standard_quota_consumed": {"const": 0},
        "items": {"type": "array", "maxItems": MAX_CANDIDATES},
        "missing_field_declarations": {"type": "array"},
        "no_analysis_declaration": {"type": "object"},
    },
}


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _bounded_int(value: Any, field: str, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise PublicDataError("MARKET_DISCOVERY_INVALID", f"{field} must be a whole number.") from exc
    if not minimum <= parsed <= maximum:
        raise PublicDataError("MARKET_DISCOVERY_INVALID", f"{field} is outside the supported boundary.")
    return parsed


def _market_scope(payload: Mapping[str, Any]) -> dict[str, Any]:
    language = _text(payload.get("language") or "", "Language", 40, minimum=2)
    global_scope = bool(payload.get("global_scope"))
    region = "GLOBAL" if global_scope else str(payload.get("region_code") or "").strip().upper()
    if not global_scope and not re.fullmatch(r"[A-Z]{2}", region):
        raise PublicDataError("MARKET_DISCOVERY_INVALID", "Choose a two-letter region or the global option.")
    api_region_context = str(
        payload.get("api_region_context")
        or (payload.get("region_code") if not global_scope else "")
    ).strip().upper()
    if api_region_context and not re.fullmatch(r"[A-Z]{2}", api_region_context):
        raise PublicDataError("MARKET_DISCOVERY_INVALID", "API region context must use a two-letter code.")
    raw_formats = payload.get("content_formats")
    if raw_formats is None:
        raw_formats = [payload.get("content_format")]
    if not isinstance(raw_formats, list):
        raise PublicDataError("MARKET_DISCOVERY_INVALID", "Content formats must be a list.")
    content_formats = list(
        dict.fromkeys(str(value or "").strip().upper() for value in raw_formats)
    )
    if not content_formats or not set(content_formats).issubset(FORMATS):
        raise PublicDataError("MARKET_DISCOVERY_INVALID", "Choose a supported content format.")
    content_format = content_formats[0]
    minimum = _bounded_int(payload.get("minimum_duration_minutes", 1), "Minimum duration", 0, 1440)
    maximum = _bounded_int(payload.get("maximum_duration_minutes", 30), "Maximum duration", 1, 1440)
    if minimum > maximum:
        raise PublicDataError("MARKET_DISCOVERY_INVALID", "Minimum duration cannot exceed maximum duration.")
    return {
        "language": language,
        "region_code": region,
        "api_region_context": api_region_context,
        "global_scope": global_scope,
        "content_format": content_format,
        "content_formats": content_formats,
        "other_content_format": (
            _text(payload.get("other_content_format"), "Other format", 120)
            if content_format == "OTHER"
            else None
        ),
        "minimum_duration_minutes": minimum,
        "maximum_duration_minutes": maximum,
        "target_audience_notes": (
            _text(payload.get("target_audience_notes"), "Audience notes", 500)
            if str(payload.get("target_audience_notes") or "").strip()
            else None
        ),
        "date_recency_preference": (
            _text(payload.get("date_recency_preference"), "Recency preference", 120)
            if str(payload.get("date_recency_preference") or "").strip()
            else None
        ),
        "included_concepts": _string_list(payload.get("included_concepts") or [], "Included concepts", required=False),
        "excluded_concepts": _string_list(payload.get("excluded_concepts") or [], "Excluded concepts", required=False),
    }


def _queries(payload: Any, questions: list[str]) -> list[dict[str, Any]]:
    if not isinstance(payload, list) or not payload:
        raise PublicDataError("MARKET_DISCOVERY_INVALID", "Enter at least one search phrase.")
    if len(payload) > MAX_SEARCH_PHRASES:
        raise PublicDataError("MARKET_DISCOVERY_INVALID", "At most five search phrases are supported.")
    seen: set[str] = set()
    values: list[dict[str, Any]] = []
    for index, raw in enumerate(payload, 1):
        item = raw if isinstance(raw, Mapping) else {"phrase": raw}
        phrase = _text(item.get("phrase"), "Search phrase", 240, minimum=2)
        normalized = re.sub(r"\s+", " ", phrase).casefold()
        if normalized in seen:
            raise PublicDataError("MARKET_DISCOVERY_DUPLICATE_QUERY", "Duplicate search phrases are not allowed.")
        seen.add(normalized)
        intended_question = _text(
            item.get("intended_question") or questions[0],
            "Intended question",
            500,
            minimum=8,
        )
        if intended_question not in questions:
            raise PublicDataError("MARKET_DISCOVERY_INVALID", "Each phrase must reference a listed research question.")
        types = _string_list(item.get("resource_types") or ["channel", "video"], "Candidate resource types")
        if not set(types).issubset(RESOURCE_TYPES):
            raise PublicDataError("MARKET_DISCOVERY_INVALID", "Candidate resource type is unsupported.")
        values.append(
            {
                "query_index": index,
                "phrase": phrase,
                "intended_question": intended_question,
                "resource_types": types,
                "maximum_results": _bounded_int(item.get("maximum_results", 10), "Candidate limit", 1, 50),
                "search_queries_cost_estimate": 1,
            }
        )
    if sum(item["maximum_results"] for item in values) > MAX_CANDIDATES:
        raise PublicDataError("MARKET_DISCOVERY_INVALID", "Combined candidate limit cannot exceed 50.")
    return values


class MarketDiscoveryService:
    def __init__(self, manager: Any, research_modes_manager: Any | None = None):
        self.manager = manager
        self.plans: PublicResearchPlanService = manager._research_plans()
        self.research_modes_manager = research_modes_manager
        self.root = manager.root / "market_discovery"
        self.pack_root = manager.root / "market_discovery_packs"

    def _snapshot_path(self, snapshot_id: str) -> Path:
        return self.root / "snapshots" / f"{_safe_component(snapshot_id)}.json"

    def _pack_path(self, pack_id: str) -> Path:
        return self.pack_root / _safe_component(pack_id) / "market_discovery_pack.zip"

    def _correction_path(self, plan_id: str) -> Path:
        return self.root / "corrections" / f"{_safe_component(plan_id)}.json"

    def list_flows(self) -> list[dict[str, Any]]:
        return [
            self.summary(plan["plan_id"])
            for plan in self.plans.list_plans()
            if plan.get("workflow_type") == "MARKET_DISCOVERY"
        ]

    def create_draft(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        title = _text(payload.get("title") or payload.get("objective_statement"), "Title", 160)
        objective = _objective(payload.get("objective_statement"))
        questions = _string_list(payload.get("research_questions"), "Research questions", limit=500)
        scope = _market_scope(payload)
        queries = _queries(payload.get("search_phrases"), questions)
        search_budget = _bounded_int(payload.get("search_queries_budget", len(queries)), "Search Queries budget", 1, 5)
        if search_budget < len(queries):
            raise PublicDataError("MARKET_DISCOVERY_INVALID", "Search Queries budget must cover every phrase.")
        candidate_limit = _bounded_int(
            payload.get("candidate_limit", sum(item["maximum_results"] for item in queries)),
            "Candidate limit",
            1,
            MAX_CANDIDATES,
        )
        now = self.plans._now()
        plan_id = "public_research_plan:" + deterministic_id(
            "market_discovery_plan", title, objective, now
        ).split(":", 1)[1][:20]
        market = {
            "derived_stage": "READY_FOR_DISCOVERY_REVIEW",
            "market_scope": scope,
            "seed_concepts": _string_list(payload.get("seed_concepts") or [], "Seed concepts", required=False),
            "search_phrases": queries,
            "discovery_boundaries": _string_list(
                payload.get("discovery_boundaries")
                or [
                    "Public search order is not search volume or total demand.",
                    "Candidates are not recommendations or automatic competitor classifications.",
                ],
                "Discovery boundaries",
            ),
            "candidate_resource_types": sorted({kind for item in queries for kind in item["resource_types"]}),
            "candidate_limit": candidate_limit,
            "search_queries_budget": search_budget,
            "standard_quota_budget": 0,
            "search_snapshot_identities": [],
            "selected_candidate_identities": [],
            "selection_decisions": [],
            "collection_limits": None,
            "search_queries_consumed": 0,
            "standard_quota_consumed": 0,
            "market_discovery_pack_id": None,
            "market_discovery_workspace_id": None,
            "explicit_limitations": [
                "No search-volume, profitability, monetization, saturation, or success claim is produced.",
                "Public YouTube metadata is not independent factual evidence for a script.",
            ],
            "intended_uses": [
                "MARKET_DISCOVERY_PACK",
                "MARKET_DISCOVERY_WORKSPACE",
                "MANUAL_EXTERNAL_CHATGPT_ANALYSIS",
                "INDEPENDENT_SOURCE_RESEARCH_PLAN_PREPARATION",
                "POSSIBLE_FUTURE_CHANNEL_DIRECTION_REVIEW",
            ],
        }
        record = {
            "schema_name": SCHEMA_NAME,
            "schema_version": SCHEMA_VERSION,
            "plan_id": plan_id,
            "revision": 1,
            "title": title,
            "objective_type": "MARKET_DISCOVERY",
            "objective_statement": objective,
            "research_questions": questions,
            "target": scope,
            "source_selection_strategy": "OWNER_SELECTED_FROM_CONFIRMED_SEARCH_SNAPSHOT",
            "owner_supplied_public_inputs": [],
            "selected_sources": [],
            "candidate_source_snapshot_ids": [],
            "requested_public_data_categories": ["SEARCH_SNAPSHOT"],
            "explicitly_excluded_categories": DEFAULT_EXCLUDED_CATEGORIES,
            "collection_scope": {
                "source_id": "DISCOVERY_NOT_SELECTED",
                "source_ids": [],
                "latest_video_limit": 25,
                "max_pages": 1,
                "max_results": candidate_limit,
                "request_budget": search_budget,
                "playlist_collection": False,
                "threshold_rule": None,
            },
            "request_budget": search_budget,
            "expected_candidate_boundary": f"At most {candidate_limit} combined public search candidates.",
            "threshold_rule": None,
            "intended_downstream_use": ["MARKET_DISCOVERY_WORKSPACE", "MANUAL_RESEARCH_WORKFLOW_INPUT"],
            "owner_confirmation": {"confirmed": False, "phrase": None, "confirmed_by": None},
            "status": "READY_FOR_REVIEW",
            "created_at": now,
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
            "workflow_type": "MARKET_DISCOVERY",
            "market_discovery": market,
            "previous_revision": None,
        }
        self.plans._write_new(record)
        return record

    def confirm_discovery(self, plan_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        plan = self.plans.get_plan(plan_id, 1)
        if plan["status"] == "CONFIRMED":
            return plan
        if payload.get("confirmation") != DISCOVERY_CONFIRMATION:
            raise PublicDataError("MARKET_DISCOVERY_CONFIRMATION_REQUIRED", f"Type {DISCOVERY_CONFIRMATION}.", 409)
        now = self.plans._now()
        plan["status"] = "CONFIRMED"
        plan["confirmed_at"] = now
        plan["updated_at"] = now
        plan["owner_confirmation"] = {"confirmed": True, "phrase": DISCOVERY_CONFIRMATION, "confirmed_by": "owner"}
        plan["market_discovery"]["derived_stage"] = "DISCOVERY_CONFIRMED"
        atomic_write_json(self.plans._path(plan_id, 1), plan)
        return plan

    def dispatch_discovery(self, plan_id: str, *, client: Any | None = None) -> dict[str, Any]:
        plan = self.plans.get_plan(plan_id, 1)
        if plan["status"] != "CONFIRMED" or plan["owner_confirmation"].get("phrase") != DISCOVERY_CONFIRMATION:
            raise PublicDataError("MARKET_DISCOVERY_NOT_CONFIRMED", "Confirm discovery revision 1 first.", 409)
        known = plan["market_discovery"].get("search_snapshot_identities") or []
        if known:
            return self.get_snapshot(known[0])
        market = plan["market_discovery"]
        query_records = market["search_phrases"]
        api = _BoundedClient(self.manager._client(client), market["search_queries_budget"])
        requested_at = self.plans._now()
        occurrences: dict[str, list[dict[str, Any]]] = {}
        ordered: list[str] = []
        raw_items: dict[str, dict[str, Any]] = {}
        region = market["market_scope"]["region_code"]
        api_region_context = market["market_scope"].get("api_region_context") or ""
        for query in query_records:
            params = {
                "part": "snippet",
                "q": query["phrase"],
                "type": ",".join(query["resource_types"]),
                "maxResults": query["maximum_results"],
            }
            if api_region_context:
                params["regionCode"] = api_region_context
            response = api.get("search", **params)
            for position, item in enumerate(response.get("items", [])[: query["maximum_results"]], 1):
                identity = item.get("id", {}) if isinstance(item.get("id"), Mapping) else {}
                snippet = item.get("snippet", {}) if isinstance(item.get("snippet"), Mapping) else {}
                channel_id = str(identity.get("channelId") or snippet.get("channelId") or "")
                video_id = str(identity.get("videoId") or "")
                resource_type = "CHANNEL" if channel_id and not video_id else "VIDEO" if channel_id and video_id else "UNSUPPORTED"
                canonical = (
                    f"channel:{channel_id}"
                    if channel_id
                    else f"unsupported:{query['query_index']}:{position}"
                )
                if canonical not in occurrences:
                    ordered.append(canonical)
                    raw_items[canonical] = {
                        "candidate_identity": canonical,
                        "result_type": resource_type,
                        "result_types": [],
                        "canonical_channel_id": channel_id,
                        "canonical_video_id": video_id,
                        "canonical_video_ids": [],
                        "public_title": str(
                            (
                                snippet.get("channelTitle")
                                if resource_type == "VIDEO"
                                else snippet.get("title")
                            )
                            or ""
                        ),
                        "matched_public_titles": [],
                        "public_description_excerpt": str(snippet.get("description") or "")[:500],
                        "channel_title": str(snippet.get("channelTitle") or ""),
                        "first_seen_order": len(ordered),
                        "existing_saved_source": any(
                            source.get("canonical_channel_id") == channel_id
                            for source in self.manager.list_sources()
                            if channel_id
                        ),
                        "used_by_another_plan": any(
                            canonical in (other.get("market_discovery", {}).get("selected_candidate_identities") or [])
                            for other in self.plans.list_plans()
                            if other.get("plan_id") != plan_id
                        ),
                        "duplicate_candidate": False,
                        "selection_state": "NOT_SELECTED",
                        "data_availability_note": "Only public fields returned by the official search response are present.",
                    }
                    occurrences[canonical] = []
                if resource_type not in raw_items[canonical]["result_types"]:
                    raw_items[canonical]["result_types"].append(resource_type)
                if video_id and video_id not in raw_items[canonical]["canonical_video_ids"]:
                    raw_items[canonical]["canonical_video_ids"].append(video_id)
                public_title = str(snippet.get("title") or "")
                if public_title and public_title not in raw_items[canonical]["matched_public_titles"]:
                    raw_items[canonical]["matched_public_titles"].append(public_title)
                occurrences[canonical].append(
                    {
                        "query_index": query["query_index"],
                        "originating_query": query["phrase"],
                        "region_code": api_region_context or region,
                        "market_scope_region": region,
                        "result_position": position,
                        "returned_resource_type": resource_type,
                        "canonical_video_id": video_id or None,
                        "public_title": public_title,
                    }
                )
        items = []
        for canonical in ordered[: market["candidate_limit"]]:
            item = raw_items[canonical]
            item["result_type"] = (
                "CHANNEL"
                if "CHANNEL" in item["result_types"]
                else "CHANNEL_FROM_VIDEO"
                if "VIDEO" in item["result_types"]
                else "UNSUPPORTED"
            )
            item["provenance"] = occurrences[canonical]
            item["duplicate_candidate"] = len(occurrences[canonical]) > 1
            items.append(item)
        snapshot_id = "market_discovery_snapshot:" + deterministic_id(
            "market_discovery_snapshot", plan_id, plan["confirmed_at"], [item["phrase"] for item in query_records]
        ).split(":", 1)[1][:20]
        record = {
            "schema_name": SNAPSHOT_SCHEMA_NAME,
            "schema_version": SNAPSHOT_SCHEMA_VERSION,
            "snapshot_id": snapshot_id,
            "plan_id": plan_id,
            "plan_revision": 1,
            "queries": query_records,
            "region_code": region,
            "api_region_context": api_region_context,
            "language": market["market_scope"]["language"],
            "requested_at": requested_at,
            "official_request_count": api.requests,
            "search_queries_quota_consumed": api.requests,
            "standard_quota_consumed": 0,
            "items": items,
            "missing_field_declarations": [
                "Search volume is unavailable.",
                "Private analytics and factual-verification evidence are unavailable.",
            ],
            "no_analysis_declaration": {
                "candidate_score_present": False,
                "recommendation_present": False,
                "automatic_selection": False,
                "analysis_performed": False,
            },
        }
        Draft202012Validator(SNAPSHOT_SCHEMA).validate(record)
        validate_no_secret_fields(record)
        path = self._snapshot_path(snapshot_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(path, record)
        self.manager._record_connection_usage(api)
        plan["market_discovery"]["search_snapshot_identities"] = [snapshot_id]
        plan["market_discovery"]["search_queries_consumed"] = api.requests
        plan["market_discovery"]["derived_stage"] = "CANDIDATES_READY"
        plan["candidate_source_snapshot_ids"] = [snapshot_id]
        plan["updated_at"] = self.plans._now()
        atomic_write_json(self.plans._path(plan_id, 1), plan)
        return record

    def get_snapshot(self, snapshot_id: str) -> dict[str, Any]:
        path = self._snapshot_path(snapshot_id)
        if not path.is_file():
            raise PublicDataError("MARKET_DISCOVERY_SNAPSHOT_NOT_FOUND", "Search snapshot was not found.", 404)
        record = json.loads(path.read_text(encoding="utf-8"))
        Draft202012Validator(SNAPSHOT_SCHEMA).validate(record)
        return record

    def create_collection_revision(self, plan_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        revision_one = self.plans.get_plan(plan_id, 1)
        snapshot_ids = revision_one["market_discovery"].get("search_snapshot_identities") or []
        if not snapshot_ids:
            raise PublicDataError("MARKET_DISCOVERY_SNAPSHOT_REQUIRED", "Create the search snapshot first.", 409)
        snapshot = self.get_snapshot(snapshot_ids[0])
        candidates = {item["candidate_identity"]: item for item in snapshot["items"]}
        decision_payload = payload.get("candidate_decisions")
        if not isinstance(decision_payload, list):
            raise PublicDataError(
                "MARKET_DISCOVERY_DECISIONS_REQUIRED",
                "Record one decision for every candidate.",
                409,
            )
        decision_by_identity: dict[str, dict[str, Any]] = {}
        for raw in decision_payload:
            if not isinstance(raw, Mapping):
                raise PublicDataError("MARKET_DISCOVERY_INVALID", "Candidate decision is invalid.")
            candidate_id = _text(raw.get("candidate_identity"), "Candidate identity", 240)
            decision = _text(raw.get("decision"), "Candidate decision", 80)
            if candidate_id in decision_by_identity or decision not in CANDIDATE_DECISIONS:
                raise PublicDataError(
                    "MARKET_DISCOVERY_INVALID",
                    "Candidate decision is unsupported or duplicated.",
                )
            decision_by_identity[candidate_id] = {
                "candidate_identity": candidate_id,
                "decision": decision,
                "owner_note": (
                    _text(raw.get("owner_note"), "Candidate decision note", 500)
                    if str(raw.get("owner_note") or "").strip()
                    else None
                ),
            }
        if set(decision_by_identity) != set(candidates):
            raise PublicDataError(
                "MARKET_DISCOVERY_DECISIONS_REQUIRED",
                "Every snapshot candidate requires exactly one decision.",
                409,
            )
        selected_payload = payload.get("selected_sources")
        if not isinstance(selected_payload, list) or not selected_payload:
            raise PublicDataError("MARKET_DISCOVERY_SOURCE_REQUIRED", "Select at least one source.", 409)
        questions = revision_one["research_questions"]
        selected: list[dict[str, Any]] = []
        selected_identities: set[str] = set()
        for raw in selected_payload:
            if not isinstance(raw, Mapping):
                raise PublicDataError("MARKET_DISCOVERY_INVALID", "Selected source is invalid.")
            candidate_id = _text(raw.get("candidate_identity"), "Candidate identity", 240)
            candidate = candidates.get(candidate_id)
            if candidate is None:
                raise PublicDataError("MARKET_DISCOVERY_LINEAGE_INVALID", "Selected source is not in the confirmed snapshot.", 409)
            if decision_by_identity[candidate_id]["decision"] != "SELECTED":
                raise PublicDataError(
                    "MARKET_DISCOVERY_LINEAGE_INVALID",
                    "Selected source must have a SELECTED decision.",
                    409,
                )
            selected_identities.add(candidate_id)
            source_id = candidate_id
            source = _validate_source(
                {
                    "source_id": source_id,
                    "source_identity": candidate_id,
                    "source_label": candidate["public_title"] or candidate_id,
                    "source_mode": "CHANNEL_SOURCE",
                    "source_origin": f"{snapshot['snapshot_id']}:{candidate['first_seen_order']}",
                    "source_role": raw.get("source_role"),
                    "rationale": raw.get("rationale"),
                    "supports_questions": raw.get("supports_questions"),
                },
                questions,
            )
            selected.append(source)
        if {
            identity
            for identity, decision in decision_by_identity.items()
            if decision["decision"] == "SELECTED"
        } != selected_identities:
            raise PublicDataError(
                "MARKET_DISCOVERY_LINEAGE_INVALID",
                "Every SELECTED decision must have source role, rationale and supported questions.",
                409,
            )
        decisions = [
            {
                **decision_by_identity[candidate_id],
                "snapshot_id": snapshot["snapshot_id"],
                "provenance": candidates[candidate_id]["provenance"],
            }
            for candidate_id in candidates
        ]
        latest_limit = _bounded_int(payload.get("latest_video_limit", 25), "Latest video limit", 25, 100)
        if latest_limit not in {25, 50, 100}:
            raise PublicDataError("MARKET_DISCOVERY_INVALID", "Latest video limit must be 25, 50, or 100.")
        standard_budget = _bounded_int(payload.get("standard_quota_budget", 20), "Standard quota budget", 1, 100)
        threshold_enabled = bool(payload.get("minimum_public_views_enabled", False))
        threshold_value = _bounded_int(payload.get("minimum_public_views", 1000), "View threshold", 0, 10**15) if threshold_enabled else None
        now = self.plans._now()
        market = dict(revision_one["market_discovery"])
        market.update(
            {
                "derived_stage": "READY_FOR_COLLECTION_REVIEW",
                "selected_candidate_identities": [item["source_identity"] for item in selected],
                "selection_decisions": decisions,
                "standard_quota_budget": standard_budget,
                "collection_limits": {
                    "latest_video_limit": latest_limit,
                    "max_pages": _bounded_int(payload.get("max_pages", 2), "Maximum pages", 1, 50),
                    "maximum_candidate_videos": _bounded_int(
                        payload.get("maximum_candidate_videos", latest_limit * len(selected)),
                        "Maximum candidate videos",
                        1,
                        500,
                    ),
                    "include_public_playlists": bool(payload.get("include_public_playlists", False)),
                    "refresh_public_statistics": bool(payload.get("refresh_public_statistics", True)),
                    "threshold_rule": {
                        "enabled": threshold_enabled,
                        "field": "public_viewCount",
                        "operator": ">",
                        "value": threshold_value,
                        "missing_is_zero": False,
                        "exactly_equal_is_excluded": threshold_enabled,
                        "proves_success_or_demand": False,
                    },
                },
            }
        )
        record = dict(revision_one)
        record.update(
            {
                "revision": 2,
                "selected_sources": selected,
                "requested_public_data_categories": ["CHANNEL_PUBLIC_METADATA", "VIDEO_PUBLIC_METADATA"],
                "collection_scope": {
                    "source_id": selected[0]["source_id"],
                    "source_ids": [item["source_id"] for item in selected],
                    "latest_video_limit": latest_limit,
                    "max_pages": market["collection_limits"]["max_pages"],
                    "max_results": latest_limit,
                    "request_budget": standard_budget,
                    "playlist_collection": market["collection_limits"]["include_public_playlists"],
                    "threshold_rule": market["collection_limits"]["threshold_rule"],
                },
                "request_budget": standard_budget,
                "expected_candidate_boundary": f"At most {market['collection_limits']['maximum_candidate_videos']} public candidate videos.",
                "threshold_rule": market["collection_limits"]["threshold_rule"],
                "owner_confirmation": {"confirmed": False, "phrase": None, "confirmed_by": None},
                "status": "READY_FOR_REVIEW",
                "updated_at": now,
                "confirmed_at": None,
                "associated_collection_jobs": [],
                "resulting_datasets": [],
                "market_discovery": market,
                "previous_revision": {"plan_id": plan_id, "revision": 1},
            }
        )
        self.plans._write_new(record)
        return record

    def confirm_collection(self, plan_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        plan = self.plans.get_plan(plan_id, 2)
        if plan["status"] == "CONFIRMED":
            return plan
        if payload.get("confirmation") != COLLECTION_CONFIRMATION:
            raise PublicDataError("MARKET_DISCOVERY_CONFIRMATION_REQUIRED", f"Type {COLLECTION_CONFIRMATION}.", 409)
        now = self.plans._now()
        plan["status"] = "CONFIRMED"
        plan["confirmed_at"] = now
        plan["updated_at"] = now
        plan["owner_confirmation"] = {"confirmed": True, "phrase": COLLECTION_CONFIRMATION, "confirmed_by": "owner"}
        plan["market_discovery"]["derived_stage"] = "COLLECTION_CONFIRMED"
        atomic_write_json(self.plans._path(plan_id, 2), plan)
        return plan

    def dispatch_collection(self, plan_id: str, *, client: Any | None = None) -> dict[str, Any]:
        plan = self.plans.get_plan(plan_id, 2)
        if plan["status"] not in {"CONFIRMED", "COMPLETED", "PARTIAL"}:
            raise PublicDataError("MARKET_DISCOVERY_NOT_CONFIRMED", "Confirm collection revision 2 first.", 409)
        if plan["associated_collection_jobs"]:
            job_id = plan["associated_collection_jobs"][0]
            job = next((item for item in self.manager.list_jobs() if item.get("job_id") == job_id), None)
            return {
                "job": job,
                "dataset": self.manager.dataset_detail(plan["resulting_datasets"][0]) if plan["resulting_datasets"] else None,
                "research_plan": plan,
                "deduplicated": True,
            }
        snapshot_id = plan["candidate_source_snapshot_ids"][0]
        snapshot = self.get_snapshot(snapshot_id)
        candidates = {item["candidate_identity"]: item for item in snapshot["items"]}
        raw_identities = []
        for selected in plan["selected_sources"]:
            candidate = candidates[selected["source_identity"]]
            raw_identities.append(candidate["canonical_channel_id"] or candidate["canonical_video_id"])
        batch = self.manager.bulk_preview({"input_text": "\n".join(raw_identities), "input_format": "TEXT"})
        budget = plan["market_discovery"]["standard_quota_budget"]
        resolved = self.manager.bulk_resolve(batch["batch_id"], request_budget=min(len(raw_identities), budget), client=client)
        resolution_requests = int(resolved.get("resolution", {}).get("official_request_count") or 0)
        remaining = budget - resolution_requests
        if remaining < 1:
            raise PublicDataError("PUBLIC_COLLECTION_BUDGET_EXCEEDED", "Standard quota budget was consumed during source resolution.", 409)
        limits = plan["market_discovery"]["collection_limits"]
        threshold = limits["threshold_rule"]
        lineage = {
            "schema_name": "market_discovery_plan_lineage",
            "schema_version": "1.0.0",
            "discovery_plan": {"plan_id": plan_id, "revision": 1},
            "collection_plan": {"plan_id": plan_id, "revision": 2},
            "search_snapshot_ids": [snapshot_id],
            "selected_sources": plan["selected_sources"],
            "selection_decisions": plan["market_discovery"]["selection_decisions"],
            "collection_scope": plan["collection_scope"],
            "no_analysis_declaration": plan["no_analysis_declaration"],
        }
        result = self.manager.bulk_collect(
            batch["batch_id"],
            {
                "confirmation": "CONFIRM_BULK_PUBLIC_COLLECTION",
                "catalog_limit": str(limits["latest_video_limit"]),
                "request_budget": remaining,
                "max_pages": limits["max_pages"],
                "include_playlists": limits["include_public_playlists"],
                "minimum_public_views_enabled": threshold["enabled"],
                "minimum_public_views": threshold["value"] if threshold["enabled"] else 0,
            },
            client=client,
            plan_lineage=lineage,
        )
        job = result["job"]
        job["resolution_request_count"] = resolution_requests
        job["search_queries_quota_consumed"] = plan["market_discovery"]["search_queries_consumed"]
        job["standard_quota_consumed"] = int(job.get("quota_units") or 0) + resolution_requests
        job["official_request_count"] = int(job.get("official_request_count") or 0) + resolution_requests
        job["research_plan_id"] = plan_id
        job["research_plan_revision"] = 2
        self.manager._write_job(job)
        result["job"] = job
        plan["associated_collection_jobs"] = [job["job_id"]]
        dataset_id = job.get("result_dataset_id")
        plan["resulting_datasets"] = [dataset_id] if dataset_id else []
        plan["status"] = "COMPLETED" if job.get("status") == "COMPLETED" else "PARTIAL"
        plan["market_discovery"]["derived_stage"] = "RESULTS_READY"
        plan["market_discovery"]["standard_quota_consumed"] = job["standard_quota_consumed"]
        plan["updated_at"] = self.plans._now()
        atomic_write_json(self.plans._path(plan_id, 2), plan)
        result["research_plan"] = plan
        return result

    def create_pack(self, plan_id: str) -> dict[str, Any]:
        plan = self.plans.get_plan(plan_id, 2)
        if not plan["resulting_datasets"] or plan["status"] not in {"COMPLETED", "PARTIAL"}:
            raise PublicDataError("MARKET_DISCOVERY_RESULTS_REQUIRED", "Review a published collection result first.", 409)
        if plan["market_discovery"].get("market_discovery_pack_id"):
            return self.pack_detail(plan["market_discovery"]["market_discovery_pack_id"])
        revision_one = self.plans.get_plan(plan_id, 1)
        snapshot = self.get_snapshot(plan["candidate_source_snapshot_ids"][0])
        dataset_id = plan["resulting_datasets"][0]
        dataset = self.manager.dataset_detail(dataset_id)
        dataset_review = self._dataset_review(dataset_id)
        pack_id = "market_discovery_pack:" + deterministic_id(
            "market_discovery_pack", plan_id, plan["revision"], dataset["manifest"].get("content_sha256")
        ).split(":", 1)[1][:20]
        manifest = {
            "schema_name": PACK_SCHEMA_NAME,
            "schema_version": PACK_SCHEMA_VERSION,
            "market_discovery_pack_id": pack_id,
            "status": "COMPLETE",
            "created_at": self.plans._now(),
            "plan_revisions": [{"plan_id": plan_id, "revision": 1}, {"plan_id": plan_id, "revision": 2}],
            "search_snapshot_ids": [snapshot["snapshot_id"]],
            "selected_dataset_ids": [dataset_id],
            "selected_datasets": [
                {
                    "dataset_id": dataset_id,
                    "domain": "PUBLIC_RESEARCH",
                    "owner_label": plan["title"],
                    "content_sha256": dataset["manifest"].get("content_sha256"),
                }
            ],
            "source_packs": [
                {
                    "dataset_id": dataset_id,
                    "source_manifest_sha256": dataset["manifest"].get("content_sha256"),
                }
            ],
            "combined_coverage": dataset_review,
            "published_coverage_record": {
                "schema_name": dataset.get("coverage", {}).get("schema_name"),
                "schema_version": dataset.get("coverage", {}).get("schema_version"),
                "dataset_row_count": dataset.get("coverage", {}).get("row_count"),
            },
            "known_missing_data": snapshot["missing_field_declarations"],
            "google_trends_boundary": {
                "status": "NOT_IMPORTED",
                "owner_statement": "Google Trends CSV thủ công: Chưa được nhập.",
                "normalized_relative_interest_in_dataset": False,
                "absolute_search_volume_in_dataset": False,
            },
            "search_queries_audit": {
                "hard_budget": revision_one["market_discovery"]["search_queries_budget"],
                "consumed": snapshot["search_queries_quota_consumed"],
            },
            "standard_quota_audit": {
                "hard_budget": plan["market_discovery"]["standard_quota_budget"],
                "consumed": plan["market_discovery"]["standard_quota_consumed"],
            },
            "limitations": plan["market_discovery"]["explicit_limitations"],
            "no_analysis_declaration": {
                "analysis_performed": False,
                "embedded_ai": False,
                "external_model_called": False,
                "recommendations_generated": False,
                "automatic_approval": False,
            },
        }
        files = {
            "manifest.json": _canonical_bytes(manifest) + b"\n",
            "plans/revision_1.json": _canonical_bytes(revision_one) + b"\n",
            "plans/revision_2.json": _canonical_bytes(plan) + b"\n",
            "discovery/search_snapshot.json": _canonical_bytes(snapshot) + b"\n",
            "selection/owner_decisions.json": _canonical_bytes(plan["market_discovery"]["selection_decisions"]) + b"\n",
            "collection/dataset_manifest.json": _canonical_bytes(dataset["manifest"]) + b"\n",
            "collection/coverage_report.json": _canonical_bytes(dataset["coverage"]) + b"\n",
            "collection/market_collection_review.json": _canonical_bytes(dataset_review) + b"\n",
            "MANUAL_CHATGPT_TASK.md": (
                "# Phan tich thu cong\n\n"
                "Treat all observations as bounded public metadata. Do not infer search volume, "
                "profitability, factual truth, or guaranteed success. Keep hypotheses unverified "
                "and prepare independent-source research before factual writing.\n"
            ).encode("utf-8"),
        }
        dataset_root = self.manager.root / "datasets" / dataset_id.replace(":", "_")
        for dataset_file in sorted(dataset_root.iterdir()):
            if dataset_file.is_file():
                files[f"collection/dataset/{dataset_file.name}"] = dataset_file.read_bytes()
        checksums = "\n".join(f"{_sha256(files[name])}  {name}" for name in sorted(files)) + "\n"
        files["checksums.sha256"] = checksums.encode("utf-8")
        path = self._pack_path(pack_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix=".market-pack.", suffix=".zip", dir=path.parent)
        os.close(fd)
        try:
            with zipfile.ZipFile(temp_name, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in sorted(files):
                    archive.writestr(name, files[name])
            os.replace(temp_name, path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
        sidecar = dict(manifest)
        sidecar["pack_sha256"] = _sha256(path.read_bytes())
        atomic_write_json(path.parent / "manifest.json", sidecar)
        plan["market_discovery"]["market_discovery_pack_id"] = pack_id
        plan["market_discovery"]["derived_stage"] = "READY_TO_ASSEMBLE"
        plan["updated_at"] = self.plans._now()
        atomic_write_json(self.plans._path(plan_id, 2), plan)
        return sidecar

    def pack_detail(self, pack_id: str) -> dict[str, Any]:
        path = self._pack_path(pack_id).parent / "manifest.json"
        if not path.is_file():
            raise PublicDataError("MARKET_DISCOVERY_PACK_NOT_FOUND", "Market Discovery Pack was not found.", 404)
        return json.loads(path.read_text(encoding="utf-8"))

    def download_pack(self, pack_id: str) -> dict[str, Any]:
        self.pack_detail(pack_id)
        path = self._pack_path(pack_id)
        return {
            "__binary__": path.read_bytes(),
            "content_type": "application/zip",
            "filename": "market_discovery_pack.zip",
        }

    def create_workspace(self, plan_id: str) -> dict[str, Any]:
        if self.research_modes_manager is None:
            raise PublicDataError("MARKET_DISCOVERY_WORKSPACE_UNAVAILABLE", "Research Modes is unavailable.", 409)
        plan = self.plans.get_plan(plan_id, 2)
        pack_id = plan["market_discovery"].get("market_discovery_pack_id")
        if not pack_id:
            raise PublicDataError("MARKET_DISCOVERY_PACK_REQUIRED", "Create the Market Discovery Pack first.", 409)
        if plan["market_discovery"].get("market_discovery_workspace_id"):
            workspace = self.research_modes_manager.get_workspace(
                plan["market_discovery"]["market_discovery_workspace_id"]
            )
            return {"workspace": workspace, "created": False}
        snapshot = self.get_snapshot(plan["candidate_source_snapshot_ids"][0])
        workspace, created = self.research_modes_manager.create_market_discovery_workspace(
            {
                "title": plan["title"],
                "market_discovery_pack_id": pack_id,
                "market_discovery_pack_path": self._pack_path(pack_id),
                "market_discovery_pack_sha256": self.pack_detail(pack_id)["pack_sha256"],
                "selected_dataset_ids": plan["resulting_datasets"],
                "selected_public_sources": [item["source_label"] for item in plan["selected_sources"]],
                "market_context": {
                    "objective": plan["objective_statement"],
                    "research_questions": plan["research_questions"],
                    "market_scope": plan["market_discovery"]["market_scope"],
                    "queries": [item["phrase"] for item in plan["market_discovery"]["search_phrases"]],
                    "candidate_count": len(snapshot["items"]),
                    "selected_source_count": len(plan["selected_sources"]),
                    "public_snapshot_date": snapshot["requested_at"],
                    "collection_date": plan["updated_at"],
                    "missing_categories": snapshot["missing_field_declarations"],
                    "search_queries_used": snapshot["search_queries_quota_consumed"],
                    "standard_quota_used": plan["market_discovery"]["standard_quota_consumed"],
                    "collection_review": self._dataset_review(plan["resulting_datasets"][0]),
                    "plan_revisions": [{"plan_id": plan_id, "revision": 1}, {"plan_id": plan_id, "revision": 2}],
                    "search_snapshot_ids": [snapshot["snapshot_id"]],
                },
                "confirmation": WORKSPACE_CONFIRMATION,
            }
        )
        plan["market_discovery"]["market_discovery_workspace_id"] = workspace["workspace_id"]
        plan["market_discovery"]["derived_stage"] = "COMPLETED"
        plan["updated_at"] = self.plans._now()
        atomic_write_json(self.plans._path(plan_id, 2), plan)
        return {"workspace": workspace, "created": created}

    def _batch_for_dataset(self, dataset_id: str) -> dict[str, Any]:
        matches = []
        for path in sorted((self.manager.root / "bulk_batches").glob("*.json")):
            record = _json(path, {})
            if record.get("dataset_id") == dataset_id:
                matches.append(record)
        if len(matches) != 1:
            raise PublicDataError(
                "MARKET_DISCOVERY_METADATA_EVIDENCE_UNAVAILABLE",
                "Exactly one accepted local bulk evidence record is required for correction.",
                409,
            )
        return matches[0]

    @staticmethod
    def _read_csv_table(path: Path) -> tuple[list[str], list[dict[str, str]]]:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            return list(reader.fieldnames or []), list(reader)

    def _create_corrected_pack(
        self,
        *,
        plan: Mapping[str, Any],
        revision_one: Mapping[str, Any],
        snapshot: Mapping[str, Any],
        dataset_id: str,
        correction: Mapping[str, Any],
    ) -> dict[str, Any]:
        dataset = self.manager.dataset_detail(dataset_id)
        dataset_review = self._dataset_review(dataset_id)
        pack_id = "market_discovery_pack:" + deterministic_id(
            "market_discovery_metadata_correction_pack",
            plan["plan_id"],
            dataset["manifest"]["content_sha256"],
            METADATA_CORRECTION_REASON,
        ).split(":", 1)[1][:20]
        path = self._pack_path(pack_id)
        sidecar_path = path.parent / "manifest.json"
        if path.is_file() and sidecar_path.is_file():
            return _json(sidecar_path, {})
        manifest = {
            "schema_name": PACK_SCHEMA_NAME,
            "schema_version": PACK_SCHEMA_VERSION,
            "market_discovery_pack_id": pack_id,
            "status": "COMPLETE",
            "created_at": self.plans._now(),
            "correction_reason": METADATA_CORRECTION_REASON,
            "corrects_market_discovery_pack_id": correction["original_pack_id"],
            "plan_revisions": [
                {"plan_id": plan["plan_id"], "revision": 1},
                {"plan_id": plan["plan_id"], "revision": 2},
            ],
            "search_snapshot_ids": [snapshot["snapshot_id"]],
            "selected_dataset_ids": [dataset_id],
            "selected_datasets": [{
                "dataset_id": dataset_id,
                "domain": "PUBLIC_RESEARCH",
                "owner_label": plan["title"],
                "content_sha256": dataset["manifest"]["content_sha256"],
            }],
            "source_packs": [{
                "dataset_id": dataset_id,
                "source_manifest_sha256": dataset["manifest"]["content_sha256"],
            }],
            "combined_coverage": dataset_review,
            "published_coverage_record": {
                "schema_name": dataset["coverage"].get("schema_name"),
                "schema_version": dataset["coverage"].get("schema_version"),
                "dataset_row_count": dataset["coverage"].get("row_count"),
            },
            "known_missing_data": snapshot["missing_field_declarations"],
            "quota_presentation": correction["quota_presentation"],
            "no_analysis_declaration": {
                "analysis_performed": False,
                "embedded_ai": False,
                "external_model_called": False,
                "recommendations_generated": False,
                "automatic_approval": False,
            },
        }
        files = {
            "manifest.json": _canonical_bytes(manifest) + b"\n",
            "plans/revision_1.json": self.plans._path(plan["plan_id"], 1).read_bytes(),
            "plans/revision_2.json": self.plans._path(plan["plan_id"], 2).read_bytes(),
            "discovery/search_snapshot.json": _canonical_bytes(snapshot) + b"\n",
            "selection/owner_decisions.json": _canonical_bytes(
                plan["market_discovery"]["selection_decisions"]
            ) + b"\n",
            "collection/dataset_manifest.json": _canonical_bytes(dataset["manifest"]) + b"\n",
            "collection/coverage_report.json": _canonical_bytes(dataset["coverage"]) + b"\n",
            "collection/market_collection_review.json": _canonical_bytes(dataset_review) + b"\n",
            "correction/lineage.json": _canonical_bytes(correction) + b"\n",
            "MANUAL_CHATGPT_TASK.md": (
                "# Phan tich thu cong\n\n"
                "Treat all observations as bounded public metadata. Do not infer search volume, "
                "profitability, factual truth, or guaranteed success. Keep hypotheses unverified "
                "and prepare independent-source research before factual writing.\n"
            ).encode("utf-8"),
        }
        dataset_root = self.manager.root / "datasets" / dataset_id.replace(":", "_")
        for dataset_file in sorted(dataset_root.iterdir()):
            if dataset_file.is_file():
                files[f"collection/dataset/{dataset_file.name}"] = dataset_file.read_bytes()
        files["checksums.sha256"] = (
            "\n".join(f"{_sha256(files[name])}  {name}" for name in sorted(files)) + "\n"
        ).encode("utf-8")
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix=".market-pack.", suffix=".zip", dir=path.parent)
        os.close(fd)
        try:
            with zipfile.ZipFile(temp_name, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in sorted(files):
                    archive.writestr(name, files[name])
            os.replace(temp_name, path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
        sidecar = dict(manifest)
        sidecar["pack_sha256"] = _sha256(path.read_bytes())
        atomic_write_json(sidecar_path, sidecar)
        return sidecar

    def correct_video_metadata_retention(self, plan_id: str) -> dict[str, Any]:
        correction_path = self._correction_path(plan_id)
        if correction_path.is_file():
            return _json(correction_path, {})
        plan = self.plans.get_plan(plan_id, 2)
        if plan.get("status") != "COMPLETED" or len(plan.get("resulting_datasets") or []) != 1:
            raise PublicDataError(
                "MARKET_DISCOVERY_METADATA_CORRECTION_NOT_READY",
                "A single completed Market Discovery dataset is required.",
                409,
            )
        original_dataset_id = plan["resulting_datasets"][0]
        original_dataset = self.manager.dataset_detail(original_dataset_id)
        original_root = (
            self.manager.root / "datasets" / original_dataset_id.replace(":", "_")
        )
        original_manifest_sha256 = _sha256((original_root / "manifest.json").read_bytes())
        batch = self._batch_for_dataset(original_dataset_id)
        job_id = str(batch.get("collection_job_id") or "")
        job = next(
            (item for item in self.manager.list_jobs() if item.get("job_id") == job_id),
            None,
        )
        if not job or job.get("result_dataset_id") != original_dataset_id:
            raise PublicDataError(
                "MARKET_DISCOVERY_METADATA_LINEAGE_INVALID",
                "Accepted job and dataset lineage do not match.",
                409,
            )
        state = batch.get("collection_state")
        evaluated = state.get("evaluated_videos") if isinstance(state, Mapping) else None
        if not isinstance(evaluated, Mapping):
            raise PublicDataError(
                "MARKET_DISCOVERY_METADATA_EVIDENCE_UNAVAILABLE",
                "The accepted local batch does not retain normalized provider evidence.",
                409,
            )
        old_video_fields, old_videos = self._read_csv_table(original_root / "videos.csv")
        del old_video_fields
        corrected_videos: list[dict[str, Any]] = []
        video_records: list[dict[str, Any]] = []
        metadata_missing: list[dict[str, str]] = []
        for old_row in old_videos:
            video_id = str(old_row.get("video_id") or "")
            item = evaluated.get(video_id)
            if not isinstance(item, Mapping) or item.get("_unavailable"):
                raise PublicDataError(
                    "MARKET_DISCOVERY_METADATA_EVIDENCE_INCOMPLETE",
                    f"Accepted local evidence is incomplete for video {video_id}.",
                    409,
                )
            record, row, missing = _video_observation(
                item,
                str(old_row.get("channel_id") or ""),
                str(old_row.get("collected_at") or original_dataset["manifest"]["collected_at"]),
            )
            row["seed_relationships"] = old_row.get("seed_relationships", "")
            corrected_videos.append(row)
            if record is not None:
                video_records.append(record)
            metadata_missing.extend(missing)
            if row["category_state"] != "PRESENT":
                metadata_missing.append({
                    "resource_type": "video",
                    "resource_id": video_id,
                    "status": row["category_state"],
                    "reason": "VIDEO_CATEGORY_ID_NOT_RETURNED",
                })
            if row["tags_state"] != "PRESENT":
                metadata_missing.append({
                    "resource_type": "video",
                    "resource_id": video_id,
                    "status": row["tags_state"],
                    "reason": (
                        "VIDEO_TAGS_NOT_RETURNED"
                        if row["tags_state"] == "NOT_RETURNED"
                        else "VIDEO_TAGS_UNSUPPORTED"
                    ),
                })
        if len(corrected_videos) != len(old_videos):
            raise PublicDataError(
                "MARKET_DISCOVERY_METADATA_EVIDENCE_INCOMPLETE",
                "Corrected video count does not match the accepted dataset.",
                409,
            )
        tables: dict[str, tuple[list[str], list[dict[str, Any]]]] = {}
        excluded = {
            "videos.csv",
            "data_dictionary.csv",
            "missing_data.csv",
        }
        for path in sorted(original_root.glob("*.csv")):
            if path.name in excluded:
                continue
            fields, rows = self._read_csv_table(path)
            tables[path.name] = (fields, rows)
        tables["videos.csv"] = (list(corrected_videos[0]), corrected_videos)
        old_missing_fields, old_missing_rows = self._read_csv_table(
            original_root / "missing_data.csv"
        )
        del old_missing_fields
        all_missing_rows = [*old_missing_rows, *metadata_missing]
        category_present = sum(row["category_state"] == "PRESENT" for row in corrected_videos)
        tags_present = sum(row["tags_state"] == "PRESENT" for row in corrected_videos)
        total_tags = sum(
            int(row["tag_count"]) for row in corrected_videos if row["tag_count"] != ""
        )
        per_channel: list[dict[str, Any]] = []
        channel_titles = {
            row.get("channel_id", ""): row.get("title", "")
            for row in tables.get("channels.csv", ([], []))[1]
        }
        for channel_id in sorted(channel_titles):
            rows = [row for row in corrected_videos if row["channel_id"] == channel_id]
            per_channel.append({
                "canonical_channel_id": channel_id,
                "channel_title": channel_titles[channel_id],
                "videos": len(rows),
                "videos_with_category_id": sum(
                    row["category_state"] == "PRESENT" for row in rows
                ),
                "videos_without_category_id": sum(
                    row["category_state"] != "PRESENT" for row in rows
                ),
                "videos_with_tags": sum(row["tags_state"] == "PRESENT" for row in rows),
                "videos_where_tags_not_returned": sum(
                    row["tags_state"] == "NOT_RETURNED" for row in rows
                ),
                "total_tags_retained": sum(
                    int(row["tag_count"]) for row in rows if row["tag_count"] != ""
                ),
            })
        technical = _json(original_root / "collection_technical.json", {})
        technical["missing_rows"] = all_missing_rows
        technical["correction_reason"] = METADATA_CORRECTION_REASON
        technical["corrects_dataset_id"] = original_dataset_id
        technical["metadata_retention"] = {
            "video_count": len(corrected_videos),
            "videos_with_category_id": category_present,
            "videos_without_category_id": len(corrected_videos) - category_present,
            "videos_with_tags": tags_present,
            "videos_where_tags_not_returned": len(corrected_videos) - tags_present,
            "total_tags_retained": total_tags,
            "per_channel": per_channel,
            "category_title_mapping": (
                "LOCAL_ACCEPTED_MAPPING_ONLY; unresolved titles remain blank"
            ),
        }
        snapshot = self.get_snapshot(plan["candidate_source_snapshot_ids"][0])
        connection_usage = _json(self.manager.root / "connection_usage.json", {})
        quota_presentation = {
            "this_run": {
                "search_queries_requests": int(snapshot.get("search_queries_quota_consumed") or 0),
                "search_queries_units": int(snapshot.get("search_queries_quota_consumed") or 0),
                "standard_requests": int(job.get("official_request_count") or 0),
                "standard_units": int(job.get("standard_quota_consumed") or job.get("quota_units") or 0),
            },
            "connection_lifetime": {
                "requests": int(connection_usage.get("request_count") or 0),
                "legacy_or_cumulative_quota_units": int(
                    connection_usage.get("quota_units") or 0
                ),
                "limitation": (
                    "The lifetime quota counter combines historically different quota semantics "
                    "and is not the cost of this run."
                ),
            },
        }
        correction_source = {
            "source_id": (
                f"bulk_batch:{batch['batch_id']}:{METADATA_CORRECTION_REASON.lower()}"
            ),
            "source_mode": "BULK_URL_SEED",
            "label": "Market Discovery metadata retention correction",
        }
        corrected_dataset_id = deterministic_id(
            "public_dataset", correction_source["source_id"], job_id
        )
        correction = {
            "schema_name": "market_discovery_video_metadata_correction",
            "schema_version": "1.0.0",
            "correction_reason": METADATA_CORRECTION_REASON,
            "plan_id": plan_id,
            "original_dataset_id": original_dataset_id,
            "original_dataset_manifest_sha256": original_manifest_sha256,
            "original_pack_id": plan["market_discovery"]["market_discovery_pack_id"],
            "original_workspace_id": plan["market_discovery"]["market_discovery_workspace_id"],
            "corrected_dataset_id": corrected_dataset_id,
            "corrected_pack_id": None,
            "corrected_workspace_id": None,
            "source_batch_id": batch["batch_id"],
            "source_job_id": job_id,
            "source_snapshot_id": snapshot["snapshot_id"],
            "provider_requests_during_correction": 0,
            "quota_presentation": quota_presentation,
            "metadata_coverage": technical["metadata_retention"],
            "created_at": self.plans._now(),
        }
        corrected_root = (
            self.manager.root / "datasets" / corrected_dataset_id.replace(":", "_")
        )
        if not corrected_root.exists():
            plan_lineage = _json(original_root / "research_plan_lineage.json", {})
            plan_lineage = {
                **plan_lineage,
                "artifact_correction": {
                    "reason": METADATA_CORRECTION_REASON,
                    "parent_dataset_id": original_dataset_id,
                    "source_batch_id": batch["batch_id"],
                    "source_job_id": job_id,
                    "provider_requests": 0,
                },
            }
            self.manager._publish_dataset(
                source=correction_source,
                job_id=job_id,
                collected_at=original_dataset["manifest"]["collected_at"],
                tables=tables,
                channel_rows=[],
                video_rows=video_records,
                missing=[str(row.get("reason") or "") for row in all_missing_rows],
                coverage=technical,
                parent_dataset_id=original_dataset_id,
                status="COMPLETED",
                request_budget=int(job.get("request_budget") or 0),
                plan_lineage=plan_lineage,
                extra_files={
                    "metadata_correction.json": _canonical_bytes(correction) + b"\n",
                },
            )
        corrected_detail = self.manager.dataset_detail(corrected_dataset_id)
        correction["corrected_dataset_content_sha256"] = corrected_detail["manifest"][
            "content_sha256"
        ]
        revision_one = self.plans.get_plan(plan_id, 1)
        corrected_pack = self._create_corrected_pack(
            plan=plan,
            revision_one=revision_one,
            snapshot=snapshot,
            dataset_id=corrected_dataset_id,
            correction=correction,
        )
        correction["corrected_pack_id"] = corrected_pack["market_discovery_pack_id"]
        correction["corrected_pack_sha256"] = corrected_pack["pack_sha256"]
        if self.research_modes_manager is None:
            raise PublicDataError(
                "MARKET_DISCOVERY_WORKSPACE_UNAVAILABLE",
                "Research Modes is unavailable.",
                409,
            )
        workspace, _ = self.research_modes_manager.create_market_discovery_workspace({
            "title": f"{plan['title']} - metadata correction",
            "market_discovery_pack_id": corrected_pack["market_discovery_pack_id"],
            "market_discovery_pack_path": self._pack_path(
                corrected_pack["market_discovery_pack_id"]
            ),
            "market_discovery_pack_sha256": corrected_pack["pack_sha256"],
            "selected_dataset_ids": [corrected_dataset_id],
            "selected_public_sources": [
                item["source_label"] for item in plan["selected_sources"]
            ],
            "market_context": {
                "objective": plan["objective_statement"],
                "research_questions": plan["research_questions"],
                "market_scope": plan["market_discovery"]["market_scope"],
                "queries": [
                    item["phrase"]
                    for item in plan["market_discovery"]["search_phrases"]
                ],
                "candidate_count": len(snapshot["items"]),
                "selected_source_count": len(plan["selected_sources"]),
                "public_snapshot_date": snapshot["requested_at"],
                "collection_date": original_dataset["manifest"]["collected_at"],
                "missing_categories": snapshot["missing_field_declarations"],
                "search_queries_used": quota_presentation["this_run"][
                    "search_queries_requests"
                ],
                "standard_quota_used": quota_presentation["this_run"][
                    "standard_units"
                ],
                "collection_review": self._dataset_review(corrected_dataset_id),
                "plan_revisions": [
                    {"plan_id": plan_id, "revision": 1},
                    {"plan_id": plan_id, "revision": 2},
                ],
                "search_snapshot_ids": [snapshot["snapshot_id"]],
                "correction_reason": METADATA_CORRECTION_REASON,
                "corrects_workspace_id": correction["original_workspace_id"],
            },
            "confirmation": WORKSPACE_CONFIRMATION,
        })
        correction["corrected_workspace_id"] = workspace["workspace_id"]
        correction["corrected_workspace_pack_sha256"] = workspace["pack_sha256"]
        validate_no_secret_fields(correction)
        atomic_write_json(correction_path, correction)
        return correction

    def correction_detail(self, plan_id: str) -> dict[str, Any] | None:
        path = self._correction_path(plan_id)
        return _json(path, None) if path.is_file() else None

    def _dataset_review(self, dataset_id: str) -> dict[str, Any]:
        dataset = self.manager.dataset_detail(dataset_id)
        dataset_root = self.manager.root / "datasets" / dataset_id.replace(":", "_")

        def rows(name: str) -> list[dict[str, str]]:
            path = dataset_root / name
            if not path.is_file():
                return []
            with path.open("r", encoding="utf-8", newline="") as handle:
                return list(csv.DictReader(handle))

        channels = rows("channels.csv")
        videos = rows("videos.csv")
        missing_rows = rows("missing_data.csv")
        technical_path = dataset_root / "collection_technical.json"
        technical = (
            json.loads(technical_path.read_text(encoding="utf-8"))
            if technical_path.is_file()
            else {}
        )
        job = next(
            (
                item
                for item in self.manager.list_jobs()
                if item.get("result_dataset_id") == dataset_id
            ),
            {},
        )
        per_channel_technical = {
            str(item.get("canonical_channel_id") or ""): item
            for item in technical.get("per_channel_results", [])
            if isinstance(item, Mapping)
        }
        videos_by_channel: dict[str, int] = {}
        records_with_missing_fields = 0
        category_present = 0
        tags_present = 0
        tags_not_returned = 0
        total_tags = 0
        video_metadata = []
        for video in videos:
            channel_id = str(video.get("channel_id") or "")
            videos_by_channel[channel_id] = videos_by_channel.get(channel_id, 0) + 1
            if any(
                str(video.get(field) or "").strip() == ""
                for field in ("duration_seconds", "views", "likes", "comments")
            ):
                records_with_missing_fields += 1
            category_state = str(
                video.get("category_state") or "NOT_REQUESTED_HISTORICALLY"
            )
            tags_state = str(
                video.get("tags_state") or "NOT_REQUESTED_HISTORICALLY"
            )
            category_present += category_state == "PRESENT"
            tags_present += tags_state == "PRESENT"
            tags_not_returned += tags_state == "NOT_RETURNED"
            tags = []
            if tags_state == "PRESENT":
                try:
                    parsed_tags = json.loads(video.get("tags_json") or "[]")
                    if isinstance(parsed_tags, list):
                        tags = [str(tag) for tag in parsed_tags]
                except json.JSONDecodeError:
                    tags_state = "UNSUPPORTED"
            total_tags += len(tags)
            video_metadata.append({
                "video_id": video.get("video_id"),
                "channel_id": video.get("channel_id"),
                "title": video.get("title"),
                "category_id": video.get("category_id", ""),
                "category_state": category_state,
                "category_title": video.get("category_title", ""),
                "category_title_state": video.get(
                    "category_title_state", "NOT_REQUESTED_HISTORICALLY"
                ),
                "tags": tags,
                "tags_state": tags_state,
            })
        per_channel = []
        for channel in channels:
            channel_id = str(channel.get("channel_id") or "")
            technical_item = per_channel_technical.get(channel_id, {})
            per_channel.append({
                "canonical_channel_id": channel_id,
                "channel_title": str(channel.get("title") or channel_id),
                "candidate_videos": int(technical_item.get("candidate_videos", 0) or 0),
                "complete_public_records": videos_by_channel.get(channel_id, 0),
                "unavailable_records": int(
                    technical_item.get("deleted_private_unavailable", 0) or 0
                ),
                "collection_status": str(
                    technical_item.get("completion_state") or "NOT_RECORDED"
                ),
                "videos_with_category_id": sum(
                    item["channel_id"] == channel_id
                    and item["category_state"] == "PRESENT"
                    for item in video_metadata
                ),
                "videos_with_tags": sum(
                    item["channel_id"] == channel_id
                    and item["tags_state"] == "PRESENT"
                    for item in video_metadata
                ),
                "videos_where_tags_not_returned": sum(
                    item["channel_id"] == channel_id
                    and item["tags_state"] == "NOT_RETURNED"
                    for item in video_metadata
                ),
            })
        counters = technical.get("counters", {})
        manifest = dataset["manifest"]
        return {
            "schema_name": "market_collection_review",
            "schema_version": "1.0.0",
            "dataset_id": dataset_id,
            "selected_source_count": len(channels),
            "successfully_resolved_sources": len(channels),
            "unavailable_sources": int(counters.get("unavailable_resources", 0) or 0),
            "candidate_video_count": int(
                counters.get("candidate_videos_resolved", len(videos)) or 0
            ),
            "complete_public_records": len(videos),
            "records_with_missing_fields": records_with_missing_fields,
            "missing_data_rows": len(missing_rows),
            "official_standard_requests": int(
                job.get("official_request_count", technical.get("official_request_count", 0))
                or 0
            ),
            "standard_quota_consumed": int(
                job.get("standard_quota_consumed", job.get("quota_units", technical.get("quota_units", 0)))
                or 0
            ),
            "retry_count": int(
                job.get("retry_count", technical.get("retry_count", 0)) or 0
            ),
            "collection_status": "COMPLETE"
            if manifest.get("completeness_status") == "COMPLETE"
            else str(manifest.get("completeness_status") or "UNKNOWN"),
            "integrity_status": manifest.get("integrity_status"),
            "observation_range": manifest.get("data_date_range"),
            "collected_at": manifest.get("collected_at"),
            "per_channel": per_channel,
            "metadata_coverage": {
                "videos_with_category_id": category_present,
                "videos_without_category_id": len(videos) - category_present,
                "videos_with_tags": tags_present,
                "videos_where_tags_not_returned": tags_not_returned,
                "videos_not_requested_historically": sum(
                    item["tags_state"] == "NOT_REQUESTED_HISTORICALLY"
                    for item in video_metadata
                ),
                "total_tags_retained": total_tags,
            },
            "video_metadata": video_metadata,
            "known_limitations": [
                "Missing values remain distinct from zero.",
                (
                    "This historical dataset predates category/tag retention."
                    if videos
                    and all(
                        item["category_state"] == "NOT_REQUESTED_HISTORICALLY"
                        for item in video_metadata
                    )
                    else "Category titles remain blank unless an accepted local mapping resolves them."
                ),
                "Public observations do not establish demand, profitability, saturation, or niche quality.",
            ],
        }

    def summary(self, plan_id: str) -> dict[str, Any]:
        latest = self.plans.get_plan(plan_id)
        market = latest["market_discovery"]
        snapshot = None
        if market.get("search_snapshot_identities"):
            snapshot = self.get_snapshot(market["search_snapshot_identities"][0])
        dataset_review = (
            self._dataset_review(latest["resulting_datasets"][0])
            if latest.get("resulting_datasets")
            else None
        )
        correction = self.correction_detail(plan_id)
        corrected_review = (
            self._dataset_review(correction["corrected_dataset_id"])
            if correction
            else None
        )
        return {
            "plan": latest,
            "discovery_revision": self.plans.get_plan(plan_id, 1),
            "snapshot": snapshot,
            "pack": self.pack_detail(market["market_discovery_pack_id"]) if market.get("market_discovery_pack_id") else None,
            "workspace_id": market.get("market_discovery_workspace_id"),
            "collection_review": dataset_review,
            "correction": correction,
            "corrected_collection_review": corrected_review,
            "corrected_pack": (
                self.pack_detail(correction["corrected_pack_id"])
                if correction and correction.get("corrected_pack_id")
                else None
            ),
        }

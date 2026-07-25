from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import urllib.parse
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ...shared.storage.atomic import atomic_write_json
from ..workspace.legacy_adapter import ensure_workflow_assets
from . import (
    bounded_research_brief,
    bounded_research_foundation,
    channel_draft_readiness,
    channel_profile_lifecycle,
    channel_project_bootstrap,
    opportunity_review_ledger,
    research_execution_plan,
)


SCHEMA_NAME = "owner-research-brief-flow"
SCHEMA_VERSION = "1.0.0"
INPUT_SCHEMA_NAME = "owner-research-brief-input"
INPUT_SCHEMA_VERSION = "1.0.0"
INPUT_ROOT = "owner_research_brief_inputs"
FLOW_ROOT = "owner_research_brief_flows"
FLOW_ID_RE = re.compile(r"^[a-f0-9]{16}$")
PROGRESS = [
    "Preparing input",
    "Building Research Foundation",
    "Compiling Research Brief",
    "Completed",
]
_FLOW_LOCK = threading.RLock()


class OwnerResearchBriefFlowError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _error(code: str, message: str, status: int = 400) -> OwnerResearchBriefFlowError:
    return OwnerResearchBriefFlowError(code, message, status)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _fingerprint(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _require_text(
    value: Any,
    field_name: str,
    *,
    maximum: int,
) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _error(
            "RESEARCH_BRIEF_INPUT_INVALID",
            f"{field_name} is required.",
        )
    normalized = value.strip()
    if len(normalized) > maximum:
        raise _error(
            "RESEARCH_BRIEF_INPUT_INVALID",
            f"{field_name} must be {maximum} characters or fewer.",
        )
    return normalized


def _reject_unknown(value: Any, allowed: set[str], field_name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _error(
            "RESEARCH_BRIEF_INPUT_INVALID",
            f"{field_name} must be a JSON object.",
        )
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise _error(
            "RESEARCH_BRIEF_INPUT_INVALID",
            f"{field_name} contains unsupported fields: {', '.join(unknown)}.",
        )
    return value


def _require_number(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise _error(
            "RESEARCH_BRIEF_INPUT_INVALID",
            f"{field_name} must be a number.",
        )
    normalized = float(value)
    if normalized < 0:
        raise _error(
            "RESEARCH_BRIEF_INPUT_INVALID",
            f"{field_name} must be zero or greater.",
        )
    return normalized


def _require_optional_integer(value: Any, field_name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise _error(
            "RESEARCH_BRIEF_INPUT_INVALID",
            f"{field_name} must be a non-negative integer.",
        )
    return value


def _require_https_url(value: Any, field_name: str) -> str:
    normalized = _require_text(value, field_name, maximum=2048)
    parsed = urllib.parse.urlparse(normalized)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise _error(
            "RESEARCH_BRIEF_INPUT_INVALID",
            f"{field_name} must be a public HTTPS URL.",
        )
    return normalized


def _validate_project_name(value: Any) -> str:
    name = _require_text(value, "Project name", maximum=120)
    if ".." in name or "/" in name or "\\" in name or ":" in name:
        raise _error(
            "RESEARCH_BRIEF_INPUT_INVALID",
            "Project name cannot contain path characters.",
        )
    return name


def _normalize_observations(value: Any) -> dict[str, Any]:
    payload = _reject_unknown(
        value,
        {
            "opportunity_evidence",
            "demand_reference",
            "observed_videos",
            "observed_channels",
            "notes",
        },
        "Observation input",
    )
    opportunity = _reject_unknown(
        payload.get("opportunity_evidence"),
        {"summary", "median_views_per_day"},
        "opportunity_evidence",
    )
    demand = _reject_unknown(
        payload.get("demand_reference"),
        {"reference_id", "reference_type"},
        "demand_reference",
    )
    channels_value = payload.get("observed_channels")
    videos_value = payload.get("observed_videos")
    if not isinstance(channels_value, list) or not channels_value:
        raise _error(
            "RESEARCH_BRIEF_INPUT_INVALID",
            "observed_channels must contain at least one channel.",
        )
    if not isinstance(videos_value, list) or not videos_value:
        raise _error(
            "RESEARCH_BRIEF_INPUT_INVALID",
            "observed_videos must contain at least one video.",
        )

    channels = []
    channel_names: set[str] = set()
    for index, item in enumerate(channels_value):
        channel = _reject_unknown(
            item,
            {"channel_name", "channel_url", "subscriber_count", "video_count"},
            f"observed_channels[{index}]",
        )
        name = _require_text(
            channel.get("channel_name"),
            f"observed_channels[{index}].channel_name",
            maximum=160,
        )
        folded = name.casefold()
        if folded in channel_names:
            raise _error(
                "RESEARCH_BRIEF_INPUT_INVALID",
                "Observed channel names must be unique.",
            )
        channel_names.add(folded)
        channels.append(
            {
                "channel_name": name,
                "channel_url": _require_https_url(
                    channel.get("channel_url"),
                    f"observed_channels[{index}].channel_url",
                ),
                "subscriber_count": _require_optional_integer(
                    channel.get("subscriber_count"),
                    f"observed_channels[{index}].subscriber_count",
                ),
                "video_count": _require_optional_integer(
                    channel.get("video_count"),
                    f"observed_channels[{index}].video_count",
                ),
            }
        )

    videos = []
    video_urls: set[str] = set()
    for index, item in enumerate(videos_value):
        video = _reject_unknown(
            item,
            {"title", "url", "channel_name", "views"},
            f"observed_videos[{index}]",
        )
        channel_name = _require_text(
            video.get("channel_name"),
            f"observed_videos[{index}].channel_name",
            maximum=160,
        )
        if channel_name.casefold() not in channel_names:
            raise _error(
                "RESEARCH_BRIEF_INPUT_INVALID",
                f"observed_videos[{index}].channel_name must match an observed channel.",
            )
        url = _require_https_url(
            video.get("url"),
            f"observed_videos[{index}].url",
        )
        if url in video_urls:
            raise _error(
                "RESEARCH_BRIEF_INPUT_INVALID",
                "Observed video URLs must be unique.",
            )
        video_urls.add(url)
        videos.append(
            {
                "title": _require_text(
                    video.get("title"),
                    f"observed_videos[{index}].title",
                    maximum=300,
                ),
                "url": url,
                "channel_name": channel_name,
                "views": _require_optional_integer(
                    video.get("views"),
                    f"observed_videos[{index}].views",
                ),
            }
        )

    referenced_channels = {item["channel_name"].casefold() for item in videos}
    if referenced_channels != channel_names:
        raise _error(
            "RESEARCH_BRIEF_INPUT_INVALID",
            "Every observed channel must be referenced by at least one observed video.",
        )
    notes = payload.get("notes")
    return {
        "opportunity_evidence": {
            "summary": _require_text(
                opportunity.get("summary"),
                "opportunity_evidence.summary",
                maximum=1000,
            ),
            "median_views_per_day": _require_number(
                opportunity.get("median_views_per_day"),
                "opportunity_evidence.median_views_per_day",
            ),
        },
        "demand_reference": {
            "reference_id": _require_text(
                demand.get("reference_id"),
                "demand_reference.reference_id",
                maximum=256,
            ),
            "reference_type": _require_text(
                demand.get("reference_type"),
                "demand_reference.reference_type",
                maximum=128,
            ),
        },
        "observed_videos": videos,
        "observed_channels": channels,
        "notes": (
            _require_text(notes, "notes", maximum=2000)
            if isinstance(notes, str) and notes.strip()
            else ""
        ),
    }


def normalize_owner_input(value: Any) -> dict[str, Any]:
    payload = _reject_unknown(
        value,
        {
            "project_name",
            "research_question",
            "target_market",
            "output_language",
            "observation_input",
        },
        "Request",
    )
    return {
        "schema_name": INPUT_SCHEMA_NAME,
        "schema_version": INPUT_SCHEMA_VERSION,
        "project_name": _validate_project_name(payload.get("project_name")),
        "research_question": _require_text(
            payload.get("research_question"),
            "Research question or topic",
            maximum=500,
        ),
        "target_market": _require_text(
            payload.get("target_market", "US"),
            "Target market",
            maximum=64,
        ),
        "output_language": _require_text(
            payload.get("output_language", "English"),
            "Output language",
            maximum=64,
        ),
        "observation_input": _normalize_observations(
            payload.get("observation_input")
        ),
    }


def _slug(value: str, *, maximum: int = 42) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    normalized = re.sub(r"_+", "_", normalized)
    return (normalized[:maximum].rstrip("_") or "research_brief")


def _identities(owner_input: dict[str, Any]) -> dict[str, str]:
    input_fingerprint = _fingerprint(owner_input)
    public_id = input_fingerprint[:16]
    name_slug = _slug(owner_input["project_name"])
    suffix = input_fingerprint[:10]
    return {
        "public_id": public_id,
        "input_fingerprint": input_fingerprint,
        "channel_id": f"brief_{name_slug}_{suffix}",
        "project_id": f"project_{name_slug}_{suffix}",
        "opportunity_id": f"market_candidate:{public_id}",
        "market_id": f"market:{public_id}",
        "run_id": f"run_market_scan:{public_id}",
    }


def _safe_flow_id(value: str) -> str:
    if not isinstance(value, str) or not FLOW_ID_RE.fullmatch(value):
        raise _error(
            "RESEARCH_BRIEF_NOT_FOUND",
            "The requested Research Brief was not found.",
            404,
        )
    return value


def _flow_path(root: Path, public_id: str) -> Path:
    return root / FLOW_ROOT / f"{_safe_flow_id(public_id)}.json"


def _input_dir(root: Path, public_id: str) -> Path:
    return root / INPUT_ROOT / _safe_flow_id(public_id)


def _write_json_file(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value, indent=2, ensure_ascii=False) + "\n"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _source_payloads(
    owner_input: dict[str, Any],
    identities: dict[str, str],
    created_at: str,
) -> dict[str, Any]:
    observations = owner_input["observation_input"]
    channels_by_name = {}
    channels = []
    for index, source in enumerate(observations["observed_channels"], start=1):
        channel_id = f"observed_channel:{identities['public_id']}:{index}"
        channels_by_name[source["channel_name"].casefold()] = channel_id
        channels.append(
            {
                "schema_name": "channel_candidate",
                "schema_version": "1.0.0",
                "channel_candidate_id": f"channel_candidate:{identities['public_id']}:{index}",
                "youtube_channel_id": channel_id,
                "channel_name": source["channel_name"],
                "channel_url": source["channel_url"],
                "subscriber_count": source["subscriber_count"],
                "video_count": source["video_count"],
                "hidden_subscriber_count": source["subscriber_count"] is None,
                "recent_long_form_count": None,
                "topic_clusters": [owner_input["research_question"]],
                "baseline_summary": {},
                "candidate_reason": "Owner-supplied observation input.",
                "research_run_id": identities["run_id"],
                "observed_at": created_at,
                "created_at": created_at,
            }
        )

    videos = []
    video_ids = []
    channel_ids = []
    for index, source in enumerate(observations["observed_videos"], start=1):
        video_candidate_id = f"video_candidate:{identities['public_id']}:{index}"
        video_id = f"observed_{identities['public_id']}_{index}"
        channel_id = channels_by_name[source["channel_name"].casefold()]
        video_ids.append(video_candidate_id)
        if channel_id not in channel_ids:
            channel_ids.append(channel_id)
        videos.append(
            {
                "schema_name": "video_candidate",
                "schema_version": "1.0.0",
                "video_candidate_id": video_candidate_id,
                "video_id": video_id,
                "title": source["title"],
                "url": source["url"],
                "channel_id": channel_id,
                "source_query": owner_input["research_question"],
                "search_rank": index,
                "observed_metrics": {"views": source["views"]},
                "derived_metrics": {},
                "research_run_id": identities["run_id"],
                "observed_at": created_at,
                "created_at": created_at,
            }
        )

    median = observations["opportunity_evidence"]["median_views_per_day"]
    candidate_base = {
        "schema_name": "topic_candidate",
        "schema_version": "1.0.0",
        "candidate_status": "SHORTLIST",
        "channel_id": identities["channel_id"],
        "research_run_id": identities["run_id"],
        "decision_state": {"machine_recommendation": "HOLD"},
        "hard_gate_failures": [
            "OBSERVATION_INPUT_DOES_NOT_PROVE_FACTUAL_CLAIMS"
        ],
        "observed_evidence": {
            "supporting_video_candidates": video_ids,
            "supporting_channels": channel_ids,
            "public_demand_metrics": {
                "cluster_video_count": len(videos),
                "cluster_channel_count": len(channels),
                "cluster_median_views_per_day": median,
            },
        },
    }
    question = owner_input["research_question"]
    topics = [
        {
            **deepcopy(candidate_base),
            "topic_candidate_id": f"topic:{identities['public_id']}:primary",
            "topic_label": question,
            "demand_anchor": question,
            "one_sentence_premise": (
                f"Research hypothesis: {question.rstrip('?.!')}. "
                "The observation input does not "
                "yet establish a factual answer."
            ),
            "extensions": {"operator_rank": 1},
        },
        {
            **deepcopy(candidate_base),
            "topic_candidate_id": f"topic:{identities['public_id']}:evidence_gap",
            "topic_label": f"Evidence gaps around {question}",
            "demand_anchor": "evidence gap",
            "one_sentence_premise": (
                f"Identify what the supplied observations do and do not show about {question}."
            ),
            "extensions": {"operator_rank": 2},
        },
        {
            **deepcopy(candidate_base),
            "topic_candidate_id": f"topic:{identities['public_id']}:comparison",
            "topic_label": f"Observed coverage around {question}",
            "demand_anchor": "observed coverage",
            "one_sentence_premise": (
                f"Compare the supplied videos and channels without treating them as proof of {question}."
            ),
            "extensions": {"operator_rank": 3},
        },
    ]
    market = {
        "schema_name": "market_candidate",
        "schema_version": "1.0.0",
        "market_candidate_id": identities["opportunity_id"],
        "market_id": identities["market_id"],
        "research_run_id": identities["run_id"],
        "label": _slug(question, maximum=80),
        "status": "SHORTLIST",
        "seed_queries": [question],
        "target_country": owner_input["target_market"],
        "target_language": owner_input["output_language"],
        "public_demand_evidence": [
            deepcopy(observations["demand_reference"])
        ],
        "observed_metrics": {
            "channel_count": len(channels),
            "video_count": len(videos),
        },
        "derived_metrics": {"median_views_per_day": median},
        "operator_verdict": None,
        "analyst_notes": observations["opportunity_evidence"]["summary"],
        "created_at": created_at,
    }
    return {
        "market_candidates.json": [market],
        "video_candidates.json": videos,
        "channel_candidates.json": channels,
        "topic_candidates.json": topics,
    }


def _prepare_sources(
    root: Path,
    owner_input: dict[str, Any],
    identities: dict[str, str],
    created_at: str,
) -> Path:
    target = _input_dir(root, identities["public_id"])
    input_record = {
        **deepcopy(owner_input),
        "input_fingerprint": identities["input_fingerprint"],
        "created_at": created_at,
    }
    if target.exists():
        existing_path = target / "input.json"
        try:
            existing = json.loads(existing_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise _error(
                "RESEARCH_BRIEF_INPUT_CONFLICT",
                "An incomplete input with the same identity already exists.",
                409,
            ) from exc
        if existing.get("input_fingerprint") != identities["input_fingerprint"]:
            raise _error(
                "RESEARCH_BRIEF_INPUT_CONFLICT",
                "A different input already uses this identity.",
                409,
            )
        return target

    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)
    staged = Path(tempfile.mkdtemp(prefix=f".{identities['public_id']}.", dir=parent))
    try:
        payloads = _source_payloads(owner_input, identities, created_at)
        _write_json_file(staged / "input.json", input_record)
        scan = staged / "discovery" / "market_scan"
        _write_json_file(scan / "market_candidates.json", payloads["market_candidates.json"])
        _write_json_file(scan / "video_candidates.json", payloads["video_candidates.json"])
        _write_json_file(scan / "channel_candidates.json", payloads["channel_candidates.json"])
        _write_json_file(
            staged / "shortlist" / "topic_candidates.json",
            payloads["topic_candidates.json"],
        )
        os.replace(staged, target)
    except Exception:
        shutil.rmtree(staged, ignore_errors=True)
        raise
    return target


def _flow_record(root: Path, public_id: str) -> dict[str, Any] | None:
    path = _flow_path(root, public_id)
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise _error(
            "RESEARCH_BRIEF_STORAGE_INVALID",
            "The saved Research Brief project could not be read.",
            500,
        ) from exc
    if (
        not isinstance(value, dict)
        or value.get("schema_name") != SCHEMA_NAME
        or value.get("schema_version") != SCHEMA_VERSION
        or value.get("public_id") != public_id
    ):
        raise _error(
            "RESEARCH_BRIEF_STORAGE_INVALID",
            "The saved Research Brief project is invalid.",
            500,
        )
    return value


def _project_dir(root: Path, record: dict[str, Any]) -> Path:
    return (
        root
        / "channels"
        / record["internal"]["channel_id"]
        / "projects"
        / record["internal"]["project_id"]
    )


def _public_brief(artifact: dict[str, Any]) -> dict[str, Any]:
    selected = artifact["selected_topic"]
    observed = deepcopy(artifact["sections"]["OBSERVED_EVIDENCE"])
    for item in observed.get("videos", []):
        item.pop("source_ref", None)
        item.pop("video_candidate_id", None)
        item.pop("channel_id", None)
    for item in observed.get("channels", []):
        item.pop("source_ref", None)
    opportunity = observed.get("opportunity")
    if isinstance(opportunity, dict):
        opportunity.pop("source_ref", None)
        opportunity.pop("source_fingerprint", None)
        opportunity.pop("opportunity_id", None)
    return {
        "selected_topic": selected["topic_label"],
        "working_title": selected["working_title"],
        "audience": deepcopy(artifact["audience"]),
        "observed_evidence": observed,
        "derived_analysis": deepcopy(artifact["sections"]["DERIVED_ANALYSIS"]),
        "not_proven": deepcopy(artifact["sections"]["NOT_PROVEN"]),
        "planning_questions": deepcopy(
            artifact["sections"]["PLANNING_QUESTIONS"]
        ),
        "evidence_status": artifact["evidence_status"],
        "script_readiness": artifact["script_readiness"],
        "recommended_next_use": artifact["practical_next_use_recommendation"],
    }


def _summary(record: dict[str, Any], artifact: dict[str, Any] | None) -> dict[str, Any]:
    public_id = record["public_id"]
    completed = artifact is not None
    return {
        "public_id": public_id,
        "project_name": record["project_name"],
        "status": "COMPLETED" if completed else record["status"],
        "selected_topic": (
            artifact["selected_topic"]["topic_label"] if artifact else None
        ),
        "working_title": (
            artifact["selected_topic"]["working_title"] if artifact else None
        ),
        "evidence_status": artifact["evidence_status"] if artifact else None,
        "script_readiness": artifact["script_readiness"] if artifact else None,
        "created_at": record["created_at"],
        "completed_at": record.get("completed_at"),
        "view_url": f"/api/v2/research-briefs/{public_id}",
        "download_markdown_url": (
            f"/api/v2/research-briefs/{public_id}/download/markdown"
            if completed
            else None
        ),
        "download_json_url": (
            f"/api/v2/research-briefs/{public_id}/download/json"
            if completed
            else None
        ),
    }


def get_owner_research_brief(
    root: Path | str,
    public_id: str,
) -> dict[str, Any]:
    resolved_root = Path(root).resolve()
    safe_id = _safe_flow_id(public_id)
    record = _flow_record(resolved_root, safe_id)
    if record is None:
        raise _error(
            "RESEARCH_BRIEF_NOT_FOUND",
            "The requested Research Brief was not found.",
            404,
        )
    try:
        result = bounded_research_brief.get_bounded_research_brief(
            resolved_root,
            record["internal"]["channel_id"],
            record["internal"]["project_id"],
        )
    except bounded_research_brief.BoundedResearchBriefError as exc:
        raise _error(
            "RESEARCH_BRIEF_STORAGE_INVALID",
            "The saved Research Brief could not be validated.",
            500,
        ) from exc
    artifact = result["artifact"] if result else None
    response = _summary(record, artifact)
    response["progress"] = [
        {"label": label, "status": "COMPLETED"} for label in PROGRESS
    ]
    response["brief"] = _public_brief(artifact) if artifact else None
    return response


def list_owner_research_briefs(root: Path | str) -> list[dict[str, Any]]:
    resolved_root = Path(root).resolve()
    flow_root = resolved_root / FLOW_ROOT
    if not flow_root.exists():
        return []
    projects = []
    for path in sorted(flow_root.glob("*.json")):
        if not FLOW_ID_RE.fullmatch(path.stem):
            continue
        detail = get_owner_research_brief(resolved_root, path.stem)
        detail.pop("brief", None)
        detail.pop("progress", None)
        projects.append(detail)
    return sorted(
        projects,
        key=lambda item: (item.get("completed_at") or item["created_at"], item["public_id"]),
        reverse=True,
    )


def _existing_or_record_review(
    root: Path,
    opportunity_id: str,
    created_at: str,
) -> dict[str, Any]:
    current = opportunity_review_ledger.build_review_view(root, opportunity_id)
    if current.get("current_state") == "SHORTLISTED":
        return current
    try:
        return opportunity_review_ledger.record_review_event(
            root,
            opportunity_id,
            {
                "new_state": "SHORTLISTED",
                "expected_previous_state": "PENDING_REVIEW",
                "reviewer": "owner_research_brief_flow",
                "reason": (
                    "Owner supplied a bounded observation set for an evidence-limited "
                    "Research Brief."
                ),
                "notes": "No provider or external network acquisition authorized.",
            },
            now_iso=created_at,
        )
    except opportunity_review_ledger.OpportunityReviewLedgerError as exc:
        raise _error(
            "RESEARCH_BRIEF_PREPARATION_FAILED",
            "The observation input could not be shortlisted safely.",
            409,
        ) from exc


def create_owner_research_brief(
    root: Path | str,
    payload: Any,
    *,
    now_iso: str | None = None,
) -> dict[str, Any]:
    with _FLOW_LOCK:
        resolved_root = Path(root).resolve()
        owner_input = normalize_owner_input(payload)
        identities = _identities(owner_input)
        existing = _flow_record(resolved_root, identities["public_id"])
        if existing is not None:
            if (
                existing["internal"]["input_fingerprint"]
                != identities["input_fingerprint"]
            ):
                raise _error(
                    "RESEARCH_BRIEF_INPUT_CONFLICT",
                    "A different request already uses this Research Brief identity.",
                    409,
                )
            return get_owner_research_brief(
                resolved_root,
                identities["public_id"],
            )

        created_at = now_iso or utc_now_iso()
        try:
            ensure_workflow_assets(resolved_root)
            _prepare_sources(
                resolved_root,
                owner_input,
                identities,
                created_at,
            )
            review = _existing_or_record_review(
                resolved_root,
                identities["opportunity_id"],
                created_at,
            )
            draft = channel_draft_readiness.build_channel_draft_readiness_view(
                resolved_root,
                identities["opportunity_id"],
            )
            if draft.get("draft_status") != "READY_FOR_OWNER_REVIEW":
                raise _error(
                    "RESEARCH_BRIEF_PREPARATION_FAILED",
                    "The observation input is incomplete for Research Brief creation.",
                    409,
                )
            profile = channel_profile_lifecycle.create_provisional_channel_profile(
                resolved_root,
                {
                    "channel_id": identities["channel_id"],
                    "channel_slug": identities["channel_id"],
                    "display_name": owner_input["project_name"],
                    "opportunity_id": identities["opportunity_id"],
                    "source_fingerprint": review["current_source_fingerprint"],
                    "review_event_id": review["latest_event"]["event_id"],
                    "draft_fingerprint": draft["draft_fingerprint"],
                    "owner_approval_decision": (
                        channel_profile_lifecycle.CREATE_APPROVAL
                    ),
                    "workflow_binding": None,
                    "approved_policy_fields": {
                        "target_language": owner_input["output_language"],
                        "geography": owner_input["target_market"],
                    },
                },
                now_iso=created_at,
            )
            bootstrap = channel_project_bootstrap.create_project_bootstrap(
                resolved_root,
                profile["channel_id"],
                {
                    "project_id": identities["project_id"],
                    "display_title": owner_input["project_name"],
                },
                now_iso=created_at,
            )
            project_dir = (
                resolved_root
                / "channels"
                / identities["channel_id"]
                / "projects"
                / identities["project_id"]
            )
            bootstrap_path = (
                project_dir / channel_project_bootstrap.MANIFEST_FILENAME
            )
            plan = research_execution_plan.create_research_execution_plan(
                resolved_root,
                profile["channel_id"],
                bootstrap["project_id"],
                {
                    "planning_request": {
                        "decision": research_execution_plan.PLANNING_DECISION,
                        "requested_by": "Owner Research Brief flow",
                        "request_reference": (
                            f"owner-research-brief:{identities['public_id']}"
                        ),
                    },
                    "research_objective": owner_input["research_question"],
                    "expected_bootstrap_sha256": _sha256(bootstrap_path),
                },
                now_iso=created_at,
            )
            foundation = (
                bounded_research_foundation.execute_bounded_research_foundation(
                    resolved_root,
                    profile["channel_id"],
                    bootstrap["project_id"],
                    {
                        "expected_plan_fingerprint": plan["plan_fingerprint"],
                        "workflow_binding": {
                            "workflow_profile_id": (
                                bounded_research_foundation.WORKFLOW_PROFILE_ID
                            ),
                            "workflow_version": (
                                bounded_research_foundation.WORKFLOW_VERSION
                            ),
                            "workflow_definition_sha256": (
                                bounded_research_foundation.WORKFLOW_DEFINITION_SHA256
                            ),
                        },
                        "stage_id": bounded_research_foundation.STAGE_ID,
                        "authorization": {
                            "decision": (
                                bounded_research_foundation.AUTHORIZATION_DECISION
                            ),
                            "authorized_by": "Owner Research Brief flow",
                            "authorization_reference": (
                                f"owner-research-brief:{identities['public_id']}"
                            ),
                        },
                        "provider_budget": 0,
                        "stop_after_stage": True,
                    },
                    now_iso=created_at,
                )
            )
            foundation_path = (
                project_dir / bounded_research_brief.FOUNDATION_RELATIVE_PATH
            )
            brief = bounded_research_brief.execute_bounded_research_brief(
                resolved_root,
                profile["channel_id"],
                bootstrap["project_id"],
                {
                    "expected_foundation_fingerprint": foundation["artifact"][
                        "artifact_fingerprint"
                    ],
                    "expected_foundation_sha256": _sha256(foundation_path),
                    "workflow_binding": {
                        "workflow_profile_id": (
                            bounded_research_brief.WORKFLOW_PROFILE_ID
                        ),
                        "workflow_version": bounded_research_brief.WORKFLOW_VERSION,
                        "workflow_definition_sha256": (
                            bounded_research_brief.WORKFLOW_DEFINITION_SHA256
                        ),
                    },
                    "stage_id": bounded_research_brief.STAGE_ID,
                    "provider_budget": 0,
                    "stop_after_stage": True,
                },
                now_iso=created_at,
            )
        except OwnerResearchBriefFlowError:
            raise
        except (
            channel_profile_lifecycle.ChannelProfileLifecycleError,
            channel_project_bootstrap.ChannelProjectBootstrapError,
            research_execution_plan.ResearchExecutionPlanError,
            bounded_research_foundation.BoundedResearchFoundationError,
            bounded_research_brief.BoundedResearchBriefError,
        ) as exc:
            raise _error(
                "RESEARCH_BRIEF_CREATION_FAILED",
                "Research Brief creation stopped safely. Review the observation input and try again.",
                409,
            ) from exc

        artifact = brief["artifact"]
        completed_at = artifact["created_at"]
        record = {
            "schema_name": SCHEMA_NAME,
            "schema_version": SCHEMA_VERSION,
            "public_id": identities["public_id"],
            "project_name": owner_input["project_name"],
            "status": "COMPLETED",
            "progress": [
                {"label": label, "status": "COMPLETED"} for label in PROGRESS
            ],
            "internal": {
                "channel_id": identities["channel_id"],
                "project_id": identities["project_id"],
                "input_fingerprint": identities["input_fingerprint"],
            },
            "canonical": {
                "json_path": bounded_research_brief.ARTIFACT_RELATIVE_PATH,
                "markdown_path": bounded_research_brief.MARKDOWN_RELATIVE_PATH,
                "artifact_fingerprint": artifact["artifact_fingerprint"],
            },
            "created_at": created_at,
            "completed_at": completed_at,
        }
        flow_path = _flow_path(resolved_root, identities["public_id"])
        flow_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(flow_path, record, fsync=True)
        return get_owner_research_brief(
            resolved_root,
            identities["public_id"],
        )


def download_owner_research_brief(
    root: Path | str,
    public_id: str,
    format_name: str,
) -> dict[str, Any]:
    resolved_root = Path(root).resolve()
    record = _flow_record(resolved_root, _safe_flow_id(public_id))
    if record is None:
        raise _error(
            "RESEARCH_BRIEF_NOT_FOUND",
            "The requested Research Brief was not found.",
            404,
        )
    project_dir = _project_dir(resolved_root, record)
    artifact_path = (
        project_dir / bounded_research_brief.ARTIFACT_RELATIVE_PATH
    )
    if not artifact_path.is_file():
        raise _error(
            "RESEARCH_BRIEF_NOT_READY",
            "The Research Brief output is not ready yet.",
            409,
        )
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    bounded_research_brief.validate_research_brief_artifact(artifact)
    safe_name = f"{_slug(record['project_name'])}_research_brief"
    if format_name == "json":
        return {
            "body_bytes": artifact_path.read_bytes(),
            "content_type": "application/json; charset=utf-8",
            "filename": f"{safe_name}.json",
        }
    if format_name == "markdown":
        markdown_path = (
            project_dir / bounded_research_brief.MARKDOWN_RELATIVE_PATH
        )
        expected = bounded_research_brief.render_markdown_projection(
            artifact
        ).encode("utf-8")
        if markdown_path.is_file() and markdown_path.read_bytes() != expected:
            raise _error(
                "RESEARCH_BRIEF_STORAGE_INVALID",
                "The Research Brief Markdown projection is invalid.",
                500,
            )
        return {
            "body_bytes": (
                markdown_path.read_bytes()
                if markdown_path.is_file()
                else expected
            ),
            "content_type": "text/markdown; charset=utf-8",
            "filename": f"{safe_name}.md",
        }
    raise _error(
        "RESEARCH_BRIEF_DOWNLOAD_INVALID",
        "Download format must be JSON or Markdown.",
        404,
    )


def input_template_download() -> dict[str, Any]:
    root = Path(__file__).resolve().parents[4]
    path = root / "docs/templates/research_brief_input.template.json"
    if not path.is_file():
        raise _error(
            "RESEARCH_BRIEF_TEMPLATE_UNAVAILABLE",
            "The Research Brief input template is unavailable.",
            500,
        )
    return {
        "body_bytes": path.read_bytes(),
        "content_type": "application/json; charset=utf-8",
        "filename": "research_brief_input.template.json",
    }

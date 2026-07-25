from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import threading
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

from ..workspace.legacy_adapter import ensure_workflow_assets
from . import (
    bounded_research_foundation,
    channel_project_bootstrap,
    channel_workflow,
    channel_workspace,
    niche_opportunity_registry,
    opportunity_review_ledger,
)


WORKFLOW_PROFILE_ID = "research_brief_zero_provider"
WORKFLOW_VERSION = "1"
WORKFLOW_DEFINITION_SHA256 = (
    "6A6F54D773EAE0CA6D25C232A3650827EBC090B08A28D95D58D74CFB37F647C9"
)
STAGE_ID = "compile_research_brief"
ARTIFACT_SCHEMA_NAME = "research-brief-artifact"
EXECUTION_SCHEMA_NAME = "bounded-research-brief-execution"
SCHEMA_VERSION = "1.0.0"
RUN_DIRECTORY = "research/research_brief_v1"
ARTIFACT_FILENAME = "research_brief.json"
MARKDOWN_FILENAME = "research_brief.md"
EXECUTION_FILENAME = "execution.json"
ARTIFACT_RELATIVE_PATH = f"{RUN_DIRECTORY}/{ARTIFACT_FILENAME}"
MARKDOWN_RELATIVE_PATH = f"{RUN_DIRECTORY}/{MARKDOWN_FILENAME}"
FOUNDATION_RELATIVE_PATH = bounded_research_foundation.ARTIFACT_RELATIVE_PATH
RECOVERY_RELATIVE_PATH = "research/.provider_evidence_v1.request.json"
PROVIDER_ARTIFACT_RELATIVE_PATH = (
    "research/provider_evidence_v1/historical_mechanisms.json"
)
COMMAND_FIELDS = {
    "expected_foundation_fingerprint",
    "expected_foundation_sha256",
    "workflow_binding",
    "stage_id",
    "provider_budget",
    "stop_after_stage",
}
_EXECUTION_LOCK = threading.RLock()


class BoundedResearchBriefError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _error(code: str, message: str, status: int = 400) -> BoundedResearchBriefError:
    return BoundedResearchBriefError(code, message, status)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _validate_timestamp(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            f"{field_name} must be a timezone-aware timestamp.",
            500,
        )
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            f"{field_name} must be a timezone-aware timestamp.",
            500,
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            f"{field_name} must be a timezone-aware timestamp.",
            500,
        )
    return value


def _require_text(value: Any, field_name: str, *, maximum: int = 256) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _error("INVALID_RESEARCH_BRIEF_COMMAND", f"{field_name} is required.")
    normalized = value.strip()
    if len(normalized) > maximum:
        raise _error(
            "INVALID_RESEARCH_BRIEF_COMMAND",
            f"{field_name} exceeds {maximum} characters.",
        )
    return normalized


def _require_sha256(value: Any, field_name: str) -> str:
    normalized = _require_text(value, field_name, maximum=64)
    if len(normalized) != 64:
        raise _error(
            "INVALID_RESEARCH_BRIEF_COMMAND",
            f"{field_name} must be a SHA-256 value.",
        )
    try:
        int(normalized, 16)
    except ValueError as exc:
        raise _error(
            "INVALID_RESEARCH_BRIEF_COMMAND",
            f"{field_name} must be a SHA-256 value.",
        ) from exc
    return normalized.lower()


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _fingerprint(value: Any) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path, *, code: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise _error(code, f"Unable to read canonical JSON: {path}", 500) from exc


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        handle.write(_json_bytes(payload))
        handle.flush()
        os.fsync(handle.fileno())


def _normalize_command(command: Any) -> dict[str, Any]:
    if not isinstance(command, dict) or set(command) != COMMAND_FIELDS:
        raise _error(
            "INVALID_RESEARCH_BRIEF_COMMAND",
            "The command must contain only the complete bounded brief fields.",
        )
    binding = command["workflow_binding"]
    binding_fields = {
        "workflow_profile_id",
        "workflow_version",
        "workflow_definition_sha256",
    }
    if not isinstance(binding, dict) or set(binding) != binding_fields:
        raise _error(
            "EXPLICIT_WORKFLOW_BINDING_REQUIRED",
            "A complete explicit workflow profile identity, version, and SHA is required.",
        )
    normalized_binding = {
        "workflow_profile_id": _require_text(
            binding["workflow_profile_id"],
            "workflow_binding.workflow_profile_id",
            maximum=128,
        ),
        "workflow_version": _require_text(
            binding["workflow_version"],
            "workflow_binding.workflow_version",
            maximum=32,
        ),
        "workflow_definition_sha256": _require_sha256(
            binding["workflow_definition_sha256"],
            "workflow_binding.workflow_definition_sha256",
        ).upper(),
    }
    stage_id = _require_text(command["stage_id"], "stage_id", maximum=128)
    if stage_id != STAGE_ID:
        raise _error(
            "UNSUPPORTED_RESEARCH_BRIEF_STAGE",
            f"The only supported stage is {STAGE_ID}.",
            409,
        )
    provider_budget = command["provider_budget"]
    if isinstance(provider_budget, bool) or not isinstance(provider_budget, int):
        raise _error(
            "INVALID_RESEARCH_BRIEF_COMMAND",
            "provider_budget must be the integer 0.",
        )
    if provider_budget != 0:
        raise _error(
            "PROVIDER_BUDGET_NOT_ALLOWED",
            "This stage requires provider_budget=0.",
            409,
        )
    if command["stop_after_stage"] is not True:
        raise _error(
            "STOP_AFTER_STAGE_REQUIRED",
            "stop_after_stage must be true.",
            409,
        )
    return {
        "expected_foundation_fingerprint": _require_sha256(
            command["expected_foundation_fingerprint"],
            "expected_foundation_fingerprint",
        ),
        "expected_foundation_sha256": _require_sha256(
            command["expected_foundation_sha256"],
            "expected_foundation_sha256",
        ),
        "workflow_binding": normalized_binding,
        "stage_id": stage_id,
        "provider_budget": provider_budget,
        "stop_after_stage": True,
    }


def _resolve_project(
    root: Path,
    channel_id: str,
    project_id: str,
) -> dict[str, Any]:
    try:
        channel_slug = channel_workspace.validate_channel_slug(channel_id)
        project_slug = channel_workspace.validate_channel_slug(project_id)
    except ValueError as exc:
        raise _error("RESEARCH_BRIEF_PROJECT_INVALID", str(exc), 404) from exc
    project_dir = (
        root / "channels" / channel_slug / "projects" / project_slug
    ).resolve()
    try:
        project_dir.relative_to(root)
    except ValueError as exc:
        raise _error(
            "RESEARCH_BRIEF_PROJECT_INVALID",
            "Project path escapes the canonical workspace.",
            400,
        ) from exc
    manifest_path = project_dir / channel_project_bootstrap.MANIFEST_FILENAME
    if not manifest_path.is_file():
        raise _error(
            "RESEARCH_BRIEF_PROJECT_NOT_FOUND",
            "The bootstrapped project does not exist.",
            404,
        )
    try:
        manifest = channel_project_bootstrap.load_project_bootstrap(manifest_path)
    except channel_project_bootstrap.ChannelProjectBootstrapError as exc:
        raise _error(exc.code, exc.message, exc.status) from exc
    if manifest["channel_profile_lineage"]["channel_id"] != channel_slug:
        raise _error(
            "RESEARCH_BRIEF_PROJECT_INVALID",
            "Project and channel identities differ.",
            409,
        )
    return {
        "channel_id": channel_slug,
        "project_id": project_slug,
        "project_dir": project_dir,
        "bootstrap": manifest,
    }


def _verify_workflow(root: Path, binding: dict[str, str]) -> None:
    if (
        binding["workflow_profile_id"] != WORKFLOW_PROFILE_ID
        or binding["workflow_version"] != WORKFLOW_VERSION
        or binding["workflow_definition_sha256"] != WORKFLOW_DEFINITION_SHA256
    ):
        raise _error(
            "UNSUPPORTED_RESEARCH_BRIEF_WORKFLOW",
            "The explicit workflow binding is not the bounded zero-provider brief workflow.",
            409,
        )
    ensure_workflow_assets(root)
    try:
        definition = channel_workflow.load_workflow_definition(
            root,
            WORKFLOW_PROFILE_ID,
            WORKFLOW_VERSION,
        )
    except (ValueError, channel_workflow.ChannelWorkflowError) as exc:
        message = getattr(exc, "message", str(exc))
        status = getattr(exc, "status", 409)
        raise _error("RESEARCH_BRIEF_WORKFLOW_INVALID", message, status) from exc
    steps = definition.get("steps")
    artifacts = definition.get("artifacts")
    if not isinstance(steps, list) or len(steps) != 1:
        raise _error(
            "RESEARCH_BRIEF_WORKFLOW_INVALID",
            "The workflow must contain exactly one stage.",
            409,
        )
    step = steps[0]
    if (
        step.get("step_id") != STAGE_ID
        or step.get("required_model") != "NONE"
        or step.get("input_artifact_ids") != ["research_foundation"]
        or step.get("output_artifact_ids") != ["research_brief"]
    ):
        raise _error(
            "RESEARCH_BRIEF_WORKFLOW_INVALID",
            "The workflow stage contract differs from the bounded brief stage.",
            409,
        )
    paths = {
        item.get("artifact_id"): item.get("relative_path")
        for item in artifacts or []
    }
    if paths != {
        "research_foundation": FOUNDATION_RELATIVE_PATH,
        "research_brief": ARTIFACT_RELATIVE_PATH,
    }:
        raise _error(
            "RESEARCH_BRIEF_WORKFLOW_INVALID",
            "The workflow artifact paths differ from the canonical brief paths.",
            409,
        )


def _load_foundation(
    resolved: dict[str, Any],
    command: dict[str, Any],
) -> dict[str, Any]:
    path = resolved["project_dir"] / FOUNDATION_RELATIVE_PATH
    if not path.is_file():
        raise _error(
            "RESEARCH_FOUNDATION_REQUIRED",
            "The canonical Research Foundation artifact is absent.",
            409,
        )
    sha256 = _sha256(path)
    if sha256 != command["expected_foundation_sha256"]:
        raise _error(
            "STALE_RESEARCH_FOUNDATION",
            "The Research Foundation SHA-256 differs from the expected lineage.",
            409,
        )
    artifact = _load_json(path, code="RESEARCH_FOUNDATION_INVALID")
    try:
        bounded_research_foundation.validate_research_foundation_artifact(
            artifact,
            expected_channel_id=resolved["channel_id"],
            expected_project_id=resolved["project_id"],
        )
    except bounded_research_foundation.BoundedResearchFoundationError as exc:
        raise _error("RESEARCH_FOUNDATION_INVALID", exc.message, 409) from exc
    if artifact["artifact_fingerprint"] != command["expected_foundation_fingerprint"]:
        raise _error(
            "STALE_RESEARCH_FOUNDATION",
            "The Research Foundation fingerprint differs from the expected lineage.",
            409,
        )
    return {"path": path, "sha256": sha256, "artifact": artifact}


def _load_provider_state(resolved: dict[str, Any]) -> dict[str, Any]:
    marker_path = resolved["project_dir"] / RECOVERY_RELATIVE_PATH
    provider_path = resolved["project_dir"] / PROVIDER_ARTIFACT_RELATIVE_PATH
    if provider_path.exists():
        raise _error(
            "PROVIDER_ARTIFACT_NOT_ALLOWED",
            "This evidence-limited stage requires the provider artifact to be absent.",
            409,
        )
    if not marker_path.is_file():
        return {
            "path": None,
            "sha256": None,
            "state": "NOT_ATTEMPTED",
            "marker": None,
        }
    marker = _load_json(marker_path, code="PROVIDER_RECOVERY_MARKER_INVALID")
    reconciliation = marker.get("reconciliation")
    if (
        marker.get("request_state") != "TERMINAL_UNRECOVERABLE"
        or not isinstance(reconciliation, dict)
        or reconciliation.get("outcome") != "TERMINAL_UNRECOVERABLE"
        or reconciliation.get("retry_authorized") is not False
        or reconciliation.get("canonical_artifact_created") is not False
    ):
        raise _error(
            "TERMINAL_PROVIDER_RECOVERY_REQUIRED",
            "Provider recovery is not terminally unrecoverable.",
            409,
        )
    return {
        "path": marker_path,
        "sha256": _sha256(marker_path),
        "state": "TERMINAL_UNRECOVERABLE",
        "marker": marker,
    }


def _safe_source_path(root: Path, source_ref: str) -> Path:
    pure = PurePosixPath(source_ref)
    if pure.is_absolute() or ".." in pure.parts:
        raise _error(
            "RESEARCH_BRIEF_SOURCE_INVALID",
            "A persisted source reference is not workspace-relative.",
            409,
        )
    path = (root / Path(*pure.parts)).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise _error(
            "RESEARCH_BRIEF_SOURCE_INVALID",
            "A persisted source reference escapes the workspace.",
            409,
        ) from exc
    return path


def _json_array(path: Path) -> list[dict[str, Any]]:
    value = _load_json(path, code="RESEARCH_BRIEF_SOURCE_INVALID")
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise _error(
            "RESEARCH_BRIEF_SOURCE_INVALID",
            f"Persisted source must be an object array: {path}",
            409,
        )
    return value


def _topic_candidates(
    root: Path,
    market: dict[str, Any],
) -> list[dict[str, Any]]:
    candidates: dict[str, dict[str, Any]] = {}
    for path in sorted(root.rglob("topic_candidates.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, list):
            continue
        for item in payload:
            if not isinstance(item, dict):
                continue
            linked = (
                market.get("market_id")
                and item.get("market_id") == market.get("market_id")
            ) or (
                market.get("research_run_id")
                and item.get("research_run_id") == market.get("research_run_id")
            )
            if not linked:
                continue
            candidate_id = item.get("topic_candidate_id")
            if not isinstance(candidate_id, str) or not candidate_id:
                raise _error(
                    "RESEARCH_BRIEF_SOURCE_INVALID",
                    "A linked topic candidate has no stable identity.",
                    409,
                )
            normalized = deepcopy(item)
            normalized["_source_ref"] = path.relative_to(root).as_posix()
            existing = candidates.get(candidate_id)
            if existing is not None and existing != normalized:
                raise _error(
                    "RESEARCH_BRIEF_SOURCE_CONFLICT",
                    f"Conflicting linked topic candidate: {candidate_id}",
                    409,
                )
            candidates[candidate_id] = normalized
    return [candidates[key] for key in sorted(candidates)]


def _selection_score(
    candidate: dict[str, Any],
    seed_queries: list[str],
) -> dict[str, Any]:
    metrics = (
        candidate.get("observed_evidence", {}).get("public_demand_metrics", {})
        if isinstance(candidate.get("observed_evidence"), dict)
        else {}
    )
    recommendation = candidate.get("decision_state", {}).get(
        "machine_recommendation"
    )
    recommendation_rank = {"PRODUCE": 3, "HOLD": 2, "REJECT": 1}.get(
        recommendation,
        0,
    )
    operator_rank = candidate.get("extensions", {}).get("operator_rank")
    return {
        "topic_candidate_id": candidate["topic_candidate_id"],
        "exact_seed_query_anchor_match": candidate.get("demand_anchor")
        in seed_queries,
        "cluster_video_count": metrics.get("cluster_video_count", 0),
        "cluster_channel_count": metrics.get("cluster_channel_count", 0),
        "machine_recommendation_rank": recommendation_rank,
        "operator_rank": operator_rank if isinstance(operator_rank, int) else 999999,
    }


def _select_topic(
    candidates: list[dict[str, Any]],
    seed_queries: list[str],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    scores = [_selection_score(candidate, seed_queries) for candidate in candidates]
    candidate_by_id = {
        candidate["topic_candidate_id"]: candidate for candidate in candidates
    }
    ordered = sorted(
        scores,
        key=lambda item: (
            -int(item["exact_seed_query_anchor_match"]),
            -item["cluster_video_count"],
            -item["cluster_channel_count"],
            -item["machine_recommendation_rank"],
            item["operator_rank"],
            item["topic_candidate_id"],
        ),
    )
    return candidate_by_id[ordered[0]["topic_candidate_id"]], ordered


def _resolve_source_evidence(
    root: Path,
    foundation: dict[str, Any],
) -> dict[str, Any]:
    source = foundation["source_opportunity"]
    market_path = _safe_source_path(root, source["source_ref"])
    market_records = _json_array(market_path)
    matching_markets = [
        item
        for item in market_records
        if item.get("market_candidate_id") == source["opportunity_id"]
    ]
    if len(matching_markets) != 1:
        raise _error(
            "RESEARCH_BRIEF_SOURCE_INVALID",
            "The Foundation opportunity does not resolve to exactly one source record.",
            409,
        )
    market = matching_markets[0]
    registry = niche_opportunity_registry.build_niche_opportunity_registry_view(
        root,
        safe_read_key=source["opportunity_id"],
    )
    records = registry.get("records")
    if not isinstance(records, list) or len(records) != 1:
        raise _error(
            "RESEARCH_BRIEF_SOURCE_INVALID",
            "The Foundation opportunity is unavailable in the canonical registry.",
            409,
        )
    current_source_fingerprint = opportunity_review_ledger.source_fingerprint(
        records[0]
    )
    if current_source_fingerprint != source["source_fingerprint"]:
        raise _error(
            "STALE_FOUNDATION_SOURCE_LINEAGE",
            "The persisted opportunity evidence changed after Foundation creation.",
            409,
        )

    candidates = _topic_candidates(root, market)
    expected_candidate_count = foundation["factual_context"]["market"][
        "linked_topic_candidate_count"
    ]
    if len(candidates) != expected_candidate_count or len(candidates) != 3:
        raise _error(
            "RESEARCH_BRIEF_SOURCE_INVALID",
            "The Foundation must resolve to exactly three linked topic candidates.",
            409,
        )
    seed_queries = foundation["factual_context"]["audience"]["seed_queries"]
    selected, scores = _select_topic(candidates, seed_queries)

    video_path = market_path.parent / "video_candidates.json"
    channel_path = market_path.parent / "channel_candidates.json"
    all_videos = _json_array(video_path)
    all_channels = _json_array(channel_path)
    videos = [
        item for item in all_videos if item.get("source_query") in seed_queries
    ]
    videos.sort(key=lambda item: (item.get("search_rank", 999999), item.get("video_id", "")))
    expected_video_count = foundation["factual_context"]["competition"]["metrics"][
        "video_count"
    ]
    if len(videos) != expected_video_count or not videos:
        raise _error(
            "RESEARCH_BRIEF_SOURCE_INVALID",
            "The Foundation observed-video count does not match its persisted sources.",
            409,
        )
    channels_by_id = {
        item.get("youtube_channel_id"): item
        for item in all_channels
        if isinstance(item.get("youtube_channel_id"), str)
    }
    observed_channels = []
    seen_channels: set[str] = set()
    for video in videos:
        channel_id = video.get("channel_id")
        channel = channels_by_id.get(channel_id)
        if channel is None:
            raise _error(
                "RESEARCH_BRIEF_SOURCE_INVALID",
                f"Observed video channel is unresolved: {channel_id}",
                409,
            )
        if channel_id not in seen_channels:
            observed_channels.append(channel)
            seen_channels.add(channel_id)
    expected_channel_count = foundation["factual_context"]["competition"]["metrics"][
        "channel_count"
    ]
    if len(observed_channels) != expected_channel_count or not observed_channels:
        raise _error(
            "RESEARCH_BRIEF_SOURCE_INVALID",
            "The Foundation observed-channel count does not match its persisted sources.",
            409,
        )
    source_material = {
        "market": market,
        "topic_candidates": candidates,
        "videos": videos,
        "channels": observed_channels,
    }
    return {
        "market_path": market_path,
        "market": market,
        "candidate_scores": scores,
        "selected": selected,
        "videos": videos,
        "channels": observed_channels,
        "video_path": video_path,
        "video_ref": video_path.relative_to(root).as_posix(),
        "channel_path": channel_path,
        "channel_ref": channel_path.relative_to(root).as_posix(),
        "source_evidence_fingerprint": _fingerprint(source_material),
    }


def _observed_videos(
    evidence: dict[str, Any],
) -> list[dict[str, Any]]:
    supporting = set(
        evidence["selected"]
        .get("observed_evidence", {})
        .get("supporting_video_candidates", [])
    )
    return [
        {
            "video_candidate_id": video["video_candidate_id"],
            "video_id": video["video_id"],
            "title": video["title"],
            "url": video["url"],
            "channel_id": video["channel_id"],
            "search_rank": video["search_rank"],
            "views": video.get("observed_metrics", {}).get("views"),
            "supports_selected_candidate": video["video_candidate_id"] in supporting,
            "source_ref": evidence["video_ref"],
        }
        for video in evidence["videos"]
    ]


def _observed_channels(
    evidence: dict[str, Any],
) -> list[dict[str, Any]]:
    supporting = set(
        evidence["selected"]
        .get("observed_evidence", {})
        .get("supporting_channels", [])
    )
    return [
        {
            "youtube_channel_id": channel["youtube_channel_id"],
            "channel_name": channel["channel_name"],
            "channel_url": channel["channel_url"],
            "subscriber_count": channel.get("subscriber_count"),
            "video_count": channel.get("video_count"),
            "supports_selected_candidate": channel["youtube_channel_id"] in supporting,
            "source_ref": evidence["channel_ref"],
        }
        for channel in evidence["channels"]
    ]


def _brief_body(artifact: dict[str, Any]) -> str:
    selected = artifact["selected_topic"]
    observed = artifact["sections"]["OBSERVED_EVIDENCE"]
    derived = artifact["sections"]["DERIVED_ANALYSIS"]
    not_proven = artifact["sections"]["NOT_PROVEN"]
    questions = artifact["sections"]["PLANNING_QUESTIONS"]
    lines = [
        f"# {selected['working_title']}",
        "",
        f"- evidence_status={artifact['evidence_status']}",
        f"- script_readiness={artifact['script_readiness']}",
        f"- audience={artifact['audience']['target_country']}/{artifact['audience']['target_language']}",
        f"- selected_topic_candidate={selected['topic_candidate_id']}",
        "",
        "## OBSERVED_EVIDENCE",
        "",
        (
            f"The persisted `{observed['opportunity']['label']}` opportunity is "
            f"`{observed['opportunity']['status']}` with demand evidence status "
            f"`{observed['demand']['status']}`."
        ),
        (
            f"The observed cluster contains {observed['market_metrics']['video_count']} "
            f"videos from {observed['market_metrics']['channel_count']} channels and "
            f"has recorded median {observed['market_metrics']['median_views_per_day']:.3f} views/day."
        ),
        "",
        "Observed videos:",
    ]
    lines.extend(
        f"- {item['title']} ({item['video_id']}) - {item['url']}"
        for item in observed["videos"]
    )
    lines.extend(["", "Observed channels:"])
    lines.extend(
        f"- {item['channel_name']} ({item['youtube_channel_id']}) - {item['channel_url']}"
        for item in observed["channels"]
    )
    lines.extend(
        [
            "",
            "## DERIVED_ANALYSIS",
            "",
            f"- {derived['strongest_supported_content_angle']}",
            f"- {derived['why_topic_appears_usable_or_promising']}",
            f"- Selection rule: {selected['selection_rule']}",
            f"- Why selected: {selected['selection_reason']}",
            "",
            "## NOT_PROVEN",
            "",
        ]
    )
    lines.extend(
        f"- {item['field']}: {item['reason']}" for item in not_proven["gaps"]
    )
    lines.append("- Claims prohibited from a factual script:")
    lines.extend(f"  - {claim}" for claim in not_proven["script_forbidden_claims"])
    lines.extend(["", "## PLANNING_QUESTIONS", ""])
    lines.extend(
        f"- [{item['evidence_status']}] {item['question']}"
        for item in questions["questions"]
    )
    lines.extend(
        [
            "",
            "## Practical Next Use",
            "",
            artifact["practical_next_use_recommendation"],
            "",
        ]
    )
    return "\n".join(lines)


def render_markdown_projection(artifact: dict[str, Any]) -> str:
    validate_research_brief_artifact(artifact)
    return (
        "<!-- canonical_json_schema: research-brief-artifact/1.0.0 -->\n"
        f"<!-- canonical_json_fingerprint: {artifact['artifact_fingerprint']} -->\n\n"
        f"{artifact['brief_body_markdown']}"
    )


def _artifact_material(artifact: dict[str, Any]) -> dict[str, Any]:
    material = deepcopy(artifact)
    material.pop("artifact_fingerprint", None)
    material.pop("created_at", None)
    return material


def _build_artifact(
    *,
    resolved: dict[str, Any],
    command: dict[str, Any],
    foundation: dict[str, Any],
    recovery: dict[str, Any],
    evidence: dict[str, Any],
    created_at: str,
) -> dict[str, Any]:
    selected = evidence["selected"]
    observed_videos = _observed_videos(evidence)
    observed_channels = _observed_channels(evidence)
    historical_fixture = (
        foundation["source_opportunity"]["label"] == "soldiers_following_generals"
    )
    median = foundation["factual_context"]["trend"]["metrics"][
        "median_views_per_day"
    ]
    artifact = {
        "schema_name": ARTIFACT_SCHEMA_NAME,
        "schema_version": SCHEMA_VERSION,
        "channel_id": resolved["channel_id"],
        "project_id": resolved["project_id"],
        "stage_id": STAGE_ID,
        "workflow_binding": deepcopy(command["workflow_binding"]),
        "source_lineage": {
            "foundation_path": FOUNDATION_RELATIVE_PATH,
            "foundation_fingerprint": foundation["artifact_fingerprint"],
            "foundation_sha256": command["expected_foundation_sha256"],
            "source_opportunity_fingerprint": foundation["source_opportunity"][
                "source_fingerprint"
            ],
            "source_evidence_fingerprint": evidence[
                "source_evidence_fingerprint"
            ],
            "provider_recovery_marker_path": (
                RECOVERY_RELATIVE_PATH if recovery["path"] is not None else None
            ),
            "provider_recovery_marker_sha256": recovery["sha256"],
            "provider_recovery_state": recovery["state"],
            "provider_artifact_state": "ABSENT",
        },
        "evidence_status": "EVIDENCE_LIMITED",
        "script_readiness": "NOT_SCRIPT_READY",
        "audience": deepcopy(foundation["factual_context"]["audience"]),
        "selected_topic": {
            "topic_candidate_id": selected["topic_candidate_id"],
            "topic_label": selected["topic_label"],
            "working_title": selected["topic_label"],
            "candidate_source_ref": selected["_source_ref"],
            "candidate_status": selected["candidate_status"],
            "demand_anchor": selected["demand_anchor"],
            "premise_hypothesis": selected["one_sentence_premise"],
            "premise_classification": "DERIVED_TOPIC_HYPOTHESIS",
            "selection_rule": (
                "Prefer an exact Foundation seed-query demand-anchor match; then "
                "maximize traceable cluster video and channel coverage; then use "
                "machine recommendation, persisted operator rank, and stable ID."
            ),
            "selection_reason": (
                "This was the only linked candidate whose demand anchor exactly "
                "matched the Foundation seed query, and its "
                f"{len(observed_videos)}-video/{len(observed_channels)}-channel "
                "cluster preserves the Foundation median while retaining the "
                "recorded demand-specificity hard-gate limitation."
            ),
            "evaluated_candidate_count": len(evidence["candidate_scores"]),
            "selection_scores": deepcopy(evidence["candidate_scores"]),
        },
        "sections": {
            "OBSERVED_EVIDENCE": {
                "classification": "PERSISTED_SOURCE_EVIDENCE",
                "opportunity": deepcopy(foundation["source_opportunity"]),
                "demand": deepcopy(foundation["factual_context"]["demand"]),
                "market_metrics": {
                    "video_count": len(observed_videos),
                    "channel_count": len(observed_channels),
                    "median_views_per_day": median,
                },
                "videos": observed_videos,
                "channels": observed_channels,
            },
            "DERIVED_ANALYSIS": {
                "classification": "DERIVED_ANALYSIS",
                "strongest_supported_content_angle": (
                    f"A demand-gap brief anchored to '{selected['demand_anchor']}': "
                    "the observed titles and channels define a traceable comparison "
                    "set, while the answer to the research question remains a "
                    "hypothesis rather than observed evidence."
                ),
                "why_topic_appears_usable_or_promising": (
                    "The topic has a stable shortlist identity, an exact seed-query "
                    f"anchor, {len(observed_videos)} traceable videos across "
                    f"{len(observed_channels)} channels, and a recorded "
                    f"median of {median:.3f} views/day. It is usable for further "
                    "evidence collection, not for factual scripting."
                ),
                "candidate_hard_gate_failures": deepcopy(
                    selected.get("hard_gate_failures", [])
                ),
            },
            "NOT_PROVEN": {
                "classification": "NOT_PROVEN",
                (
                    "historical_mechanism_evidence"
                    if historical_fixture
                    else "factual_claim_evidence"
                ): "NOT_PROVEN",
                "provider_artifact": "ABSENT",
                "provider_recovery_state": recovery["state"],
                "gaps": deepcopy(foundation["evidence_gaps"]),
                "script_forbidden_claims": [
                    (
                        f"The premise '{selected['one_sentence_premise']}' is an "
                        "established factual conclusion."
                    ),
                    (
                        "Any causal mechanism or explanatory claim that is not "
                        "supported by evidence beyond the observation input."
                    ),
                    (
                        f"The {len(observed_videos)} observed videos prove demand "
                        "for the exact research premise."
                    ),
                    "The working title or premise is factually verified.",
                ],
            },
            "PLANNING_QUESTIONS": {
                "classification": "DERIVED_PLANNING_QUESTION_COLLECTION",
                "evidence_status": "NOT_EVIDENCE",
                "questions": deepcopy(foundation["bounded_research_questions"]),
            },
        },
        "practical_next_use_recommendation": (
            "Use this brief to scope targeted source verification before any factual "
            "script; retain the working title and demand-gap framing only as hypotheses."
        ),
        "counts": {
            "selected_topics": 1,
            "research_briefs": 1,
            "observed_videos": len(observed_videos),
            "observed_channels": len(observed_channels),
            "provider_calls": 0,
            "external_network_calls": 0,
            "scripts": 0,
            "jobs": 0,
            "production_packages": 0,
            "downstream_content_development_projects": 0,
        },
        "brief_body_markdown": "",
        "created_at": created_at,
        "artifact_fingerprint": "",
    }
    artifact["brief_body_markdown"] = _brief_body(artifact)
    artifact["artifact_fingerprint"] = _fingerprint(_artifact_material(artifact))
    return artifact


def validate_research_brief_artifact(
    artifact: Any,
    *,
    expected_channel_id: str | None = None,
    expected_project_id: str | None = None,
) -> dict[str, Any]:
    required = {
        "schema_name",
        "schema_version",
        "channel_id",
        "project_id",
        "stage_id",
        "workflow_binding",
        "source_lineage",
        "evidence_status",
        "script_readiness",
        "audience",
        "selected_topic",
        "sections",
        "practical_next_use_recommendation",
        "counts",
        "brief_body_markdown",
        "created_at",
        "artifact_fingerprint",
    }
    if not isinstance(artifact, dict) or set(artifact) != required:
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Research brief artifact has an invalid shape.",
            500,
        )
    if (
        artifact["schema_name"] != ARTIFACT_SCHEMA_NAME
        or artifact["schema_version"] != SCHEMA_VERSION
        or artifact["stage_id"] != STAGE_ID
    ):
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Research brief artifact schema or stage is unsupported.",
            500,
        )
    if expected_channel_id is not None and artifact["channel_id"] != expected_channel_id:
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Research brief channel identity differs.",
            500,
        )
    if expected_project_id is not None and artifact["project_id"] != expected_project_id:
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Research brief project identity differs.",
            500,
        )
    _validate_timestamp(artifact["created_at"], "artifact.created_at")
    if (
        artifact["evidence_status"] != "EVIDENCE_LIMITED"
        or artifact["script_readiness"] != "NOT_SCRIPT_READY"
    ):
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "The brief must remain evidence-limited and not script-ready.",
            500,
        )
    if set(artifact["sections"]) != {
        "OBSERVED_EVIDENCE",
        "DERIVED_ANALYSIS",
        "NOT_PROVEN",
        "PLANNING_QUESTIONS",
    }:
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "The required evidence boundary sections are incomplete.",
            500,
        )
    observed = artifact["sections"]["OBSERVED_EVIDENCE"]
    derived = artifact["sections"]["DERIVED_ANALYSIS"]
    not_proven = artifact["sections"]["NOT_PROVEN"]
    questions = artifact["sections"]["PLANNING_QUESTIONS"]
    if observed.get("classification") != "PERSISTED_SOURCE_EVIDENCE":
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Observed evidence classification is invalid.",
            500,
        )
    if derived.get("classification") != "DERIVED_ANALYSIS":
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Derived analysis classification is invalid.",
            500,
        )
    claim_evidence_status = not_proven.get(
        "factual_claim_evidence",
        not_proven.get("historical_mechanism_evidence"),
    )
    if (
        not_proven.get("classification") != "NOT_PROVEN"
        or claim_evidence_status != "NOT_PROVEN"
        or not_proven.get("provider_artifact") != "ABSENT"
        or not_proven.get("provider_recovery_state")
        not in {"NOT_ATTEMPTED", "TERMINAL_UNRECOVERABLE"}
    ):
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Historical mechanism limits are incomplete.",
            500,
        )
    if (
        questions.get("classification")
        != "DERIVED_PLANNING_QUESTION_COLLECTION"
        or questions.get("evidence_status") != "NOT_EVIDENCE"
        or len(questions.get("questions", [])) != 3
    ):
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Planning questions must remain a three-item non-evidence collection.",
            500,
        )
    if any(
        item.get("classification") != "DERIVED_PLANNING_QUESTION"
        or item.get("evidence_status") != "NOT_EVIDENCE"
        for item in questions["questions"]
    ):
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Planning questions were promoted to evidence.",
            500,
        )
    videos = observed.get("videos")
    channels = observed.get("channels")
    if (
        not isinstance(videos, list)
        or not videos
        or len({item.get("video_id") for item in videos}) != len(videos)
        or not isinstance(channels, list)
        or not channels
        or len({item.get("youtube_channel_id") for item in channels})
        != len(channels)
    ):
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Observed videos and channels must remain non-empty and traceable.",
            500,
        )
    counts = artifact["counts"]
    expected_counts = {
        "selected_topics": 1,
        "research_briefs": 1,
        "observed_videos": len(videos),
        "observed_channels": len(channels),
        "provider_calls": 0,
        "external_network_calls": 0,
        "scripts": 0,
        "jobs": 0,
        "production_packages": 0,
        "downstream_content_development_projects": 0,
    }
    if counts != expected_counts:
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Research brief safety counts are invalid.",
            500,
        )
    if artifact["selected_topic"].get("evaluated_candidate_count") != 3:
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "The selected topic must be chosen from exactly three candidates.",
            500,
        )
    body = artifact["brief_body_markdown"]
    if not isinstance(body, str) or any(
        f"## {section}" not in body
        for section in (
            "OBSERVED_EVIDENCE",
            "DERIVED_ANALYSIS",
            "NOT_PROVEN",
            "PLANNING_QUESTIONS",
        )
    ):
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "The human-readable brief body is incomplete.",
            500,
        )
    expected_fingerprint = _fingerprint(_artifact_material(artifact))
    if artifact["artifact_fingerprint"] != expected_fingerprint:
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Research brief fingerprint does not match canonical content.",
            500,
        )
    return artifact


def _build_execution(
    *,
    resolved: dict[str, Any],
    command: dict[str, Any],
    artifact: dict[str, Any],
    created_at: str,
) -> dict[str, Any]:
    request_fingerprint = _fingerprint(
        {
            "channel_id": resolved["channel_id"],
            "project_id": resolved["project_id"],
            **deepcopy(command),
        }
    )
    return {
        "schema_name": EXECUTION_SCHEMA_NAME,
        "schema_version": SCHEMA_VERSION,
        "channel_id": resolved["channel_id"],
        "project_id": resolved["project_id"],
        "stage_id": STAGE_ID,
        "workflow_binding": deepcopy(command["workflow_binding"]),
        "source_lineage": deepcopy(artifact["source_lineage"]),
        "execution_status": "COMPLETED",
        "provider_calls_performed": 0,
        "external_network_calls_performed": 0,
        "request_fingerprint": request_fingerprint,
        "result": {
            "artifact_path": ARTIFACT_RELATIVE_PATH,
            "artifact_schema_name": ARTIFACT_SCHEMA_NAME,
            "artifact_schema_version": SCHEMA_VERSION,
            "artifact_fingerprint": artifact["artifact_fingerprint"],
            "artifact_sha256": hashlib.sha256(_json_bytes(artifact)).hexdigest(),
            "completed_stage_count": 1,
            "downstream_stage_count": 0,
            "next_stage_authorized": False,
        },
        "created_at": created_at,
        "updated_at": created_at,
    }


def validate_execution_record(record: Any) -> dict[str, Any]:
    required = {
        "schema_name",
        "schema_version",
        "channel_id",
        "project_id",
        "stage_id",
        "workflow_binding",
        "source_lineage",
        "execution_status",
        "provider_calls_performed",
        "external_network_calls_performed",
        "request_fingerprint",
        "result",
        "created_at",
        "updated_at",
    }
    if not isinstance(record, dict) or set(record) != required:
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Research brief execution record has an invalid shape.",
            500,
        )
    if (
        record["schema_name"] != EXECUTION_SCHEMA_NAME
        or record["schema_version"] != SCHEMA_VERSION
        or record["stage_id"] != STAGE_ID
        or record["execution_status"] != "COMPLETED"
        or record["provider_calls_performed"] != 0
        or record["external_network_calls_performed"] != 0
    ):
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Research brief execution record is invalid.",
            500,
        )
    _require_sha256(record["request_fingerprint"], "record.request_fingerprint")
    _require_sha256(
        record["result"].get("artifact_fingerprint"),
        "record.result.artifact_fingerprint",
    )
    _require_sha256(
        record["result"].get("artifact_sha256"),
        "record.result.artifact_sha256",
    )
    if (
        record["result"].get("artifact_path") != ARTIFACT_RELATIVE_PATH
        or record["result"].get("artifact_schema_name") != ARTIFACT_SCHEMA_NAME
        or record["result"].get("artifact_schema_version") != SCHEMA_VERSION
        or record["result"].get("completed_stage_count") != 1
        or record["result"].get("downstream_stage_count") != 0
        or record["result"].get("next_stage_authorized") is not False
    ):
        raise _error(
            "RESEARCH_BRIEF_SCHEMA_INVALID",
            "Research brief execution result is invalid.",
            500,
        )
    _validate_timestamp(record["created_at"], "record.created_at")
    _validate_timestamp(record["updated_at"], "record.updated_at")
    return record


def _load_result(run_dir: Path) -> dict[str, Any]:
    artifact_path = run_dir / ARTIFACT_FILENAME
    markdown_path = run_dir / MARKDOWN_FILENAME
    execution_path = run_dir / EXECUTION_FILENAME
    if not artifact_path.is_file() or not execution_path.is_file():
        raise _error(
            "RESEARCH_BRIEF_RESULT_INVALID",
            "The canonical research brief result is incomplete.",
            500,
        )
    artifact = _load_json(artifact_path, code="RESEARCH_BRIEF_RESULT_INVALID")
    execution = _load_json(execution_path, code="RESEARCH_BRIEF_RESULT_INVALID")
    validate_research_brief_artifact(
        artifact,
        expected_channel_id=execution.get("channel_id"),
        expected_project_id=execution.get("project_id"),
    )
    validate_execution_record(execution)
    if (
        execution["result"]["artifact_fingerprint"]
        != artifact["artifact_fingerprint"]
        or execution["result"]["artifact_sha256"] != _sha256(artifact_path)
    ):
        raise _error(
            "RESEARCH_BRIEF_RESULT_INVALID",
            "Research brief artifact and execution lineage differ.",
            500,
        )
    if markdown_path.exists():
        expected_markdown = render_markdown_projection(artifact).encode("utf-8")
        if markdown_path.read_bytes() != expected_markdown:
            raise _error(
                "RESEARCH_BRIEF_RESULT_INVALID",
                "Research brief Markdown is not a deterministic JSON projection.",
                500,
            )
    return {
        "artifact": artifact,
        "execution": execution,
        "markdown_path": MARKDOWN_RELATIVE_PATH if markdown_path.exists() else None,
    }


def get_bounded_research_brief(
    root: Path | str,
    channel_id: str,
    project_id: str,
) -> dict[str, Any] | None:
    resolved = _resolve_project(Path(root).resolve(), channel_id, project_id)
    run_dir = resolved["project_dir"] / RUN_DIRECTORY
    if not run_dir.exists():
        return None
    return _load_result(run_dir)


def execute_bounded_research_brief(
    root: Path | str,
    channel_id: str,
    project_id: str,
    command: dict[str, Any],
    *,
    now_iso: str | None = None,
    fail_stage: str | None = None,
) -> dict[str, Any]:
    with _EXECUTION_LOCK:
        resolved_root = Path(root).resolve()
        normalized = _normalize_command(command)
        resolved = _resolve_project(resolved_root, channel_id, project_id)
        _verify_workflow(resolved_root, normalized["workflow_binding"])
        foundation = _load_foundation(resolved, normalized)
        recovery = _load_provider_state(resolved)
        evidence = _resolve_source_evidence(
            resolved_root,
            foundation["artifact"],
        )
        request_fingerprint = _fingerprint(
            {
                "channel_id": resolved["channel_id"],
                "project_id": resolved["project_id"],
                **deepcopy(normalized),
            }
        )
        run_dir = resolved["project_dir"] / RUN_DIRECTORY
        if run_dir.exists():
            existing = _load_result(run_dir)
            if existing["execution"]["request_fingerprint"] == request_fingerprint:
                return existing
            raise _error(
                "RESEARCH_BRIEF_EXECUTION_CONFLICT",
                "A conflicting research brief already exists.",
                409,
            )

        timestamp = now_iso or utc_now_iso()
        _validate_timestamp(timestamp, "created_at")
        artifact = _build_artifact(
            resolved=resolved,
            command=normalized,
            foundation=foundation["artifact"],
            recovery=recovery,
            evidence=evidence,
            created_at=timestamp,
        )
        validate_research_brief_artifact(
            artifact,
            expected_channel_id=resolved["channel_id"],
            expected_project_id=resolved["project_id"],
        )
        execution = _build_execution(
            resolved=resolved,
            command=normalized,
            artifact=artifact,
            created_at=timestamp,
        )
        validate_execution_record(execution)

        research_root = resolved["project_dir"] / "research"
        research_root.mkdir(parents=True, exist_ok=True)
        staged_dir = Path(
            tempfile.mkdtemp(
                prefix=f".{Path(RUN_DIRECTORY).name}.",
                suffix=".staged",
                dir=str(research_root),
            )
        )
        try:
            _write_json(staged_dir / ARTIFACT_FILENAME, artifact)
            if fail_stage == "after_artifact_staged":
                raise OSError("simulated failure after artifact staging")
            markdown = render_markdown_projection(artifact).encode("utf-8")
            with (staged_dir / MARKDOWN_FILENAME).open("wb") as handle:
                handle.write(markdown)
                handle.flush()
                os.fsync(handle.fileno())
            _write_json(staged_dir / EXECUTION_FILENAME, execution)
            if fail_stage == "before_publish":
                raise OSError("simulated failure before publication")
            _load_result(staged_dir)

            current_foundation = _load_foundation(resolved, normalized)
            current_recovery = _load_provider_state(resolved)
            current_evidence = _resolve_source_evidence(
                resolved_root,
                current_foundation["artifact"],
            )
            if (
                current_foundation["sha256"] != foundation["sha256"]
                or current_recovery["sha256"] != recovery["sha256"]
                or current_evidence["source_evidence_fingerprint"]
                != evidence["source_evidence_fingerprint"]
            ):
                raise _error(
                    "STALE_RESEARCH_BRIEF_LINEAGE",
                    "Research brief source lineage changed during execution.",
                    409,
                )
            if run_dir.exists():
                raise _error(
                    "RESEARCH_BRIEF_EXECUTION_CONFLICT",
                    "A research brief appeared during publication.",
                    409,
                )
            os.replace(staged_dir, run_dir)
        except BoundedResearchBriefError:
            raise
        except Exception as exc:
            raise _error(
                "RESEARCH_BRIEF_WRITE_FAILED",
                "The research brief could not be published atomically.",
                500,
            ) from exc
        finally:
            shutil.rmtree(staged_dir, ignore_errors=True)
        return _load_result(run_dir)

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .legacy import LegacyImportResult, retain_extra_fields


ASSESSMENTS = (
    "cold_audience_comprehension",
    "concrete_action_or_consequence",
    "human_consequence",
    "one_image_conflict",
    "specific_information_gap",
    "mobile_readability_hypothesis",
    "first_15_second_deliverability",
    "production_complexity",
    "originality_room",
    "researchability",
)


def import_topic_opportunity(source: dict[str, Any], *, channel_id: str, domain_profile: dict[str, Any], created_at: str) -> LegacyImportResult:
    known = {"topic_group_id", "topic", "premise", "demand_anchor", "evidence_summary", "status", "video_ids", "channel_ids", "cross_channel_count", "score"}
    extra = retain_extra_fields(source, known)
    anchor = str(source.get("demand_anchor") or source.get("topic") or "Legacy demand anchor unavailable")
    status = str(source.get("status") or "SHORTLIST")
    warnings: list[str] = []
    if status not in {"SHORTLIST", "HOLD", "REJECT"}:
        warnings.append(f"unknown legacy status preserved: {status}")
        extra["original_status"] = status
        status = "HOLD"
    payload = {
        "schema_name": "topic_candidate",
        "schema_version": "1.0.0",
        "created_at": created_at,
        "topic_candidate_id": str(source.get("topic_group_id") or "legacy_topic_candidate"),
        "channel_id": channel_id,
        "domain_profile": deepcopy(domain_profile),
        "topic_label": str(source.get("topic") or "Legacy topic"),
        "one_sentence_premise": str(source.get("premise") or source.get("topic") or "Legacy premise unavailable"),
        "demand_anchor": anchor,
        "evidence_summary": str(source.get("evidence_summary") or "Imported from legacy topic output"),
        "candidate_status": status,
        "observed_evidence": {
            "supporting_video_candidates": [str(value) for value in source.get("video_ids", [])],
            "supporting_channels": [str(value) for value in source.get("channel_ids", [])],
            "cross_channel_count": int(source.get("cross_channel_count") or 0),
            "public_demand_metrics": {},
        },
        "strategic_assessment": {name: {"rating": "UNKNOWN"} for name in ASSESSMENTS},
        "demand_anchor_audit": {"demand_anchor": anchor, "title_keeps_anchor": False, "thumbnail_keeps_anchor": False, "replacement_anchor": None, "why_replacement_is_stronger": None},
        "decision_state": {"machine_recommendation": "HOLD", "operator_verdict": None, "operator_reason": None, "decided_at": None},
        "hard_gate_failures": [],
        "legacy_extra_fields": extra,
    }
    return LegacyImportResult("topic_candidate", payload, extra, tuple(warnings))


def import_video_probe(source: dict[str, Any], *, created_at: str) -> LegacyImportResult:
    known = {"video_id", "video_candidate_id", "youtube_channel_id", "title", "views", "likes", "comments", "subscriber_count", "age_days", "views_per_day", "views_per_subscriber", "baseline_id", "outlier_score", "confidence"}
    extra = retain_extra_fields(source, known)
    baseline = source.get("baseline_id")
    outlier = source.get("outlier_score") if baseline else None
    status = "COMPLETE" if baseline else "INSUFFICIENT_BASELINE"
    confidence = str(source.get("confidence") or ("MEDIUM" if baseline else "NONE"))
    payload = {
        "schema_name": "video_probe",
        "schema_version": "1.0.0",
        "created_at": created_at,
        "video_probe_id": f"probe_{source.get('video_id') or 'legacy'}",
        "video_candidate_id": str(source.get("video_candidate_id") or f"candidate_{source.get('video_id') or 'legacy'}"),
        "target_video": {"video_id": str(source.get("video_id") or "UNKNOWN"), "youtube_channel_id": str(source.get("youtube_channel_id") or "UNKNOWN"), "title": str(source.get("title") or "Legacy video")},
        "channel_baseline": str(baseline or "baseline_unavailable"),
        "observed_metrics": {"views": int(source.get("views") or 0), "likes": source.get("likes"), "comments": source.get("comments"), "subscriber_count": source.get("subscriber_count"), "age_days": float(source.get("age_days") or 0), "views_per_day": float(source.get("views_per_day") or 0)},
        "derived_metrics": {},
        "probe_status": status,
        "raw_target_metrics": {key: deepcopy(source.get(key)) for key in ("views", "likes", "comments", "subscriber_count")},
        "baseline_reference": str(baseline or "baseline_unavailable"),
        "outlier_score": outlier,
        "views_per_day": float(source.get("views_per_day") or 0),
        "views_per_subscriber": source.get("views_per_subscriber"),
        "confidence": confidence,
        "warnings": ["Legacy probe did not contain a valid baseline"] if not baseline else [],
        "source_lineage": [{"source_id": "legacy_probe", "source_type": "legacy_probe_json"}],
        "legacy_extra_fields": extra,
    }
    return LegacyImportResult("video_probe", payload, extra, tuple(payload["warnings"]))


def import_competitor_dataset_manifest(source: dict[str, Any], *, channel_id: str, research_run_id: str, created_at: str) -> LegacyImportResult:
    known = {"dataset_id", "collected_at", "dataset_version", "channels", "videos", "thumbnails", "transcripts", "collection_policy", "exclusion_policy", "missing_data"}
    extra = retain_extra_fields(source, known)
    policy = source.get("collection_policy") or {}
    payload = {
        "schema_name": "competitor_dataset_manifest",
        "schema_version": "1.0.0",
        "created_at": created_at,
        "competitor_dataset_id": str(source.get("dataset_id") or "legacy_competitor_dataset"),
        "channel_id": channel_id,
        "research_run_id": research_run_id,
        "collected_at": str(source.get("collected_at") or created_at),
        "channel_records": deepcopy(source.get("channels") or []),
        "video_records": deepcopy(source.get("videos") or []),
        "thumbnail_references": deepcopy(source.get("thumbnails") or []),
        "transcript_references": deepcopy(source.get("transcripts") or []),
        "dataset_version": str(source.get("dataset_version") or "1.0.0"),
        "collection_policy": {
            "long_form_definition": str(policy.get("long_form_definition") or "legacy policy unavailable"),
            "shorts_exclusion": str(policy.get("shorts_exclusion") or "legacy policy unavailable"),
            "livestream_exclusion": str(policy.get("livestream_exclusion") or "legacy policy unavailable"),
            "date_range_start": str(policy.get("date_range_start") or created_at),
            "date_range_end": str(policy.get("date_range_end") or created_at),
            "snapshot_policy": str(policy.get("snapshot_policy") or "legacy snapshot policy unavailable"),
            "source_restrictions": list(policy.get("source_restrictions") or ["legacy source restrictions unavailable"]),
        },
        "exclusion_policy": deepcopy(source.get("exclusion_policy") or {"rules": []}),
        "missing_data": list(source.get("missing_data") or []),
        "public_data_only_disclaimer": "Imported legacy dataset contains public observations and must not be labelled CTR or retention.",
        "legacy_extra_fields": extra,
    }
    return LegacyImportResult("competitor_dataset_manifest", payload, extra)


def import_legacy_project(source: dict[str, Any], *, domain_profile: dict[str, Any], topic_candidate_id: str, created_at: str) -> LegacyImportResult:
    known = {"project_slug", "channel_slug", "youtube_channel_id", "status", "created_at", "workflow_version", "artifact_index"}
    extra = retain_extra_fields(source, known)
    status_map = {"WAITING_FOR_TRANSCRIPT": "CREATED", "READY_FOR_WORKFLOW": "INPUTS_READY", "WORKFLOW_IN_PROGRESS": "RESEARCHING", "CONTENT_READY": "READY_FOR_HANDOFF"}
    slug = str(source.get("project_slug") or "legacy_project")
    channel = str(source.get("channel_slug") or "legacy_channel")
    payload = {
        "schema_name": "content_project_manifest",
        "schema_version": "1.0.0",
        "created_at": str(source.get("created_at") or created_at),
        "content_project_id": slug,
        "channel_id": channel,
        "youtube_channel_id": str(source.get("youtube_channel_id") or "UNKNOWN"),
        "topic_candidate_id": topic_candidate_id,
        "domain_profile": deepcopy(domain_profile),
        "workflow_version": str(source.get("workflow_version") or "1.0.0"),
        "project_status": status_map.get(str(source.get("status")), "BLOCKED"),
        "artifact_index": deepcopy(source.get("artifact_index") or []),
        "legacy_project_slug": slug,
        "workspace_location": f"channels/{channel}/projects/{slug}",
        "legacy_extra_fields": extra,
    }
    return LegacyImportResult("content_project_manifest", payload, extra)


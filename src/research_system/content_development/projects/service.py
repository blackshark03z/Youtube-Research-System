from __future__ import annotations

from pathlib import Path
from typing import Any

from ...shared.schemas.registry import SchemaRegistry
from ...shared.storage.atomic import atomic_write_json
from ...shared.time.utc import UtcClock, parse_utc, to_utc_iso
from ...shared.validation.policies import validate_instance
from ..legacy import channel_projects, channel_workflow
from ..workspace.legacy_adapter import ensure_workflow_assets, latest_channel_binding
from ..workspace.paths import portable_project_location
from .manifest import load_manifest, with_status, write_manifest
from .state import validate_transition


def create_project(
    root: Path | str,
    *,
    channel_slug: str,
    approved_topic: dict[str, Any],
    decision_record: dict[str, Any],
    channel_profile: dict[str, Any],
    domain_profile_reference: dict[str, Any],
    source_video_id: str,
    source_video_url: str,
    source_metadata: dict[str, Any],
    project_name: str | None = None,
    created_at: str | None = None,
    clock: UtcClock | None = None,
    registry: SchemaRegistry | None = None,
) -> dict[str, Any]:
    registry = registry or SchemaRegistry.from_repository()
    validate_instance(registry, "topic_candidate", approved_topic)
    validate_instance(registry, "topic_decision_record", decision_record)
    validate_instance(registry, "channel_profile", channel_profile)
    validate_instance(registry, "domain_profile_reference", domain_profile_reference)
    if decision_record["operator_verdict"] != "PRODUCE":
        raise ValueError("content project requires operator verdict PRODUCE")
    if decision_record["topic_candidate_id"] != approved_topic["topic_candidate_id"]:
        raise ValueError("topic decision identity mismatch")
    if channel_profile["channel_id"] != approved_topic["channel_id"]:
        raise ValueError("channel profile and approved topic do not match")

    ensure_workflow_assets(root)
    workflow_id, workflow_version = latest_channel_binding(root, channel_slug)
    workflow_binding = channel_workflow.resolve_explicit_channel_workflow_binding(
        root, channel_slug, workflow_id, workflow_version
    )
    legacy = channel_projects.create_channel_project(
        root,
        channel_slug,
        source_video_id,
        source_video_url,
        source_metadata,
        project_name=project_name,
        created_at=created_at,
        workflow_binding=workflow_binding,
    )
    project_dir = Path(root) / "channels" / channel_slug / "projects" / legacy["project_slug"]
    now = to_utc_iso(parse_utc(created_at)) if created_at else (clock or UtcClock()).now_iso()
    content_project_id = legacy["project_slug"]
    manifest = {
        "schema_name": "content_project_manifest",
        "schema_version": "1.0.0",
        "created_at": now,
        "content_project_id": content_project_id,
        "channel_id": channel_profile["channel_id"],
        "youtube_channel_id": legacy["youtube_channel_id"],
        "topic_candidate_id": approved_topic["topic_candidate_id"],
        "domain_profile": approved_topic["domain_profile"],
        "workflow_version": "1.0.0",
        "project_status": "CREATED",
        "workspace_location": portable_project_location(channel_slug, legacy["project_slug"]),
        "artifact_index": [],
        "legacy_extra_fields": {"legacy_project_slug": legacy["project_slug"], "legacy_schema_version": legacy["schema_version"], "state_history": []},
    }
    write_manifest(project_dir, manifest, registry)
    atomic_write_json(project_dir / "input" / "channel_profile.json", channel_profile, fsync=True)
    atomic_write_json(project_dir / "input" / "domain_profile_reference.json", domain_profile_reference, fsync=True)
    atomic_write_json(project_dir / "input" / "approved_topic_candidate.json", approved_topic, fsync=True)
    atomic_write_json(project_dir / "input" / "decision_record.json", decision_record, fsync=True)
    transition_project(project_dir, "INPUTS_READY", clock=clock, registry=registry)
    return load_manifest(project_dir)


def load_project(project_dir: Path | str) -> dict[str, Any]:
    return load_manifest(project_dir)


def transition_project(
    project_dir: Path | str,
    target: str,
    *,
    reason: str | None = None,
    clock: UtcClock | None = None,
    registry: SchemaRegistry | None = None,
) -> dict[str, Any]:
    current = load_manifest(project_dir)
    validate_transition(current["project_status"], target, reason=reason)
    updated = with_status(current, target, (clock or UtcClock()).now_iso(), reason)
    write_manifest(project_dir, updated, registry)
    return updated

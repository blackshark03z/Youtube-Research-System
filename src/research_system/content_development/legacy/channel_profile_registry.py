from __future__ import annotations

from pathlib import Path
from typing import Any

from . import (
    bounded_provider_evidence,
    bounded_research_foundation,
    channel_profile_lifecycle,
    channel_project_bootstrap,
    channel_projects,
    channel_workspace,
    channel_workflow,
    research_execution_plan,
)


MIST_OF_AGES_POLICY = {
    "audience_market": {
        "value": "US casual-history audience",
        "metadata_class": "CHANNEL_POLICY",
        "source": "workflows/mist_of_ages_assisted_content/v3/prompts/prompt_01_transcript_analyst.md",
    },
    "content_format": {
        "value": "2D stick-figure history",
        "metadata_class": "CHANNEL_POLICY",
        "source": "workflows/mist_of_ages_assisted_content/v3/prompts/prompt_05_main_writer.md",
    },
    "niche_cluster": {
        "value": "history",
        "metadata_class": "CHANNEL_POLICY",
        "source": "workflows/mist_of_ages_assisted_content/v3/prompts/prompt_01_transcript_analyst.md",
    },
    "discovery_policy_summary": {
        "value": "Demand anchor, premise gate, Evidence Ledger, and non-compensable package gates.",
        "metadata_class": "CHANNEL_POLICY",
        "source": "workflows/mist_of_ages_assisted_content/v3/contracts/premise_gate_contract.json",
    },
    "production_fit_summary": {
        "value": "Simple 2D stick-figure visual compatibility, 160px package gate, and first-30-second complexity budget.",
        "metadata_class": "CHANNEL_POLICY",
        "source": "workflows/mist_of_ages_assisted_content/v3/prompts/prompt_03_creative_strategist.md",
    },
}


def _not_configured(metadata_class: str = "MISSING") -> dict[str, str]:
    return {
        "value": "NOT_CONFIGURED",
        "metadata_class": metadata_class,
        "source": "NOT_AVAILABLE",
    }


def _safe_diagnostic(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _relative_to_root(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return "NOT_AVAILABLE"


def _policy_for_channel(channel_slug: str) -> dict[str, dict[str, str]]:
    if channel_slug == "mist_of_ages":
        return dict(MIST_OF_AGES_POLICY)
    return {
        "audience_market": _not_configured(),
        "content_format": _not_configured(),
        "niche_cluster": _not_configured(),
        "discovery_policy_summary": _not_configured(),
        "production_fit_summary": _not_configured(),
    }


def _workflow_binding_for_channel(root: Path | str, channel_slug: str) -> tuple[dict[str, Any], dict[str, str] | None]:
    try:
        binding = channel_workflow.get_channel_default_workflow(root, channel_slug)
    except channel_workflow.ChannelWorkflowError as exc:
        return {
            "workflow_profile_id": "NOT_AVAILABLE",
            "workflow_version": "NOT_AVAILABLE",
            "workflow_definition_sha256": "NOT_AVAILABLE",
            "metadata_class": "UNKNOWN",
        }, _safe_diagnostic(exc.code, exc.message)
    if binding is None:
        return {
            "workflow_profile_id": "NOT_CONFIGURED",
            "workflow_version": "NOT_CONFIGURED",
            "workflow_definition_sha256": "NOT_CONFIGURED",
            "metadata_class": "MISSING",
        }, None
    return {
        "workflow_profile_id": binding["workflow_id"],
        "workflow_version": binding["workflow_version"],
        "workflow_definition_sha256": binding["workflow_definition_sha256"],
        "metadata_class": "DERIVED_METADATA",
    }, None


def _profile_from_channel(root: Path, channel: dict[str, Any]) -> dict[str, Any]:
    channel_slug = channel["channel_slug"]
    paths = channel_workspace.canonical_channel_paths(root, channel_slug)
    workflow_binding, workflow_diagnostic = _workflow_binding_for_channel(root, channel_slug)
    project_bootstraps = channel_project_bootstrap.list_project_bootstraps(root, channel_slug)
    research_plans = research_execution_plan.build_research_plan_summaries(
        root,
        channel_slug,
    )
    project_count = len(channel_projects.list_channel_projects(root, channel_slug)) + len(project_bootstraps)
    policy = _policy_for_channel(channel_slug)
    diagnostics = []
    if workflow_diagnostic:
        diagnostics.append(workflow_diagnostic)
    if not paths.channel_profile.exists():
        diagnostics.append(_safe_diagnostic("CHANNEL_PROFILE_NOT_FOUND", "channel_profile.md is not available."))

    status = "AVAILABLE"
    if workflow_binding["workflow_profile_id"] in {"NOT_CONFIGURED", "NOT_AVAILABLE"} or not paths.channel_profile.exists():
        status = "INCOMPLETE"
    if workflow_diagnostic:
        status = "INVALID"

    return {
        "channel_id": channel_slug,
        "channel_slug": channel_slug,
        "youtube_channel_id": channel["youtube_channel_id"],
        "display_name": channel["display_name"],
        "youtube_handle": channel["youtube_handle"],
        "lifecycle_state": "BOUND",
        "lifecycle_contract": {
            "schema_name": channel_profile_lifecycle.SCHEMA_NAME,
            "schema_version": channel_profile_lifecycle.SCHEMA_VERSION,
            "projection": "LEGACY_BOUND_PROFILE",
        },
        "external_youtube_identity": {
            "youtube_channel_id": channel["youtube_channel_id"],
            "youtube_handle": channel["youtube_handle"],
            "oauth_reference_present": bool(channel.get("oauth_token_ref")),
            "publishing_authorization_present": False,
            "bound_at": channel.get("last_connected_at") or channel.get("created_at"),
        },
        "profile_status": status,
        "channel_status": channel["status"],
        "workspace_path": _relative_to_root(root, paths.channel_dir),
        "metadata_source": {
            "channel_json": _relative_to_root(root, paths.channel_json),
            "channel_profile": _relative_to_root(root, paths.channel_profile),
            "metadata_class": "EXISTING_PERSISTED_METADATA",
        },
        "workflow_binding": workflow_binding,
        "audience_market": policy["audience_market"],
        "content_format": policy["content_format"],
        "niche_cluster": policy["niche_cluster"],
        "discovery_policy_summary": policy["discovery_policy_summary"],
        "production_fit_summary": policy["production_fit_summary"],
        "channel_learnings": {
            "status": "AVAILABLE" if paths.channel_learnings_master.exists() else "NOT_CONFIGURED",
            "path": _relative_to_root(root, paths.channel_learnings_master),
            "metadata_class": "EXISTING_PERSISTED_METADATA" if paths.channel_learnings_master.exists() else "MISSING",
        },
        "active_project_count": project_count,
        "project_bootstraps": project_bootstraps,
        "research_execution_plans": research_plans,
        "generic_core": [
            "channel identity",
            "workspace",
            "project lifecycle",
            "workflow binding",
            "approval",
            "artifact lineage",
            "Production Package export",
        ],
        "channel_policy": [
            "history niche",
            "US casual-history audience",
            "Evidence Ledger",
            "premise gate",
            "demand anchor",
            "160px package gate",
            "first-30-second complexity budget",
            "stick-figure production fit",
        ] if channel_slug == "mist_of_ages" else [],
        "diagnostics": diagnostics,
    }


def _profile_from_lifecycle(root: Path, lifecycle: dict[str, Any]) -> dict[str, Any]:
    channel_slug = lifecycle["channel_slug"]
    paths = channel_workspace.canonical_channel_paths(root, channel_slug)
    external = lifecycle["external_youtube_identity"]
    workflow = lifecycle["workflow"]
    pinned = workflow.get("binding") if workflow.get("status") == "PINNED" else None
    workflow_binding = {
        "workflow_profile_id": pinned["workflow_profile_id"] if pinned else "NOT_CONFIGURED",
        "workflow_version": pinned["workflow_version"] if pinned else "NOT_CONFIGURED",
        "workflow_definition_sha256": pinned["workflow_definition_sha256"] if pinned else "NOT_CONFIGURED",
        "metadata_class": "PERSISTED_METADATA" if pinned else "MISSING",
    }
    approved_policy = lifecycle["approved_policy"]
    target_language = approved_policy["target_language"]
    geography = approved_policy["geography"]
    policy_source = _relative_to_root(root, paths.channel_dir / channel_profile_lifecycle.PROFILE_FILENAME)
    evidence_hints = {
        "target_language": {"value": None, "status": "EVIDENCE_HINT_ONLY"},
        "geography": {"value": None, "status": "EVIDENCE_HINT_ONLY"},
    }
    diagnostics = []
    if lifecycle["lifecycle_state"] == "DRAFT_UNBOUND":
        diagnostics.append(
            _safe_diagnostic("YOUTUBE_IDENTITY_NOT_BOUND", "The internal channel profile is not bound to a public YouTube identity.")
        )
    if workflow["status"] == "DEFERRED":
        diagnostics.append(_safe_diagnostic("WORKFLOW_BINDING_DEFERRED", "Workflow selection is deferred."))
    project_count = 0
    if paths.projects_dir.exists():
        project_count = sum(1 for entry in paths.projects_dir.iterdir() if entry.is_dir() and not entry.name.startswith("."))
    project_bootstraps = channel_project_bootstrap.list_project_bootstraps(root, lifecycle["channel_id"])
    research_plans = research_execution_plan.build_research_plan_summaries(
        root,
        lifecycle["channel_id"],
    )
    bounded_executions = (
        bounded_research_foundation.build_bounded_research_foundation_summaries(
            root,
            lifecycle["channel_id"],
        )
    )
    bounded_provider_evidence_executions = (
        bounded_provider_evidence.build_bounded_provider_evidence_summaries(
            root,
            lifecycle["channel_id"],
        )
    )
    return {
        "channel_id": lifecycle["channel_id"],
        "channel_slug": channel_slug,
        "youtube_channel_id": external["youtube_channel_id"],
        "display_name": lifecycle["display_name"],
        "youtube_handle": external["youtube_handle"],
        "profile_status": "INCOMPLETE",
        "channel_status": lifecycle["lifecycle_state"],
        "lifecycle_state": lifecycle["lifecycle_state"],
        "lifecycle_contract": {
            "schema_name": lifecycle["schema_name"],
            "schema_version": lifecycle["schema_version"],
            "projection": "PERSISTED_LIFECYCLE_PROFILE",
        },
        "external_youtube_identity": {
            "youtube_channel_id": external["youtube_channel_id"],
            "youtube_handle": external["youtube_handle"],
            "oauth_reference_present": external["oauth_reference"] is not None,
            "publishing_authorization_present": external["publishing_authorization"] is not None,
            "bound_at": external["bound_at"],
        },
        "workspace_path": lifecycle["workspace_path"],
        "metadata_source": {
            "channel_json": "NOT_AVAILABLE",
            "channel_profile": policy_source,
            "metadata_class": "EXISTING_PERSISTED_METADATA",
        },
        "workflow_binding": workflow_binding,
        "workflow_status": workflow["status"],
        "production_style": lifecycle["production_style"],
        "approved_policy": approved_policy,
        "evidence_hints": evidence_hints,
        "audience_market": {
            "value": geography["value"] or "NOT_CONFIGURED",
            "metadata_class": "CHANNEL_POLICY" if geography["status"] == "APPROVED" else "MISSING",
            "source": policy_source if geography["status"] == "APPROVED" else "NOT_AVAILABLE",
        },
        "content_format": _not_configured(),
        "niche_cluster": _not_configured(),
        "discovery_policy_summary": _not_configured(),
        "production_fit_summary": _not_configured(),
        "target_language": {
            "value": target_language["value"],
            "status": target_language["status"],
        },
        "source_lineage": lifecycle["source_lineage"],
        "creation_decision": lifecycle["creation_decision"],
        "channel_learnings": {
            "status": "NOT_CONFIGURED",
            "path": "NOT_AVAILABLE",
            "metadata_class": "MISSING",
        },
        "active_project_count": project_count,
        "project_bootstraps": project_bootstraps,
        "research_execution_plans": research_plans,
        "bounded_research_foundations": bounded_executions,
        "bounded_provider_evidence": bounded_provider_evidence_executions,
        "generic_core": [
            "channel identity",
            "workspace",
            "project lifecycle",
            "workflow binding",
            "approval",
            "artifact lineage",
            "Production Package export",
        ],
        "channel_policy": [],
        "diagnostics": diagnostics,
    }


def build_channel_profile_registry_view(
    root: Path | str,
    *,
    channel_id: str | None = None,
) -> dict[str, Any]:
    resolved_root = Path(root).resolve()
    requested = channel_id.strip() if isinstance(channel_id, str) and channel_id.strip() else None
    try:
        channels = channel_workspace.list_channels(resolved_root)
        lifecycle_profiles = channel_profile_lifecycle.list_lifecycle_profiles(resolved_root)
    except (channel_workspace.ChannelWorkspaceError, channel_profile_lifecycle.ChannelProfileLifecycleError) as exc:
        return {
            "read_only": True,
            "write_actions": [],
            "registry_location": "channels/*/channel.json",
            "status": "INVALID",
            "diagnostic": _safe_diagnostic("CHANNEL_REGISTRY_INVALID", str(exc)),
            "profiles": [],
        }

    legacy_channel_ids = {channel["channel_slug"] for channel in channels}
    lifecycle_channel_ids = {profile["channel_id"] for profile in lifecycle_profiles}
    if legacy_channel_ids & lifecycle_channel_ids:
        return {
            "read_only": True,
            "write_actions": [],
            "registry_location": "channels/*/channel.json",
            "status": "INVALID",
            "diagnostic": _safe_diagnostic("CHANNEL_REGISTRY_INVALID", "A channel profile identity is duplicated."),
            "profiles": [],
        }

    profiles = []
    for channel in channels:
        if requested and channel["channel_slug"] != requested:
            continue
        profile = _profile_from_channel(resolved_root, channel)
        profiles.append(profile)

    for lifecycle in lifecycle_profiles:
        if requested and lifecycle["channel_id"] != requested:
            continue
        profiles.append(_profile_from_lifecycle(resolved_root, lifecycle))

    if requested and not profiles:
        return {
            "read_only": True,
            "write_actions": [],
            "registry_location": "channels/*/channel.json",
            "status": "UNAVAILABLE",
            "diagnostic": _safe_diagnostic("CHANNEL_PROFILE_NOT_FOUND", "The requested channel profile is not registered."),
            "profiles": [],
        }

    return {
        "read_only": True,
        "write_actions": [],
        "registry_location": "channels/*/channel.json",
        "lifecycle_registry_location": f"channels/*/{channel_profile_lifecycle.PROFILE_FILENAME}",
        "lifecycle_contract": {
            "schema_name": channel_profile_lifecycle.SCHEMA_NAME,
            "schema_version": channel_profile_lifecycle.SCHEMA_VERSION,
        },
        "status": "AVAILABLE" if all(profile["profile_status"] == "AVAILABLE" for profile in profiles) else "INCOMPLETE",
        "diagnostic": None,
        "profiles": profiles,
    }

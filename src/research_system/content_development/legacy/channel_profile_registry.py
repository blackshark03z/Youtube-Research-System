from __future__ import annotations

from pathlib import Path
from typing import Any

from . import channel_projects, channel_workspace, channel_workflow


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
    project_count = len(channel_projects.list_channel_projects(root, channel_slug))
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


def build_channel_profile_registry_view(
    root: Path | str,
    *,
    channel_id: str | None = None,
) -> dict[str, Any]:
    resolved_root = Path(root).resolve()
    requested = channel_id.strip() if isinstance(channel_id, str) and channel_id.strip() else None
    try:
        channels = channel_workspace.list_channels(resolved_root)
    except channel_workspace.ChannelWorkspaceError as exc:
        return {
            "read_only": True,
            "write_actions": [],
            "registry_location": "channels/*/channel.json",
            "status": "INVALID",
            "diagnostic": _safe_diagnostic("CHANNEL_REGISTRY_INVALID", str(exc)),
            "profiles": [],
        }

    profiles = []
    for channel in channels:
        if requested and channel["channel_slug"] != requested:
            continue
        profiles.append(_profile_from_channel(resolved_root, channel))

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
        "status": "AVAILABLE" if all(profile["profile_status"] == "AVAILABLE" for profile in profiles) else "INCOMPLETE",
        "diagnostic": None,
        "profiles": profiles,
    }

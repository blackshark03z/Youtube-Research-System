from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import channel_profile_lifecycle, channel_workspace


SCHEMA_NAME = "channel-project-bootstrap"
SCHEMA_VERSION = "1.0.0"
MANIFEST_FILENAME = "channel_project_bootstrap.json"
BOOTSTRAP_STATE = "BOOTSTRAPPED"
RESEARCH_STATE = "NOT_STARTED"
PROJECT_WORKFLOW_STATE = "NOT_BOUND"
ALLOWED_PROFILE_STATES = {"DRAFT_UNBOUND", "BOUND"}
COMMAND_FIELDS = {"project_id", "display_title"}
MANIFEST_FIELDS = {
    "schema_name",
    "schema_version",
    "project_id",
    "display_title",
    "bootstrap_state",
    "workspace_path",
    "channel_profile_lineage",
    "external_youtube_identity",
    "workflow",
    "research",
    "created_at",
    "updated_at",
}
_PROJECT_WRITE_LOCK = threading.RLock()


class ChannelProjectBootstrapError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _require_text(value: Any, field_name: str, *, maximum: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ChannelProjectBootstrapError(
            "INVALID_PROJECT_BOOTSTRAP_COMMAND",
            f"{field_name} is required.",
        )
    normalized = value.strip()
    if len(normalized) > maximum:
        raise ChannelProjectBootstrapError(
            "INVALID_PROJECT_BOOTSTRAP_COMMAND",
            f"{field_name} exceeds {maximum} characters.",
        )
    return normalized


def _require_timestamp(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            f"{field_name} must be a timezone-aware timestamp.",
            500,
        )
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            f"{field_name} must be a timezone-aware timestamp.",
            500,
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            f"{field_name} must be a timezone-aware timestamp.",
            500,
        )
    return value


def _normalize_command(command: Any) -> dict[str, str]:
    if not isinstance(command, dict):
        raise ChannelProjectBootstrapError(
            "INVALID_PROJECT_BOOTSTRAP_COMMAND",
            "Project bootstrap command must be an object.",
        )
    unknown = sorted(set(command) - COMMAND_FIELDS)
    if unknown:
        raise ChannelProjectBootstrapError(
            "INVALID_PROJECT_BOOTSTRAP_COMMAND",
            f"Unsupported project bootstrap fields: {', '.join(unknown)}.",
        )
    project_id = _require_text(command.get("project_id"), "project_id", maximum=128)
    try:
        project_id = channel_workspace.validate_channel_slug(project_id)
    except channel_workspace.ChannelWorkspaceError as exc:
        raise ChannelProjectBootstrapError(
            "INVALID_PROJECT_BOOTSTRAP_COMMAND",
            "project_id must use lowercase ASCII letters, digits, and single underscores.",
        ) from exc
    return {
        "project_id": project_id,
        "display_title": _require_text(command.get("display_title"), "display_title", maximum=160),
    }


def _source_sha256(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise ChannelProjectBootstrapError(
            "CHANNEL_PROFILE_NOT_FOUND",
            "The Channel Profile source is no longer available.",
            404,
        ) from exc


def _relative_to_root(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as exc:
        raise ChannelProjectBootstrapError(
            "CHANNEL_PROFILE_INVALID",
            "The Channel Profile source is outside the canonical runtime root.",
            500,
        ) from exc


def _resolve_channel_profile(root: Path, channel_id: str) -> dict[str, Any]:
    lifecycle = channel_profile_lifecycle.get_lifecycle_profile(root, channel_id)
    if lifecycle is not None:
        lifecycle_state = lifecycle["lifecycle_state"]
        if lifecycle_state not in ALLOWED_PROFILE_STATES:
            raise ChannelProjectBootstrapError(
                "CHANNEL_PROFILE_LIFECYCLE_NOT_ALLOWED",
                "The Channel Profile lifecycle does not permit project bootstrap.",
                409,
            )
        source_path = channel_profile_lifecycle.lifecycle_path(root, lifecycle["channel_slug"])
        external_state = (
            "BOUND"
            if lifecycle["external_youtube_identity"]["youtube_channel_id"] is not None
            else "ABSENT"
        )
        return {
            "channel_id": lifecycle["channel_id"],
            "channel_slug": lifecycle["channel_slug"],
            "lifecycle_state": lifecycle_state,
            "source_path": source_path,
            "source_ref": _relative_to_root(root, source_path),
            "source_sha256": _source_sha256(source_path),
            "profile_schema_name": lifecycle["schema_name"],
            "profile_schema_version": lifecycle["schema_version"],
            "profile_updated_at": lifecycle["updated_at"],
            "projection": "PERSISTED_LIFECYCLE_PROFILE",
            "external_identity_state": external_state,
            "profile_workflow_state": lifecycle["workflow"]["status"],
        }

    try:
        legacy = next(
            (item for item in channel_workspace.list_channels(root) if item["channel_slug"] == channel_id),
            None,
        )
    except channel_workspace.ChannelWorkspaceError as exc:
        raise ChannelProjectBootstrapError(
            "CHANNEL_PROFILE_INVALID",
            "The legacy Channel Profile registry could not be read.",
            500,
        ) from exc
    if legacy is None:
        raise ChannelProjectBootstrapError(
            "CHANNEL_PROFILE_NOT_FOUND",
            "Channel Profile was not found.",
            404,
        )
    paths = channel_workspace.canonical_channel_paths(root, legacy["channel_slug"])
    return {
        "channel_id": legacy["channel_slug"],
        "channel_slug": legacy["channel_slug"],
        "lifecycle_state": "BOUND",
        "source_path": paths.channel_json,
        "source_ref": _relative_to_root(root, paths.channel_json),
        "source_sha256": _source_sha256(paths.channel_json),
        "profile_schema_name": "legacy-channel-metadata",
        "profile_schema_version": str(legacy["schema_version"]),
        "profile_updated_at": legacy.get("last_connected_at") or legacy["created_at"],
        "projection": "LEGACY_BOUND_PROFILE",
        "external_identity_state": "BOUND",
        "profile_workflow_state": "LEGACY_UNSPECIFIED",
    }


def _project_paths(root: Path, profile: dict[str, Any], project_id: str) -> tuple[Path, Path, Path]:
    paths = channel_workspace.canonical_channel_paths(root, profile["channel_slug"])
    project_dir = paths.projects_dir / project_id
    try:
        project_dir.resolve().relative_to(paths.projects_dir.resolve())
    except ValueError as exc:
        raise ChannelProjectBootstrapError(
            "INVALID_PROJECT_BOOTSTRAP_COMMAND",
            "Project workspace escapes the canonical channel workspace.",
        ) from exc
    return paths.projects_dir, project_dir, project_dir / MANIFEST_FILENAME


def _lineage(profile: dict[str, Any]) -> dict[str, Any]:
    return {
        "channel_id": profile["channel_id"],
        "channel_slug": profile["channel_slug"],
        "lifecycle_state": profile["lifecycle_state"],
        "profile_projection": profile["projection"],
        "profile_schema_name": profile["profile_schema_name"],
        "profile_schema_version": profile["profile_schema_version"],
        "profile_source_ref": profile["source_ref"],
        "profile_source_sha256": profile["source_sha256"],
        "profile_updated_at": profile["profile_updated_at"],
    }


def validate_project_bootstrap(
    manifest: Any,
    *,
    expected_channel_id: str | None = None,
    expected_project_id: str | None = None,
) -> dict[str, Any]:
    if not isinstance(manifest, dict) or set(manifest) != MANIFEST_FIELDS:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Project bootstrap manifest has an invalid shape.",
            500,
        )
    if manifest["schema_name"] != SCHEMA_NAME or manifest["schema_version"] != SCHEMA_VERSION:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Project bootstrap contract version is unsupported.",
            500,
        )
    project_id = _require_text(manifest["project_id"], "project_id", maximum=128)
    try:
        project_id = channel_workspace.validate_channel_slug(project_id)
    except channel_workspace.ChannelWorkspaceError as exc:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored project identity is invalid.",
            500,
        ) from exc
    if expected_project_id and project_id != expected_project_id:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored project identity does not match its workspace.",
            500,
        )
    _require_text(manifest["display_title"], "display_title", maximum=160)
    if manifest["bootstrap_state"] != BOOTSTRAP_STATE:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored bootstrap state is invalid.",
            500,
        )
    lineage = manifest["channel_profile_lineage"]
    lineage_fields = {
        "channel_id",
        "channel_slug",
        "lifecycle_state",
        "profile_projection",
        "profile_schema_name",
        "profile_schema_version",
        "profile_source_ref",
        "profile_source_sha256",
        "profile_updated_at",
    }
    if not isinstance(lineage, dict) or set(lineage) != lineage_fields:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Channel Profile lineage has an invalid shape.",
            500,
        )
    channel_id = _require_text(lineage["channel_id"], "channel_profile_lineage.channel_id", maximum=128)
    try:
        channel_slug = channel_workspace.validate_channel_slug(lineage["channel_slug"])
    except channel_workspace.ChannelWorkspaceError as exc:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored channel slug is invalid.",
            500,
        ) from exc
    if expected_channel_id and channel_id != expected_channel_id:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored Channel Profile lineage does not match the requested profile.",
            500,
        )
    if lineage["lifecycle_state"] not in ALLOWED_PROFILE_STATES:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored Channel Profile lifecycle is invalid.",
            500,
        )
    if lineage["profile_projection"] not in {"PERSISTED_LIFECYCLE_PROFILE", "LEGACY_BOUND_PROFILE"}:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored Channel Profile projection is invalid.",
            500,
        )
    for field in ("profile_schema_name", "profile_schema_version", "profile_source_ref"):
        _require_text(lineage[field], f"channel_profile_lineage.{field}", maximum=512)
    source_ref = Path(lineage["profile_source_ref"])
    if source_ref.is_absolute() or "\\" in lineage["profile_source_ref"] or ".." in source_ref.parts:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored Channel Profile source reference is not portable.",
            500,
        )
    source_sha256 = lineage["profile_source_sha256"]
    if not isinstance(source_sha256, str) or len(source_sha256) != 64:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored Channel Profile fingerprint is invalid.",
            500,
        )
    try:
        int(source_sha256, 16)
    except ValueError as exc:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored Channel Profile fingerprint is invalid.",
            500,
        ) from exc
    _require_timestamp(lineage["profile_updated_at"], "channel_profile_lineage.profile_updated_at")
    expected_workspace = f"channels/{channel_slug}/projects/{project_id}"
    if manifest["workspace_path"] != expected_workspace:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored project workspace path is not canonical.",
            500,
        )
    if manifest["external_youtube_identity"] not in ({"status": "ABSENT"}, {"status": "BOUND"}):
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored external YouTube identity state is invalid.",
            500,
        )
    workflow = manifest["workflow"]
    if (
        not isinstance(workflow, dict)
        or set(workflow) != {"status", "channel_profile_state", "binding"}
        or workflow["status"] != PROJECT_WORKFLOW_STATE
        or workflow["channel_profile_state"] not in {"DEFERRED", "PINNED", "LEGACY_UNSPECIFIED"}
        or workflow["binding"] is not None
    ):
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored project workflow state is invalid.",
            500,
        )
    if manifest["research"] != {"status": RESEARCH_STATE, "started_at": None}:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_SCHEMA_INVALID",
            "Stored research state is invalid.",
            500,
        )
    _require_timestamp(manifest["created_at"], "created_at")
    _require_timestamp(manifest["updated_at"], "updated_at")
    return manifest


def load_project_bootstrap(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ChannelProjectBootstrapError(
            "PROJECT_BOOTSTRAP_STORAGE_INVALID",
            "Project bootstrap manifest could not be read.",
            500,
        ) from exc
    return validate_project_bootstrap(
        payload,
        expected_project_id=path.parent.name,
    )


def _creation_material(manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "project_id": manifest["project_id"],
        "display_title": manifest["display_title"],
        "channel_profile_lineage": manifest["channel_profile_lineage"],
    }


def _write_staged_manifest(path: Path, manifest: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    validate_project_bootstrap(
        json.loads(path.read_text(encoding="utf-8")),
        expected_channel_id=manifest["channel_profile_lineage"]["channel_id"],
        expected_project_id=manifest["project_id"],
    )


def _publish_project(staged_dir: Path, project_dir: Path) -> None:
    os.replace(staged_dir, project_dir)


def create_project_bootstrap(
    root: Path | str,
    channel_id: str,
    command: dict[str, Any],
    *,
    now_iso: str | None = None,
) -> dict[str, Any]:
    with _PROJECT_WRITE_LOCK:
        resolved_root = Path(root).resolve()
        requested_channel_id = _require_text(channel_id, "channel_id", maximum=128)
        try:
            requested_channel_id = channel_workspace.validate_channel_slug(requested_channel_id)
        except channel_workspace.ChannelWorkspaceError as exc:
            raise ChannelProjectBootstrapError(
                "INVALID_PROJECT_BOOTSTRAP_COMMAND",
                "channel_id must use the internal identity syntax.",
            ) from exc
        normalized = _normalize_command(command)
        profile = _resolve_channel_profile(resolved_root, requested_channel_id)
        projects_dir, project_dir, manifest_path = _project_paths(
            resolved_root,
            profile,
            normalized["project_id"],
        )
        timestamp = now_iso or utc_now_iso()
        _require_timestamp(timestamp, "created_at")
        manifest = {
            "schema_name": SCHEMA_NAME,
            "schema_version": SCHEMA_VERSION,
            "project_id": normalized["project_id"],
            "display_title": normalized["display_title"],
            "bootstrap_state": BOOTSTRAP_STATE,
            "workspace_path": (
                f"channels/{profile['channel_slug']}/projects/{normalized['project_id']}"
            ),
            "channel_profile_lineage": _lineage(profile),
            "external_youtube_identity": {"status": profile["external_identity_state"]},
            "workflow": {
                "status": PROJECT_WORKFLOW_STATE,
                "channel_profile_state": profile["profile_workflow_state"],
                "binding": None,
            },
            "research": {"status": RESEARCH_STATE, "started_at": None},
            "created_at": timestamp,
            "updated_at": timestamp,
        }
        validate_project_bootstrap(
            manifest,
            expected_channel_id=requested_channel_id,
            expected_project_id=normalized["project_id"],
        )
        if project_dir.exists():
            if not manifest_path.is_file():
                raise ChannelProjectBootstrapError(
                    "PROJECT_IDENTITY_COLLISION",
                    "Project identity is already used by another project contract.",
                    409,
                )
            existing = load_project_bootstrap(manifest_path)
            if _creation_material(existing) == _creation_material(manifest):
                return existing
            raise ChannelProjectBootstrapError(
                "PROJECT_BOOTSTRAP_CONFLICT",
                "A conflicting project bootstrap already exists.",
                409,
            )

        project_dir.parent.parent.mkdir(parents=True, exist_ok=True)
        staged_dir = Path(
            tempfile.mkdtemp(
                prefix=f".{normalized['project_id']}.",
                dir=str(project_dir.parent.parent),
            )
        )
        projects_dir_created = False
        try:
            _write_staged_manifest(staged_dir / MANIFEST_FILENAME, manifest)
            if _source_sha256(profile["source_path"]) != profile["source_sha256"]:
                raise ChannelProjectBootstrapError(
                    "CHANNEL_PROFILE_STALE",
                    "The Channel Profile changed during project bootstrap.",
                    409,
                )
            if not projects_dir.exists():
                projects_dir.mkdir()
                projects_dir_created = True
            if project_dir.exists():
                raise ChannelProjectBootstrapError(
                    "PROJECT_IDENTITY_COLLISION",
                    "Project identity became unavailable during bootstrap.",
                    409,
                )
            _publish_project(staged_dir, project_dir)
        except ChannelProjectBootstrapError:
            raise
        except Exception as exc:
            raise ChannelProjectBootstrapError(
                "PROJECT_BOOTSTRAP_WRITE_FAILED",
                "Project bootstrap could not be published atomically.",
                500,
            ) from exc
        finally:
            if staged_dir.exists():
                shutil.rmtree(staged_dir, ignore_errors=True)
            if projects_dir_created and projects_dir.exists():
                try:
                    projects_dir.rmdir()
                except OSError:
                    pass
        return load_project_bootstrap(manifest_path)


def list_project_bootstraps(root: Path | str, channel_id: str) -> list[dict[str, Any]]:
    resolved_root = Path(root).resolve()
    requested_channel_id = _require_text(channel_id, "channel_id", maximum=128)
    profile = _resolve_channel_profile(resolved_root, requested_channel_id)
    paths = channel_workspace.canonical_channel_paths(resolved_root, profile["channel_slug"])
    if not paths.projects_dir.exists():
        return []
    projects: list[dict[str, Any]] = []
    for manifest_path in sorted(paths.projects_dir.glob(f"*/{MANIFEST_FILENAME}")):
        manifest = load_project_bootstrap(manifest_path)
        validate_project_bootstrap(
            manifest,
            expected_channel_id=profile["channel_id"],
            expected_project_id=manifest_path.parent.name,
        )
        projects.append(manifest)
    return projects

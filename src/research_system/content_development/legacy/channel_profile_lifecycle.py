from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import channel_draft_readiness, channel_workflow, channel_workspace


SCHEMA_NAME = "provisional-channel-profile-lifecycle"
SCHEMA_VERSION = "1.0.0"
PROFILE_FILENAME = "channel_profile_lifecycle.json"
CREATE_APPROVAL = "APPROVE_PROVISIONAL_CHANNEL_LIFECYCLE"
BIND_APPROVAL = "APPROVE_YOUTUBE_IDENTITY_BINDING"
LIFECYCLE_STATES = {"DRAFT_UNBOUND", "BOUND"}
PROFILE_FIELDS = {
    "schema_name",
    "schema_version",
    "channel_id",
    "channel_slug",
    "display_name",
    "workspace_path",
    "lifecycle_state",
    "external_youtube_identity",
    "workflow",
    "production_style",
    "approved_policy",
    "source_lineage",
    "creation_decision",
    "created_at",
    "updated_at",
}
FINGERPRINT_RE = re.compile(r"^[A-Fa-f0-9]{64}$")
CREATE_FIELDS = {
    "channel_id",
    "channel_slug",
    "display_name",
    "opportunity_id",
    "source_fingerprint",
    "review_event_id",
    "draft_fingerprint",
    "owner_approval_decision",
    "workflow_binding",
    "approved_policy_fields",
}
BIND_FIELDS = {
    "expected_lifecycle_state",
    "youtube_channel_id",
    "youtube_handle",
    "owner_approval_decision",
    "bind_decision_reference",
}
_PROFILE_WRITE_LOCK = threading.RLock()


class ChannelProfileLifecycleError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def lifecycle_path(root: Path | str, channel_slug: str) -> Path:
    paths = channel_workspace.canonical_channel_paths(root, channel_slug)
    return paths.channel_dir / PROFILE_FILENAME


def _relative_to_root(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError as exc:
        raise ChannelProfileLifecycleError("WORKSPACE_PATH_INVALID", "The canonical workspace path is invalid.", 500) from exc


def _require_text(value: Any, field_name: str, *, maximum: int = 256) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ChannelProfileLifecycleError("INVALID_PROFILE_COMMAND", f"{field_name} is required.")
    normalized = value.strip()
    if len(normalized) > maximum:
        raise ChannelProfileLifecycleError("INVALID_PROFILE_COMMAND", f"{field_name} exceeds the maximum length.")
    return normalized


def _require_fingerprint(value: Any, field_name: str) -> str:
    normalized = _require_text(value, field_name, maximum=64).upper()
    if not FINGERPRINT_RE.fullmatch(normalized):
        raise ChannelProfileLifecycleError("INVALID_PROFILE_COMMAND", f"{field_name} must be a SHA-256 fingerprint.")
    return normalized


def _require_timestamp(value: Any, field_name: str) -> str:
    normalized = _require_text(value, field_name, maximum=64)
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", f"{field_name} must be an ISO timestamp.", 500) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", f"{field_name} must include a timezone.", 500)
    return normalized


def _reject_unknown(command: Any, allowed: set[str]) -> dict[str, Any]:
    if not isinstance(command, dict):
        raise ChannelProfileLifecycleError("INVALID_PROFILE_COMMAND", "The request body must be an object.")
    unknown = sorted(set(command) - allowed)
    if unknown:
        raise ChannelProfileLifecycleError(
            "INVALID_PROFILE_COMMAND",
            f"Unknown fields are not allowed: {', '.join(unknown)}.",
        )
    return command


def _validate_workflow_binding(value: Any) -> dict[str, Any]:
    if value is None:
        return {"status": "DEFERRED", "binding": None}
    if not isinstance(value, dict):
        raise ChannelProfileLifecycleError("INVALID_PROFILE_COMMAND", "workflow_binding must be null or an object.")
    allowed = {"workflow_profile_id", "workflow_version", "workflow_definition_sha256"}
    unknown = sorted(set(value) - allowed)
    missing = sorted(allowed - set(value))
    if unknown or missing:
        raise ChannelProfileLifecycleError("INVALID_PROFILE_COMMAND", "workflow_binding must contain only the complete pinned binding.")
    return {
        "status": "PINNED",
        "binding": {
            "workflow_profile_id": _require_text(value["workflow_profile_id"], "workflow_binding.workflow_profile_id", maximum=128),
            "workflow_version": _require_text(value["workflow_version"], "workflow_binding.workflow_version", maximum=32),
            "workflow_definition_sha256": _require_fingerprint(
                value["workflow_definition_sha256"], "workflow_binding.workflow_definition_sha256"
            ),
        },
    }


def _validate_approved_policy(value: Any) -> dict[str, Any]:
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise ChannelProfileLifecycleError("INVALID_PROFILE_COMMAND", "approved_policy_fields must be an object.")
    allowed = {"target_language", "geography"}
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ChannelProfileLifecycleError(
            "INVALID_PROFILE_COMMAND", f"Unknown approved policy fields are not allowed: {', '.join(unknown)}."
        )
    target_language = value.get("target_language")
    geography = value.get("geography")
    return {
        "target_language": {
            "status": "APPROVED" if target_language is not None else "NOT_APPROVED",
            "value": _require_text(target_language, "approved_policy_fields.target_language", maximum=64)
            if target_language is not None
            else None,
        },
        "geography": {
            "status": "APPROVED" if geography is not None else "NOT_APPROVED",
            "value": _require_text(geography, "approved_policy_fields.geography", maximum=128)
            if geography is not None
            else None,
        },
    }


def validate_lifecycle_profile(profile: Any, *, expected_slug: str | None = None) -> dict[str, Any]:
    if not isinstance(profile, dict):
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Lifecycle profile must be an object.", 500)
    missing = sorted(PROFILE_FIELDS - set(profile))
    if missing:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", f"Lifecycle profile is missing: {', '.join(missing)}.", 500)
    unknown = sorted(set(profile) - PROFILE_FIELDS)
    if unknown:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", f"Lifecycle profile contains unknown fields: {', '.join(unknown)}.", 500)
    if profile["schema_name"] != SCHEMA_NAME or profile["schema_version"] != SCHEMA_VERSION:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Unsupported lifecycle profile schema.", 500)
    _require_text(profile["channel_id"], "channel_id", maximum=128)
    if not channel_workspace.SLUG_RE.fullmatch(profile["channel_id"].strip()):
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "channel_id must use the internal identity syntax.", 500)
    try:
        channel_slug = channel_workspace.validate_channel_slug(profile["channel_slug"])
    except channel_workspace.ChannelWorkspaceError as exc:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", str(exc), 500) from exc
    if expected_slug and channel_slug != expected_slug:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Lifecycle profile slug does not match its workspace.", 500)
    _require_text(profile["display_name"], "display_name", maximum=120)
    expected_workspace = f"channels/{channel_slug}"
    if profile["workspace_path"] != expected_workspace:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Lifecycle profile workspace_path is not canonical.", 500)
    state = profile["lifecycle_state"]
    if state not in LIFECYCLE_STATES:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Unsupported lifecycle state.", 500)
    external = profile["external_youtube_identity"]
    external_fields = {
        "youtube_channel_id",
        "youtube_handle",
        "oauth_reference",
        "publishing_authorization",
        "bound_at",
        "bind_decision",
    }
    if not isinstance(external, dict) or set(external) != external_fields:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "External YouTube identity has an invalid shape.", 500)
    if external["oauth_reference"] is not None or external["publishing_authorization"] is not None:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Lifecycle profiles must not contain credentials or publishing authorization.", 500)
    if state == "DRAFT_UNBOUND":
        if any(external[field] is not None for field in external_fields):
            raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "DRAFT_UNBOUND external identity must be absent.", 500)
    else:
        _require_text(external["youtube_channel_id"], "external_youtube_identity.youtube_channel_id", maximum=256)
        _require_text(external["youtube_handle"], "external_youtube_identity.youtube_handle", maximum=256)
        _require_timestamp(external["bound_at"], "external_youtube_identity.bound_at")
        bind_decision = external["bind_decision"]
        if not isinstance(bind_decision, dict) or set(bind_decision) != {"decision", "reference", "decided_at"}:
            raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "BOUND profiles require bind decision lineage.", 500)
        if bind_decision["decision"] != BIND_APPROVAL:
            raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "BOUND profiles require owner-authorized bind lineage.", 500)
        _require_text(bind_decision["reference"], "external_youtube_identity.bind_decision.reference", maximum=256)
        _require_timestamp(bind_decision["decided_at"], "external_youtube_identity.bind_decision.decided_at")
    workflow = profile["workflow"]
    if not isinstance(workflow, dict) or set(workflow) != {"status", "binding"} or workflow.get("status") not in {"DEFERRED", "PINNED"}:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Workflow state is invalid.", 500)
    if workflow["status"] == "DEFERRED" and workflow.get("binding") is not None:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Deferred workflow must not contain a binding.", 500)
    if workflow["status"] == "PINNED":
        binding = workflow.get("binding")
        binding_fields = {"workflow_profile_id", "workflow_version", "workflow_definition_sha256"}
        if not isinstance(binding, dict) or set(binding) != binding_fields:
            raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Pinned workflow binding is invalid.", 500)
        _require_text(binding["workflow_profile_id"], "workflow.binding.workflow_profile_id", maximum=128)
        _require_text(binding["workflow_version"], "workflow.binding.workflow_version", maximum=32)
        _require_fingerprint(binding["workflow_definition_sha256"], "workflow.binding.workflow_definition_sha256")
    production_style = profile["production_style"]
    if production_style != {
        "status": "DEFERRED",
        "applicability": "NOT_APPLICABLE_TO_CURRENT_PROFILE_CONTRACT",
        "value": None,
    }:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Production style must remain deferred in this contract.", 500)
    policy = profile["approved_policy"]
    if not isinstance(policy, dict) or set(policy) != {"target_language", "geography"}:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Approved policy state is invalid.", 500)
    for item in policy.values():
        if not isinstance(item, dict) or set(item) != {"status", "value"} or item.get("status") not in {"APPROVED", "NOT_APPROVED"}:
            raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Approved policy state is invalid.", 500)
        if item["status"] == "NOT_APPROVED" and item.get("value") is not None:
            raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Unapproved policy values must be absent.", 500)
    lineage = profile["source_lineage"]
    lineage_fields = {"opportunity_id", "source_ref", "source_fingerprint", "review_event_id", "draft_fingerprint"}
    if not isinstance(lineage, dict) or set(lineage) != lineage_fields:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Source lineage is required.", 500)
    _require_text(lineage.get("opportunity_id"), "source_lineage.opportunity_id")
    _require_text(lineage.get("source_ref"), "source_lineage.source_ref", maximum=512)
    _require_fingerprint(lineage.get("source_fingerprint"), "source_lineage.source_fingerprint")
    _require_text(lineage.get("review_event_id"), "source_lineage.review_event_id")
    _require_fingerprint(lineage.get("draft_fingerprint"), "source_lineage.draft_fingerprint")
    decision = profile["creation_decision"]
    if not isinstance(decision, dict) or set(decision) != {"decision", "decided_at"} or decision.get("decision") != CREATE_APPROVAL:
        raise ChannelProfileLifecycleError("PROFILE_SCHEMA_INVALID", "Creation decision lineage is invalid.", 500)
    _require_timestamp(decision.get("decided_at"), "creation_decision.decided_at")
    _require_timestamp(profile["created_at"], "created_at")
    _require_timestamp(profile["updated_at"], "updated_at")
    return profile


def load_lifecycle_profile(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ChannelProfileLifecycleError("PROFILE_STORAGE_INVALID", "A lifecycle profile could not be read.", 500) from exc
    return validate_lifecycle_profile(payload, expected_slug=path.parent.name)


def list_lifecycle_profiles(root: Path | str) -> list[dict[str, Any]]:
    resolved_root = Path(root).resolve()
    profiles: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    channels_dir = resolved_root / "channels"
    if not channels_dir.exists():
        return profiles
    for path in sorted(channels_dir.glob(f"*/{PROFILE_FILENAME}")):
        profile = load_lifecycle_profile(path)
        channel_id = profile["channel_id"]
        if channel_id in seen_ids:
            raise ChannelProfileLifecycleError("PROFILE_IDENTITY_COLLISION", "Duplicate lifecycle channel_id detected.", 500)
        seen_ids.add(channel_id)
        profiles.append(profile)
    return profiles


def get_lifecycle_profile(root: Path | str, channel_id: str) -> dict[str, Any] | None:
    requested = _require_text(channel_id, "channel_id", maximum=128)
    return next((profile for profile in list_lifecycle_profiles(root) if profile["channel_id"] == requested), None)


def _creation_material(profile: dict[str, Any]) -> dict[str, Any]:
    return {
        "channel_id": profile["channel_id"],
        "channel_slug": profile["channel_slug"],
        "display_name": profile["display_name"],
        "workflow": profile["workflow"],
        "approved_policy": profile["approved_policy"],
        "source_lineage": profile["source_lineage"],
        "creation_decision": profile["creation_decision"]["decision"],
    }


def _write_profile_file(path: Path, profile: dict[str, Any]) -> None:
    path.write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    try:
        staged = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ChannelProfileLifecycleError("PROFILE_STORAGE_INVALID", "The staged lifecycle profile could not be read.", 500) from exc
    validate_lifecycle_profile(staged, expected_slug=profile["channel_slug"])


def _publish_workspace(staged_dir: Path, channel_dir: Path) -> None:
    os.replace(staged_dir, channel_dir)


def _write_json_atomic(path: Path, profile: dict[str, Any]) -> None:
    payload = json.dumps(profile, indent=2, ensure_ascii=False) + "\n"
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        validate_lifecycle_profile(json.loads(Path(temp_name).read_text(encoding="utf-8")), expected_slug=path.parent.name)
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def _normalize_create_command(command: Any) -> dict[str, Any]:
    payload = _reject_unknown(command, CREATE_FIELDS)
    try:
        channel_slug = channel_workspace.validate_channel_slug(payload.get("channel_slug"))
        channel_id = channel_workspace.validate_channel_slug(payload.get("channel_id"))
    except channel_workspace.ChannelWorkspaceError as exc:
        raise ChannelProfileLifecycleError("INVALID_PROFILE_COMMAND", str(exc)) from exc
    return {
        "channel_id": channel_id,
        "channel_slug": channel_slug,
        "display_name": _require_text(payload.get("display_name"), "display_name", maximum=120),
        "opportunity_id": _require_text(payload.get("opportunity_id"), "opportunity_id"),
        "source_fingerprint": _require_fingerprint(payload.get("source_fingerprint"), "source_fingerprint"),
        "review_event_id": _require_text(payload.get("review_event_id"), "review_event_id"),
        "draft_fingerprint": _require_fingerprint(payload.get("draft_fingerprint"), "draft_fingerprint"),
        "owner_approval_decision": _require_text(payload.get("owner_approval_decision"), "owner_approval_decision", maximum=64),
        "workflow": _validate_workflow_binding(payload.get("workflow_binding")),
        "approved_policy": _validate_approved_policy(payload.get("approved_policy_fields")),
    }


def _verify_draft(root: Path, command: dict[str, Any]) -> dict[str, Any]:
    draft = channel_draft_readiness.build_channel_draft_readiness_view(root, command["opportunity_id"])
    source = draft.get("source_opportunity") or {}
    review = draft.get("review_lineage") or {}
    if source.get("opportunity_level") != "NICHE_LEVEL":
        raise ChannelProfileLifecycleError("OPPORTUNITY_NOT_NICHE_LEVEL", "The selected opportunity is not NICHE_LEVEL.", 409)
    if source.get("identity_status") != "PRESENT" or source.get("opportunity_id") != command["opportunity_id"]:
        raise ChannelProfileLifecycleError("OPPORTUNITY_IDENTITY_INVALID", "The selected opportunity identity is unavailable.", 409)
    if review.get("projected_state") != "SHORTLISTED":
        raise ChannelProfileLifecycleError("OPPORTUNITY_NOT_SHORTLISTED", "The selected opportunity is not SHORTLISTED.", 409)
    if draft.get("draft_status") != "READY_FOR_OWNER_REVIEW":
        raise ChannelProfileLifecycleError("DRAFT_NOT_READY", "The channel draft is not ready for owner review.", 409)
    if source.get("source_fingerprint") != command["source_fingerprint"]:
        raise ChannelProfileLifecycleError("STALE_SOURCE_FINGERPRINT", "The source opportunity fingerprint has changed.", 409)
    if review.get("latest_event_id") != command["review_event_id"]:
        raise ChannelProfileLifecycleError("STALE_REVIEW_EVENT", "The owner review event has changed.", 409)
    if review.get("source_evidence_changed_since_review") is not False:
        raise ChannelProfileLifecycleError("STALE_REVIEW_SOURCE", "The source evidence has changed since owner review.", 409)
    if draft.get("draft_fingerprint") != command["draft_fingerprint"]:
        raise ChannelProfileLifecycleError("STALE_DRAFT_FINGERPRINT", "The channel draft fingerprint has changed.", 409)
    if command["owner_approval_decision"] != CREATE_APPROVAL:
        raise ChannelProfileLifecycleError("OWNER_APPROVAL_REQUIRED", "Explicit provisional lifecycle approval is required.", 403)
    return draft


def _verify_workflow_binding(root: Path, workflow: dict[str, Any]) -> None:
    if workflow["status"] == "DEFERRED":
        return
    binding = workflow["binding"]
    try:
        registry = channel_workflow.load_workflow_registry(root)
        workflow_entry = registry["workflows"].get(binding["workflow_profile_id"])
        version_entry = workflow_entry["versions"].get(binding["workflow_version"]) if workflow_entry else None
        if version_entry is None or version_entry["status"] not in channel_workflow.SUPPORTED_VERSION_STATUSES:
            raise ChannelProfileLifecycleError("WORKFLOW_BINDING_INVALID", "The requested workflow binding is not active.", 409)
        if version_entry["definition_sha256"] != binding["workflow_definition_sha256"]:
            raise ChannelProfileLifecycleError("WORKFLOW_BINDING_INVALID", "The requested workflow digest does not match the registry.", 409)
        channel_workflow.load_workflow_definition(
            root,
            binding["workflow_profile_id"],
            binding["workflow_version"],
        )
    except channel_workflow.ChannelWorkflowError as exc:
        raise ChannelProfileLifecycleError("WORKFLOW_BINDING_INVALID", exc.message, 409) from exc


def _assert_internal_identity_available(root: Path, command: dict[str, Any]) -> None:
    for channel in channel_workspace.list_channels(root):
        if channel["channel_slug"] == command["channel_slug"] or channel["channel_slug"] == command["channel_id"]:
            raise ChannelProfileLifecycleError("PROFILE_IDENTITY_COLLISION", "The channel ID or slug already exists.", 409)
    for profile in list_lifecycle_profiles(root):
        if profile["channel_id"] == command["channel_id"] or profile["channel_slug"] == command["channel_slug"]:
            raise ChannelProfileLifecycleError("PROFILE_IDENTITY_COLLISION", "The channel ID or slug already exists.", 409)


def create_provisional_channel_profile(
    root: Path | str,
    command: dict[str, Any],
    *,
    now_iso: str | None = None,
) -> dict[str, Any]:
    with _PROFILE_WRITE_LOCK:
        return _create_provisional_channel_profile_locked(root, command, now_iso=now_iso)


def _create_provisional_channel_profile_locked(
    root: Path | str,
    command: dict[str, Any],
    *,
    now_iso: str | None = None,
) -> dict[str, Any]:
    resolved_root = Path(root).resolve()
    normalized = _normalize_create_command(command)
    draft = _verify_draft(resolved_root, normalized)
    _verify_workflow_binding(resolved_root, normalized["workflow"])
    paths = channel_workspace.canonical_channel_paths(resolved_root, normalized["channel_slug"])
    target = paths.channel_dir / PROFILE_FILENAME
    if target.exists():
        existing = load_lifecycle_profile(target)
        proposed_material = {
            "channel_id": normalized["channel_id"],
            "channel_slug": normalized["channel_slug"],
            "display_name": normalized["display_name"],
            "workflow": normalized["workflow"],
            "approved_policy": normalized["approved_policy"],
            "source_lineage": {
                "opportunity_id": normalized["opportunity_id"],
                "source_ref": draft["source_opportunity"]["source_ref"],
                "source_fingerprint": normalized["source_fingerprint"],
                "review_event_id": normalized["review_event_id"],
                "draft_fingerprint": normalized["draft_fingerprint"],
            },
            "creation_decision": normalized["owner_approval_decision"],
        }
        if _creation_material(existing) == proposed_material:
            return existing
        raise ChannelProfileLifecycleError("PROFILE_CREATION_CONFLICT", "A conflicting lifecycle profile already exists.", 409)
    if paths.channel_dir.exists():
        raise ChannelProfileLifecycleError("PROFILE_IDENTITY_COLLISION", "The canonical channel workspace already exists.", 409)
    _assert_internal_identity_available(resolved_root, normalized)

    created_at = now_iso or utc_now_iso()
    _require_timestamp(created_at, "created_at")
    profile = {
        "schema_name": SCHEMA_NAME,
        "schema_version": SCHEMA_VERSION,
        "channel_id": normalized["channel_id"],
        "channel_slug": normalized["channel_slug"],
        "display_name": normalized["display_name"],
        "workspace_path": _relative_to_root(resolved_root, paths.channel_dir),
        "lifecycle_state": "DRAFT_UNBOUND",
        "external_youtube_identity": {
            "youtube_channel_id": None,
            "youtube_handle": None,
            "oauth_reference": None,
            "publishing_authorization": None,
            "bound_at": None,
            "bind_decision": None,
        },
        "workflow": normalized["workflow"],
        "production_style": {
            "status": "DEFERRED",
            "applicability": "NOT_APPLICABLE_TO_CURRENT_PROFILE_CONTRACT",
            "value": None,
        },
        "approved_policy": normalized["approved_policy"],
        "source_lineage": {
            "opportunity_id": normalized["opportunity_id"],
            "source_ref": draft["source_opportunity"]["source_ref"],
            "source_fingerprint": normalized["source_fingerprint"],
            "review_event_id": normalized["review_event_id"],
            "draft_fingerprint": normalized["draft_fingerprint"],
        },
        "creation_decision": {
            "decision": normalized["owner_approval_decision"],
            "decided_at": created_at,
        },
        "created_at": created_at,
        "updated_at": created_at,
    }
    validate_lifecycle_profile(profile, expected_slug=normalized["channel_slug"])

    paths.channels_dir.mkdir(parents=True, exist_ok=True)
    staged_dir = Path(tempfile.mkdtemp(prefix=f".{normalized['channel_slug']}.", dir=str(paths.channels_dir)))
    try:
        _write_profile_file(staged_dir / PROFILE_FILENAME, profile)
        _publish_workspace(staged_dir, paths.channel_dir)
    except Exception as exc:
        shutil.rmtree(staged_dir, ignore_errors=True)
        if target.exists():
            existing = load_lifecycle_profile(target)
            if _creation_material(existing) == _creation_material(profile):
                return existing
        if isinstance(exc, ChannelProfileLifecycleError):
            raise
        raise ChannelProfileLifecycleError("PROFILE_WRITE_FAILED", "The provisional profile could not be committed atomically.", 500) from exc
    return load_lifecycle_profile(target)


def _normalize_bind_command(command: Any) -> dict[str, str]:
    payload = _reject_unknown(command, BIND_FIELDS)
    expected = _require_text(payload.get("expected_lifecycle_state"), "expected_lifecycle_state", maximum=32)
    if expected != "DRAFT_UNBOUND":
        raise ChannelProfileLifecycleError("INVALID_PROFILE_COMMAND", "expected_lifecycle_state must be DRAFT_UNBOUND.")
    approval = _require_text(payload.get("owner_approval_decision"), "owner_approval_decision", maximum=64)
    if approval != BIND_APPROVAL:
        raise ChannelProfileLifecycleError("OWNER_APPROVAL_REQUIRED", "Explicit YouTube identity binding approval is required.", 403)
    return {
        "expected_lifecycle_state": expected,
        "youtube_channel_id": _require_text(payload.get("youtube_channel_id"), "youtube_channel_id", maximum=256),
        "youtube_handle": _require_text(payload.get("youtube_handle"), "youtube_handle", maximum=256),
        "owner_approval_decision": approval,
        "bind_decision_reference": _require_text(payload.get("bind_decision_reference"), "bind_decision_reference", maximum=256),
    }


def _binding_matches(profile: dict[str, Any], command: dict[str, str]) -> bool:
    external = profile["external_youtube_identity"]
    decision = external.get("bind_decision") or {}
    return (
        external.get("youtube_channel_id") == command["youtube_channel_id"]
        and str(external.get("youtube_handle") or "").strip().casefold() == command["youtube_handle"].casefold()
        and decision.get("decision") == command["owner_approval_decision"]
        and decision.get("reference") == command["bind_decision_reference"]
    )


def _assert_external_identity_available(root: Path, current_channel_id: str, command: dict[str, str]) -> None:
    requested_handle = command["youtube_handle"].casefold()
    for channel in channel_workspace.list_channels(root):
        if channel["youtube_channel_id"] == command["youtube_channel_id"]:
            raise ChannelProfileLifecycleError("YOUTUBE_IDENTITY_COLLISION", "The YouTube channel ID is already bound.", 409)
        if channel["youtube_handle"].strip().casefold() == requested_handle:
            raise ChannelProfileLifecycleError("YOUTUBE_HANDLE_COLLISION", "The normalized YouTube handle is already bound.", 409)
    for profile in list_lifecycle_profiles(root):
        if profile["channel_id"] == current_channel_id:
            continue
        external = profile["external_youtube_identity"]
        if external.get("youtube_channel_id") == command["youtube_channel_id"]:
            raise ChannelProfileLifecycleError("YOUTUBE_IDENTITY_COLLISION", "The YouTube channel ID is already bound.", 409)
        if str(external.get("youtube_handle") or "").strip().casefold() == requested_handle:
            raise ChannelProfileLifecycleError("YOUTUBE_HANDLE_COLLISION", "The normalized YouTube handle is already bound.", 409)


def bind_youtube_identity(
    root: Path | str,
    channel_id: str,
    command: dict[str, Any],
    *,
    now_iso: str | None = None,
) -> dict[str, Any]:
    with _PROFILE_WRITE_LOCK:
        return _bind_youtube_identity_locked(root, channel_id, command, now_iso=now_iso)


def _bind_youtube_identity_locked(
    root: Path | str,
    channel_id: str,
    command: dict[str, Any],
    *,
    now_iso: str | None = None,
) -> dict[str, Any]:
    resolved_root = Path(root).resolve()
    requested_id = _require_text(channel_id, "channel_id", maximum=128)
    normalized = _normalize_bind_command(command)
    current = get_lifecycle_profile(resolved_root, requested_id)
    if current is None:
        raise ChannelProfileLifecycleError("CHANNEL_PROFILE_NOT_FOUND", "The provisional channel profile was not found.", 404)
    if current["lifecycle_state"] == "BOUND":
        if _binding_matches(current, normalized):
            return current
        raise ChannelProfileLifecycleError("YOUTUBE_IDENTITY_REPLACEMENT_NOT_ALLOWED", "A different YouTube identity cannot replace the existing binding.", 409)
    if current["lifecycle_state"] != normalized["expected_lifecycle_state"]:
        raise ChannelProfileLifecycleError("STALE_LIFECYCLE_STATE", "The lifecycle state changed before binding.", 409)
    _assert_external_identity_available(resolved_root, requested_id, normalized)
    bound_at = now_iso or utc_now_iso()
    _require_timestamp(bound_at, "bound_at")
    updated = deepcopy(current)
    updated["lifecycle_state"] = "BOUND"
    updated["external_youtube_identity"] = {
        "youtube_channel_id": normalized["youtube_channel_id"],
        "youtube_handle": normalized["youtube_handle"],
        "oauth_reference": None,
        "publishing_authorization": None,
        "bound_at": bound_at,
        "bind_decision": {
            "decision": normalized["owner_approval_decision"],
            "reference": normalized["bind_decision_reference"],
            "decided_at": bound_at,
        },
    }
    updated["updated_at"] = bound_at
    validate_lifecycle_profile(updated, expected_slug=updated["channel_slug"])
    path = lifecycle_path(resolved_root, updated["channel_slug"])
    try:
        _write_json_atomic(path, updated)
    except ChannelProfileLifecycleError:
        raise
    except Exception as exc:
        raise ChannelProfileLifecycleError("PROFILE_WRITE_FAILED", "The YouTube identity binding could not be committed atomically.", 500) from exc
    return load_lifecycle_profile(path)

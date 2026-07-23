# Provisional Channel Profile Lifecycle V1

Status: implemented.

Contract name: `provisional-channel-profile-lifecycle`

Contract version: `1.0.0`

Canonical implementation: `src/research_system/content_development/legacy/channel_profile_lifecycle.py`

Runtime record: `channels/{channel_slug}/channel_profile_lifecycle.json`

This contract adds a lifecycle layer beside the existing bound `channel.json` contract. It does not weaken or migrate `channel.json`, `schemas/1.0.0/channel_profile.schema.json`, or the `channel-profile-registry-view/1.0.0` projection.

## Identity Boundary

Internal identity is created first and contains:

- `channel_id`, `channel_slug`, and `display_name`;
- the canonical relative workspace path resolved by `channel_workspace.canonical_channel_paths`;
- immutable opportunity, review-event, source-fingerprint, and draft-fingerprint lineage;
- the explicit owner creation decision and service timestamps.

External YouTube identity is separate and contains nullable:

- `youtube_channel_id`;
- `youtube_handle`;
- OAuth reference;
- publishing authorization;
- `bound_at` and bind-decision lineage.

At provisional creation, every external field is JSON `null`. Placeholder strings are not persisted. This contract never stores credentials.

## Lifecycle States

- `DRAFT_UNBOUND`: the internal profile and canonical workspace exist; no public YouTube identity is bound.
- `BOUND`: a separate owner-authorized command atomically attached a YouTube channel ID and handle.

`BOUND` is the only additional state needed for the explicit transition. Rebinding and unbinding are outside V1.

## Provisional Creation

Service: `create_provisional_channel_profile(root, command)`

API: `POST /api/v2/channel-profiles`

The command requires internal identity, opportunity ID, source fingerprint, review event ID, draft fingerprint, and `APPROVE_PROVISIONAL_CHANNEL_LIFECYCLE`. It re-reads the authoritative draft and accepts creation only when the source is a present `NICHE_LEVEL` identity, the projected review state is `SHORTLISTED`, readiness is `READY_FOR_OWNER_REVIEW`, and all supplied lineage matches.

The service validates slug syntax, bounded strings, unknown fields, identity uniqueness, and canonical workspace availability. Client-selected paths, timestamps, YouTube identity, OAuth data, and credential fields are rejected.

Workflow binding is optional. When omitted it is persisted as `DEFERRED` with no selected profile or version. Production style is `DEFERRED` and `NOT_APPLICABLE_TO_CURRENT_PROFILE_CONTRACT`. Language and geography remain `NOT_APPROVED` unless the owner supplies explicit approved policy fields; source evidence hints are never promoted automatically.

The complete profile is validated in a staging directory and the directory is atomically published. A failure removes the staged directory. A materially identical retry returns the existing profile; a retry with different identity, lineage, workflow, policy, or display name fails closed.

## YouTube Identity Binding

Service: `bind_youtube_identity(root, channel_id, command)`

API: `POST /api/v2/channel-profiles/{channel_id}/youtube-identity`

Binding requires an existing lifecycle profile, expected state `DRAFT_UNBOUND`, a non-empty YouTube channel ID and handle, `APPROVE_YOUTUBE_IDENTITY_BINDING`, and a bind decision reference. The service checks uniqueness against legacy bound profiles and lifecycle profiles. Channel IDs are compared after trimming; handles are compared after trimming and case-folding, without inventing a YouTube format rule.

The file replacement is atomic. An identical retry returns the bound profile. A different replacement, stale state, duplicate ID, or normalized duplicate handle is rejected. Internal identity and creation lineage are preserved. No OAuth, provider, browser, or YouTube call occurs.

## Registry Compatibility

`build_channel_profile_registry_view` continues to return the existing top-level fields and keeps `registry_location` as `channels/*/channel.json`. It additionally projects:

- legacy bound profiles as lifecycle `BOUND` without rewriting them;
- lifecycle records from `channels/*/channel_profile_lifecycle.json`;
- nullable top-level YouTube fields for old callers;
- structured `external_youtube_identity`, `lifecycle_state`, workflow status, approved policy, and lineage for new callers.

Legacy Mist of Ages paths, YouTube identity, workflow binding, and persisted files remain unchanged. Registry reads do not migrate or rewrite profiles.

## UI Boundary

The Profiles / Opportunities workspace shows `Create Provisional Channel Profile` only for loaded drafts whose readiness is `READY_FOR_OWNER_REVIEW`. The owner enters a slug and display name; channel ID mirrors the slug. The action displays YouTube identity as not bound, workflow and production style as deferred, and language/geography as evidence hints only.

Profiles in `DRAFT_UNBOUND` expose a separate `Bind YouTube Identity` form with channel ID, handle, and explicit confirmation. The UI has no OAuth or provider action in this lifecycle.

## Validation Fixture

`validation_soldiers_following_generals` is an internal validation fixture for Research System development. It is not an approved niche, business strategy, production channel, publishing strategy, project, topic, or Production Package. Its workflow, production style, language policy, geography policy, and external identity remain unselected at creation.

## Non-Goals

V1 does not create a YouTube channel, perform OAuth, store credentials, call providers, choose a workflow or style, approve evidence hints as policy, create a project/topic/package, run research, activate production, publish content, rebind identity, or unbind identity.

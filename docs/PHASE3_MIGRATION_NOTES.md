# Phase 3 Migration Notes

## Repository

The clean implementation target is `work/research_system/`. Canonical snapshots remain read-only under the audit workspace.

## Retained Behaviors

- Layered configuration and legacy API-key input compatibility.
- Secret redaction and safe logging.
- urllib-based low-dependency YouTube request behavior.
- Typed HTTP/API/retry categories and bounded backoff.
- Page-token pagination and batch-oriented infrastructure.
- ISO duration/date parsing and UTC anchors.
- Atomic file replacement, optional fsync, checksums, deterministic JSON.
- Collector-style deterministic cache behavior with stronger diagnostics.
- Phase 2 schemas and policy invariants.
- Legacy unknown-field preservation.

## Intentional Changes

- Shared config uses JSON instead of adopting the Dataset YAML dependency; old wrappers retain their own input parser during migration.
- Strict malformed parser errors replace silent zero/default behavior where ambiguity would corrupt evidence.
- Retry policy names total attempts explicitly and accepts injected sleeper.
- Paths are portable references; runtime absolute paths are resolved only at the boundary.
- API/logging helpers redact query secrets before log rendering.
- Cache corruption is a diagnosed miss; cache remains non-canonical.
- Full workflow transaction recovery is not generalized into Shared Core.

## Remaining Duplicates

- Market Scanner and both standalone scripts still carry API, parsing, pagination, and output helpers.
- Competitor Dataset still owns its current client/config/io implementation until a wrapper migration.
- YT Input Collector still owns `youtube_research_core.py` and its workflow atomic transaction engine.
- Root compatibility launchers are unchanged.

These duplicates are expected until Phase 4 migrates Topic Scan and Video Probe behind Shared Core.

## Data Safety

No channel workspace, token, API key file, cache, or private channel data was copied. No source snapshot was modified. Schema and example files were copied byte-identically and verified by checksum.

## Phase 4 Readiness

Ready prerequisites:

- API transport, retry, pagination, parsers, cache, manifests, schemas, policies, storage, and compatibility protocols are tested.
- Topic/probe legacy fixtures can import without silent field loss.
- Old commands remain untouched and warnings remain disabled.

Phase 4 still needs a locked specification covering exact wrapper commands, output parity/golden fixtures, key-pool compatibility, and cutover/rollback rules. No Topic Scan or Video Probe business implementation was migrated in Phase 3.


# Risk Register

## Phase 6 Additions

| Risk | State | Mitigation |
|---|---|---|
| Cross-project or cross-channel mix | MITIGATED | composite paths and project/channel/package checks |
| Approved package mutates silently | MITIGATED | same-version identity lock |
| Forbidden evidence reaches handoff | MITIGATED | frozen schema and red-team fail-closed policy |
| Existing workspace is rewritten | MITIGATED | side-by-side manifests and reopen byte tests |
| Legacy transaction drift | MITIGATED | source-exact R4A3C engine and parity |
| Full Collector suite is slow | OPEN/CONTROLLED | split fast/slow suites; canonical run measured 231 seconds |
| Mocked tests require a key string | ACCEPTED | in-process offline placeholder; no file or network |
| Prompt provenance has old absolute paths | ACCEPTED/ISOLATED | compatibility asset excluded from portable handoff |
| No live LLM/content acceptance | ACCEPTED | synthetic fixture is labeled; manual mode retained |
| Public-release license unresolved | OPEN | internal use only |

## Phase 5 Additions

| Risk | State | Mitigation |
|---|---|---|
| Operator workspace and public competitor IDs are conflated | MITIGATED | explicit `channel_id`, `youtube_channel_id`, and stable `competitor_id` bridge |
| Resume crosses run/channel parameters | MITIGATED | version/schema/target/parameter resume identity |
| Missing asset removes video record | MITIGATED | portable thumbnail reference and explicit transcript status |
| Full-tool policy duplicates Phase 4 services | MITIGATED | Topic Scan and Video Probe invoked internally |
| Legacy YAML ambiguity | OPEN/CONTROLLED | wrapper-only adapter; unknown keys are not canonical state |
| No runtime API key for live acceptance | ACCEPTED | report `SKIPPED_NO_API_KEY`; offline acceptance remains authoritative |
| Source license for public release is unresolved | OPEN | internal use only; no public release |
| Historical Phase 4 tag omitted ignored Shared Core source packages | MITIGATED IN PHASE 5 | Phase 5 tracks packages; historical rollback rehearsal overlays them before tests |
| Windows `core.autocrlf` changes checksum-sensitive schema bytes in a clean worktree | MITIGATED | rollback rehearsal checks out `schemas` and `examples` with `core.autocrlf=false` |

| ID | Risk | State | Control |
|---|---|---|---|
| P4-R1 | Legacy behavior drifts during extraction | Closed | Exact offline file/stdout parity against canonical scripts |
| P4-R2 | API key leaks through diagnostics | Controlled | Secret-safe client, index-only pool events, scans, ignored key files |
| P4-R3 | Empty baseline produces a false outlier | Closed | `INSUFFICIENT_BASELINE`, null outlier, `PARTIAL` run, warning |
| P4-R4 | Phase 2 lacks collection schemas | Accepted | JSON arrays contain individually validated frozen records; manifest indexes file/checksum |
| P7-R1 | Live YouTube smoke is not exercised without an operator key | ACCEPTED | conditional scripts report `SKIPPED_NO_API_KEY`; offline release is not blocked |
| P7-R2 | POSIX runtime is unavailable on the Windows acceptance host | ACCEPTED | POSIX scripts are maintained alongside PowerShell; syntax/runtime must be rerun on a POSIX host |
| P7-R3 | Canonical V3 source provenance contains a non-portable donor-machine path | MITIGATED | repository asset remains byte-identical; runtime wheel and internal ZIP exclude only `source_provenance.json` |
| P7-R4 | ZIP cannot contain its own final SHA-256 without a circular checksum | MITIGATED | package contains payload checksums; final ZIP SHA-256 and authoritative manifest are external sidecars |
| P7-R5 | Project-wide public licensing remains unresolved | OPEN | internal-only release; no PyPI, public GitHub release, or new license grant |
| LIVE-R1 | First real API acceptance is blocked by runtime HTTPS egress | CLOSED | Host-capable worker restored TCP 443; urllib, Invoke-WebRequest, curl, Shared Core, and all four live workflows completed |
| LIVE-R2 | Runtime key file is local and untracked in the repository root | ACCEPTED_LOCAL | never commit/package it; load only into process environment and remove after operator use |
| LIVE-R3 | Valid YouTube video IDs can begin with `-`, outside frozen schema 1.0.0 stable-ID syntax | MITIGATED IN 0.5.1 | Topic and Market scans retain schema-valid candidates, record excluded source IDs explicitly, and mark the run `PARTIAL`; schema 1.0.0 remains unchanged |
| P4-R5 | Required run-level `channel_id` conflicts with multi-channel scan | Accepted | Stable `multi_channel` compatibility ID, documented; no schema mutation |
| P4-R6 | Live API behavior remains unverified without a key | Conditional | Live scripts report `SKIPPED_NO_API_KEY`; offline API shapes and failures are covered |
| P4-R7 | Full business modules appear migrated | Controlled | Status reports only Topic Scan and Video Probe `READY`; remaining work `NOT_MIGRATED` |
| P4-R8 | Source licensing is unresolved | Open | Internal-use only; `LICENSE_STATUS.md` retained; no public release |
| P4-R9 | Legacy single-page upload request misses more than 50 items | Accepted parity | Preserved exactly and documented; no Phase 4 selection change |

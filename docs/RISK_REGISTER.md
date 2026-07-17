# Risk Register

| ID | Risk | State | Control |
|---|---|---|---|
| P4-R1 | Legacy behavior drifts during extraction | Closed | Exact offline file/stdout parity against canonical scripts |
| P4-R2 | API key leaks through diagnostics | Controlled | Secret-safe client, index-only pool events, scans, ignored key files |
| P4-R3 | Empty baseline produces a false outlier | Closed | `INSUFFICIENT_BASELINE`, null outlier, `PARTIAL` run, warning |
| P4-R4 | Phase 2 lacks collection schemas | Accepted | JSON arrays contain individually validated frozen records; manifest indexes file/checksum |
| P4-R5 | Required run-level `channel_id` conflicts with multi-channel scan | Accepted | Stable `multi_channel` compatibility ID, documented; no schema mutation |
| P4-R6 | Live API behavior remains unverified without a key | Conditional | Live scripts report `SKIPPED_NO_API_KEY`; offline API shapes and failures are covered |
| P4-R7 | Full business modules appear migrated | Controlled | Status reports only Topic Scan and Video Probe `READY`; remaining work `NOT_MIGRATED` |
| P4-R8 | Source licensing is unresolved | Open | Internal-use only; `LICENSE_STATUS.md` retained; no public release |
| P4-R9 | Legacy single-page upload request misses more than 50 items | Accepted parity | Preserved exactly and documented; no Phase 4 selection change |

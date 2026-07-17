# Phase 7 Test Report

Date: 2026-07-18

- Phase 6 baseline pre-flight: `200 passed, 39 subtests passed`; slow `3 passed`.
- Phase 7 final fast/default suite: `207 passed, 39 subtests passed`.
- Phase 7 slow suite: `4 passed`.
- Explicit schema/end-to-end gate: `26 passed, 10 subtests passed`.
- Compatibility/parity suite: `25 passed`.
- Compile check: PASS.
- Full deterministic offline flow: PASS; 109 schema records validated.
- Negative flows: HOLD, REJECT, blocked Evidence Ledger, package mismatch, checksum failure, and two-channel isolation PASS.
- CLI acceptance: all 10 public subcommand help and invalid-input contracts PASS; seven non-API operational commands PASS.
- Clean Windows install: PASS from a new virtual environment and neutral working directory.
- Phase 4/5/6 regressions: PASS.
- Rollback points Phase 3-6: PASS.
- POSIX execution: unavailable on this Windows host; scripts supplied and retained as a documented risk.
- Live YouTube acceptance: `SKIPPED_NO_API_KEY`.

No default test calls an external LLM, YouTube Auto, TTS, rendering, image generation, upload, or analytics ingestion.

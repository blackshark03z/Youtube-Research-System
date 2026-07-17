# Phase 6 Test Report

Date: 2026-07-17

## Results

- Fast/default offline: `200 passed, 39 subtests passed` in 27.03 seconds.
- Slow filesystem/end-to-end: `3 passed` in 2.03 seconds.
- Compile: PASS for source, tests, wrappers, and acceptance scripts.
- Offline acceptance: `OFFLINE_PASS`.
- Phase 4 parity: PASS.
- Phase 5 parity: PASS.
- Collector parity: PASS.
- Secret scan: PASS.
- Phase 5 rollback rehearsal: PASS (`134 passed, 39 subtests passed`; `2 passed` slow; compile PASS).

Coverage maps all 108 required acceptance items across Topic Decision, project state/isolation, prompt/parser, content artifacts, handoff, legacy parity, and end-to-end tests.

Canonical Collector evidence: 631 initial passes, 9 missing-key precondition errors, 2 skips; the affected 28 mocked tests passed with an in-process offline placeholder and no network. Composite effective result: 640 passes, 2 skips.

No default test calls YouTube, an LLM, YouTube Auto, upload, TTS, rendering, or image generation.

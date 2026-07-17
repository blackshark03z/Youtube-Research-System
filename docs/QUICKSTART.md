# RESEARCH Quickstart

1. Install with the command in `INSTALLATION.md`.
2. Confirm readiness with `python -m research_system status`.
3. Select the portfolio and channel workspace.
4. Run market/topic research and collect competitor evidence.
5. Record an explicit PRODUCE, HOLD, or REJECT decision.
6. For PRODUCE, create a channel-scoped content project.
7. Complete research, Evidence Ledger, approved package, narration, and red-team review.
8. Validate and export the production handoff.

The handoff directory must contain only `content.md`, `publishing_package.md`, and `production_handoff.json`.

For a key-free system check:

```text
powershell -ExecutionPolicy Bypass -File .\scripts\run_phase7_offline_acceptance.ps1
```

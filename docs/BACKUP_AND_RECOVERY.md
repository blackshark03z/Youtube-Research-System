# Backup And Recovery

Back up the entire portfolio/channel workspace before upgrades or operator-led migration. A useful backup preserves relative paths, timestamps where possible, channel/project manifests, workflow bindings, prompt references, transaction records, and all project artifacts.

Recovery procedure:

1. Stop writes to the affected workspace.
2. Copy the workspace to a separate recovery location.
3. Inspect transaction and recovery state.
4. Run read-only project status and validation.
5. Resume through the existing recovery API or restore the last known-good backup.
6. Re-export handoff as a new version after integrity passes.

Never reset the accepted repository to repair user data. Repository rollback and workspace recovery are separate operations.

Release rollback points are `phase3-baseline-v0.1.0`, `phase4-topic-scan-video-probe-v0.2.0`, `phase5-market-competitor-v0.3.0`, and `phase6-research-system-complete-v0.4.0`.

# Phase 6 Rollback Plan

Baseline tag: `phase5-market-competitor-v0.3.0`

Acceptance workspace rollback must be rehearsed in a separate clean worktree. Do not reset the active acceptance workspace.

Verification:

1. Confirm the Phase 6 commit descends from the Phase 5 tag.
2. Create a temporary worktree at the Phase 5 tag.
3. Use the tracked Phase 5 checkout unchanged; apply the historical Shared Core overlay only if the host requires that documented compatibility workaround.
4. Run Phase 5 fast and slow suites.
5. Remove the temporary worktree.

Rehearsal result (2026-07-17): PASS. A detached clean worktree at `phase5-market-competitor-v0.3.0` completed `134 passed, 39 subtests passed`, `2 passed` in the slow suite, and source/script compilation. The temporary worktree was removed and the active Phase 6 workspace was not reset or modified.

Operational rollback routes commands back to Phase 5. It never reverse-copies, deletes, or rewrites channel/project workspaces. Phase 6 sidecar manifests and handoff exports may remain; Phase 5 ignores them.

The authorized emergency command, outside the acceptance workspace, is:

```text
git reset --hard phase5-market-competitor-v0.3.0
```

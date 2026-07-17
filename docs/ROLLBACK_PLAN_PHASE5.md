# Phase 5 Rollback Plan

Baseline tag: `phase4-topic-scan-video-probe-v0.2.0`

Acceptance tag: `phase5-market-competitor-v0.3.0`

Rollback must occur in a clean checkout or temporary worktree, never by resetting the active acceptance workspace. Verify:

```text
git merge-base --is-ancestor phase4-topic-scan-video-probe-v0.2.0 phase5-market-competitor-v0.3.0
git worktree add <temporary-path> phase4-topic-scan-video-probe-v0.2.0
```

The historical Phase 4 tag accidentally omitted `src/research_system/shared/cache` and `src/research_system/shared/secrets` because broad `.gitignore` rules matched source package names. A clean rehearsal must overlay those unchanged Shared Core packages from the Phase 5 tag before running Phase 4 tests:

```text
git -C <temporary-path> checkout phase5-market-competitor-v0.3.0 -- src/research_system/shared/cache src/research_system/shared/secrets
```

On Windows with `core.autocrlf=true`, restore checksum-sensitive schemas/examples without line-ending conversion:

```text
git -C <temporary-path> -c core.autocrlf=false checkout HEAD -- schemas examples
```

Then run Phase 4 fast and slow suites. The completed rehearsal produced `103 passed, 37 subtests passed` and `2 slow passed`. The overlay repairs package completeness only; it does not retain Phase 5 Market Scan or Dataset Build code. Remove the temporary worktree after verification. Phase 5 output directories are additive and are not canonical input for rollback.

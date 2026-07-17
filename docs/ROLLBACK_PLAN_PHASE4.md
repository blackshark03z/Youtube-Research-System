# Phase 4 Rollback Plan

Baseline commit: `66d293fcf6c15e60fd72a334b1465e0a232ebdac`  
Baseline tag: `phase3-baseline-v0.1.0`

Verification uses non-destructive Git object inspection:

```text
git rev-parse phase3-baseline-v0.1.0
git diff --stat phase3-baseline-v0.1.0..phase4-topic-scan-video-probe-v0.2.0
git show phase3-baseline-v0.1.0:src/research_system/version.py
```

An operator-approved destructive rollback, if ever required, is:

```text
git reset --hard phase3-baseline-v0.1.0
```

Acceptance does not execute reset. Preserve or export any post-tag user work before rollback. Canonical snapshots and YouTube Auto are outside this repository and are not touched by either tag.

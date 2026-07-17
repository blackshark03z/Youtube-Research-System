# Legacy CLI Contract - YT Input Collector

Canonical source: R4A3C verification snapshot, commit `58c67aba1574b1bb74902bfca5aba85bb9a56dd0c`.

## Entry Point

```text
python scripts/ui_server.py
```

The wrapper retains local port behavior, resolves the current workspace, delegates to migrated R4A3C, prints deprecation only to stderr, supports help without starting the server, and rejects unknown arguments. `python yt_input_collector.py` is an alias.

Frozen behavior:

- workspace `channels/<channel_slug>/projects/<project_slug>/`;
- identity `(channel_slug, project_slug)`;
- legacy `project.json` schema 2;
- pinned workflow and prompt checksums;
- manual prompt export and pasted-output parsing;
- legacy final files `content.md` and `publishing_package.md`;
- R4A3C atomic write, lock, revision, recovery, resume, and non-overwrite semantics.

Phase 6 adds `production_handoff.json` in a separate versioned export and does not alter the legacy ZIP contract.

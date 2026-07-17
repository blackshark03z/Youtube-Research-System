# Production Handoff Contract

Each versioned export contains exactly:

```text
content.md
publishing_package.md
production_handoff.json
```

Checks require both files, approved package, matching project/channel/package ID/version, title, thumbnail concept, narration, clean red-team policy, valid checksums, and relative paths.

Failure returns a schema-valid `BLOCKED` record and creates no export. Success is `EXPORTED`. Re-export always creates a new version and never overwrites.

`content.md` remains spoken content only; identity is in `final_output_identity.json` and the handoff. YouTube Auto is never imported, started, or called.

# Troubleshooting

`could not locate schemas/catalog.json`: reinstall version 0.5.0 from the release root; the package must include schema data files.

`YouTube API key pool is not configured`: provide a runtime key for live collection or use the offline acceptance runner.

`BLOCKED`: inspect machine-readable blocked reasons, red-team findings, package identity, and final checksums. Do not bypass by editing the handoff JSON.

`Required input artifacts are missing`: add the named project input, then rerun validation. Missing recommended evidence is a warning; missing required evidence blocks.

Prompt checksum mismatch: restore the versioned prompt asset from the accepted release. Do not normalize or rewrite prompt text.

Interrupted write: use the existing recovery path and inspect transaction records before retrying. Never delete a workspace to clear an error.

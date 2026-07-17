# Production Handoff Guide

Export only after the project is READY_FOR_HANDOFF and the approved package identity matches final content.

The exporter checks content/package existence, approval, project and channel identity, package ID/version, title, thumbnail concept, narration, forbidden claims, checksums, and portable paths. Any failed check returns BLOCKED and creates no version directory.

A successful version contains exactly:

- `content.md`
- `publishing_package.md`
- `production_handoff.json`

Every re-export creates a new version. The handoff is file-based and does not invoke YouTube Auto, rendering, upload, TTS, or image generation.

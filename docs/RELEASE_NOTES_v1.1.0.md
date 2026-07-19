# Research System v1.1.0 Release Notes

This release introduces `LONG_FORM_HIGH_DEPTH_V1`, the default for new Mist of Ages projects. It targets 15-20 minutes at 150 WPM and blocks below 15 minutes, 2,200 narration words, 7 chapters, or 6 evidence-bearing sections.

LONG_FORM approval and export now reuse one deterministic validator covering depth, Evidence Ledger coverage, source roles and independence, retention progression, anti-padding, and format. A blocked gate cannot be offset by word count, duration, or another passing gate. Topics without sufficient depth are directed to SHORT_FORM, CUSTOM, HOLD, or REJECT.

The canonical `content.md`, `publishing_package.md`, and `production_handoff.json` schema remains unchanged. YouTube Auto, Learning System, Pilot 01, and the v1.0.0 release are unchanged.

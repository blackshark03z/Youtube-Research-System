# Output Parity Report: Competitor Dataset

Result: PASS for migrated v1.1.2 business behavior.

## Compared Against Canonical Source

- Channel reference parsing and recent-upload ordering.
- Long-form, Shorts, and livestream exclusion.
- Baseline input fallback and median metrics.
- Outlier, velocity outlier, engagement, and opportunity formulas/rounding.
- Thumbnail and transcript selection decisions.
- Canonical 18-field channel CSV and 42-field video CSV ordering.
- Missing subscriber, transcript, and thumbnail handling.
- Resume identity rejection and deterministic competitor identity.

The parity test executes v1.1.2 modules from the read-only snapshot in a separate Python process. It compares metric/selector objects and byte-compares the primary CSVs, status files, checkpoint files, snapshot/growth files, JSON diagnostics, and Markdown manifest on an identical frozen collection fixture.

Unified mode emits frozen-schema records and invokes Phase 4 Video Probe internally. Reference-only thumbnail files preserve records when no downloader is available; no binary image is embedded in JSON.

Business formula, weight, threshold, and sort changes: 0.

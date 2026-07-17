# Output Parity Report: Market Scanner

Result: PASS for business behavior and legacy contract covered by canonical source.

## Compared

- Query parsing and case-insensitive deduplication.
- Query/order pagination and video/channel deduplication.
- Duration/date/history filtering.
- Channel snapshot score, candidate labels, group summaries, ranking, and rounding.
- Twelve legacy filenames, CSV field discovery/order, JSON field names/types, and text report sections.
- Canonical market/channel/video/topic records and run manifest validation.

The compatibility test imports the canonical `yt_market_scan.py` from the read-only Phase 0 extraction, freezes the clock/API fixture, executes its full main path, and compares all 12 legacy files byte-for-byte with the migrated wrapper mode. Formula-level label/group checks run separately.

## Mode Boundary

Legacy wrapper mode prioritizes legacy output. Unified mode adds frozen-schema artifacts and invokes Phase 4 Topic Scan internally. This orchestration does not alter standalone Topic Scan behavior.

Business formula, weight, threshold, and sort changes: 0.

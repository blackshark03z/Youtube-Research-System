# Topic Scan Output Parity Report

Result: `PASS - EXACT`

`test_topic_scan_legacy_outputs_match_canonical_script_exactly` imports the exact canonical script, replaces only its API transport and clock, and runs it against the same fixture and output directory as the migrated service.

Verified exactly: candidate set, minimum-duration filtering, query deduplication, order, same-format baseline IDs, median, outlier, views/day, views/subscriber, opportunity formula, rounding, JSON names/types, CSV header/order, UTF-8 BOM, filenames, TXT content, Windows line endings, and stdout. The dynamic anchor is frozen at `2026-07-17T12:00:00Z`; output paths are identical for both runs.

No scoring, weight, threshold, duration, date-window, baseline, selection, or ordering change was found.

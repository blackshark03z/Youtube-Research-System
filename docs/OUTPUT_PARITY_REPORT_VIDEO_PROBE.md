# Video Probe Output Parity Report

Result: `PASS - EXACT`

`test_video_probe_legacy_outputs_match_canonical_script_exactly` imports the exact canonical script, injects the frozen API fixture and clock, and compares the migrated compatibility output in the same directory.

Verified exactly: target/channel selection, recent upload order, baseline input set, target exclusion, median, outlier, views/day, JSON names/types, CSV header/order, UTF-8 BOM, channel slug and filenames, TXT content, Windows line endings, and stdout. The dynamic anchor is frozen at `2026-07-17T12:00:00Z`.

No metric, selection, exclusion, baseline-size, ordering, or rounding change was found.

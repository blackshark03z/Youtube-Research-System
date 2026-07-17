# Legacy CLI Contract: Competitor Dataset

Canonical version: `1.1.2`

Entry points expose `collect`, `resume`, `snapshot`, `package`, `inspect`, and `validate-config`.

## Collection Contract

- Common defaults: `--config config/app.local.yaml`, `--secrets config/secrets.local.yaml`.
- Inputs: repeated `--channel`, `--channel-list`, and Topic Scan CSV bridge.
- Defaults: 30 videos/channel, 300-second minimum, 500 uploads scanned.
- Excludes videos below the long-form threshold and live/upcoming/archived live records.
- Hidden subscriber counts remain missing, not zero.
- Baselines use videos at least seven days old; fewer than three eligible rows fall back to all collected channel rows.
- Opportunity score remains `0.7 * outlier + 0.3 * velocity_outlier`.
- Thumbnail selectors remain top views, top outlier, newest, and weak control.
- Transcript selectors remain strong, median, weak, explicit, and topic-match policies.

## Legacy Outputs

CSV field order remains the canonical 18 channel fields and 42 video fields. Compatibility mode also writes collection/thumbnail/transcript status CSV files, channel errors, run summary, and legacy manifest. Resume uses a checkpoint and rejects target, version, schema, or parameter mismatches.

The wrapper is [youtube_competitor_dataset.py](../youtube_competitor_dataset.py). Unified mode does not parse legacy YAML as canonical state.

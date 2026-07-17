# Legacy CLI Contract: Video Probe

Canonical source: `standalone_scripts/youtube_competitor_probe.py`  
SHA-256: `52E64A2592BD2AA99484400E49A74B856348DBB552B70901105C84F09C4EC205`

## Arguments

Exactly one of `--query` or `--video-id` is required. `--video-id` accepts an 11-character ID, watch URL, `youtu.be` URL, Shorts URL, embed URL, or live URL. `--recent` defaults to `12`; `--api-key` is optional; `--output-dir` defaults to `competitor_probe_output`.

Key precedence and exit behavior match Topic Scan. Query mode searches five relevance-ranked results, displays them, and selects the first.

## Outputs

The ASCII-slugged channel prefix is capped at 60 characters:

- `<channel>_probe.json`
- `<channel>_recent_videos.csv`
- `<channel>_summary.txt`

CSV order: `video_id`, `title`, `published_at`, `age_hours`, `age_days`, `duration`, `duration_seconds`, `views`, `views_per_day`, `likes`, `comments`, `url`.

Recent upload order is retained. The target is excluded from baseline; all other received uploads are included without a format filter. Median, outlier, views/day, output ordering, types, formatting, filenames, and rounding are retained exactly.

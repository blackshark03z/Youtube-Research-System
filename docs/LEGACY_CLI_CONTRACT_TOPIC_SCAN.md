# Legacy CLI Contract: Topic Scan

Canonical source: `standalone_scripts/youtube_topic_opportunity_scan.py`  
SHA-256: `14E36C460AE5F6813E528077728AFD0F56A3DB1F3367A70F3C53712CA0265253`

## Arguments

| Flag | Contract |
|---|---|
| `--query` | Required, repeatable, string |
| `--results` | Integer, default `8`, API-clamped to 1..50 |
| `--recent` | Integer, default `12`, API-clamped to 1..50 |
| `--published-days` | Integer, default `365`, lower bound used for API window is 1 day |
| `--min-duration` | Integer seconds, default `300` |
| `--api-key` | Optional explicit single key |
| `--output-dir` | Default `topic_opportunity_scan` |

Key precedence is explicit key, `YOUTUBE_API_KEY`, then `youtube_api_key.txt` in the current directory. Failure exits `1` and prints `ERROR:` to stderr.

## Outputs

- `topic_opportunities.csv`, UTF-8 BOM, CRLF on Windows.
- `topic_opportunities.json`, indented UTF-8.
- `top_opportunities.txt`, UTF-8.

CSV order: `opportunity_score`, `outlier_score`, `views`, `views_per_day`, `views_per_subscriber`, `median_recent_same_format`, `baseline_video_count`, `video_id`, `title`, `channel`, `channel_id`, `subscribers`, `channel_video_count`, `published_at`, `age_days`, `duration`, `duration_seconds`, `likes`, `comments`, `search_queries`, `best_search_rank`, `url`.

Candidates are deduplicated by first search occurrence, filtered by minimum duration, and sorted descending by opportunity score, outlier (missing as `-1`), then views/day. Baseline excludes the target and keeps only `SHORT` under 180 seconds or `LONG` otherwise. All formulas and final rounding are retained exactly.

# Legacy CLI Contract: Market Scanner

Canonical entry point: `yt_market_scan.py`

## Inputs and Defaults

| Argument | Default |
|---|---|
| `--queries-file` | `market_queries.csv` beside the script |
| `--key-file` | `youtube_api_key.txt` beside the script |
| `--output-root` | `output` beside the script |
| `--published-after` | current UTC minus 550 days |
| `--published-before` | current UTC |
| `--orders` | `viewCount,date` |
| `--pages-per-order` | `1` |
| `--region-code` | `US` |
| `--relevance-language` | `en` |
| `--min-duration-seconds` | `240` |
| `--max-duration-seconds` | `7200` |
| `--channel-snapshot-limit` | `40` |
| `--channel-history-uploads` | `30` |
| `--history-max-age-days` | `730` |

`--self-test` exits without an API call. Query CSV requires `cluster,query`; plain text uses one query per non-comment line. Deduplication is case-insensitive and order-preserving.

## Behavior

Search runs once per query/order/page. Results are deduplicated by video ID, enriched in batches, filtered by duration, grouped by channel, and ranked by the canonical weighted channel score. Recent upload history supplies median view and velocity baselines. Candidate thresholds, rounding, and descending sort order are unchanged.

## Legacy Layout

Each run uses `output/run_YYYYMMDD_HHMMSS/` and contains:

`run_config.json`, `raw_search_hits.csv`, `raw_search_hits.json`, `videos.csv`, `videos.json`, `channel_history.csv`, `channels.csv`, `query_summary.csv`, `cluster_summary.csv`, `top_candidates.csv`, `api_call_counts.json`, and `summary.txt`.

The compatibility wrapper is [yt_market_scan.py](../yt_market_scan.py). It writes its deprecation warning to stderr.

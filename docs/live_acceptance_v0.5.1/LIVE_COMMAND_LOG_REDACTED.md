# Live Command Log (Redacted)

API key source: `YOUTUBE_API_KEYS`. Key count: 2. Values and authenticated URLs were never recorded.

| Command | Limits | Result |
|---|---|---|
| HTTPS diagnostics | one small `videos.list` request per client | urllib 200; Invoke-WebRequest 200; curl 200; Shared Core 200 |
| `discover topic-scan` | one query, 3 results, 5 recent, 300-second minimum | initial schema failure; patch rerun `PARTIAL` |
| `competitor video-probe` | one target, 5 recent | `COMPLETED` |
| `discover market-scan` | one seed, one relevance page, 5 channel snapshots/uploads | initial schema failure; patch rerun `PARTIAL` |
| `competitor dataset-build` | one resolved channel, 5 videos, max 10 uploads, no transcripts | `COMPLETED` |

Patch cycles used: 2 of 2. No additional live reruns were made.

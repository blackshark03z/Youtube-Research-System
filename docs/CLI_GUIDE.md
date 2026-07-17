# CLI Guide

From an editable install, run:

```text
python -m research_system status
python -m research_system discover topic-scan --query "ancient engineering" --query "roman logistics" --output-dir runs/topic
python -m research_system competitor video-probe --video-id dQw4w9WgXcQ --output-dir runs/probe
```

From a source checkout without installation, set `PYTHONPATH=src`. Both commands accept `--anchor-time 2026-07-17T12:00:00Z` for reproducible output, repeated `--api-key`, `--config`, `--output-dir`, and `--legacy-output`. Unified mode defaults to canonical artifacts; `--legacy-output` selects legacy filenames.

Recommended key input is `YOUTUBE_API_KEYS` for a pool or `YOUTUBE_API_KEY` for one key. Keys are never shown. Help is available at each command level.

The root wrappers remain operational:

```text
python youtube_topic_opportunity_scan.py --query "ancient engineering"
python youtube_competitor_probe.py --video-id dQw4w9WgXcQ
```

They default to legacy files and emit a deprecation notice only on stderr. No removal date is scheduled.

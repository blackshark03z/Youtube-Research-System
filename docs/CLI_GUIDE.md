# CLI Guide

## Phase 6 Commands

```text
python -m research_system topic decide --help
python -m research_system content project-create --help
python -m research_system content status --help
python -m research_system content prepare --help
python -m research_system content validate --help
python -m research_system handoff export --help
```

`topic decide` requires an explicit operator verdict. `content project-create` requires approved topic, PRODUCE decision, channel/domain profiles, and competitor metadata. `content prepare` exports a manual-AI bundle and reports `PROMPT_READY`; it does not claim generation.

`handoff export` writes exactly three files and returns exit code 2 for a blocked handoff.

Legacy compatibility:

```text
python scripts/ui_server.py
python yt_input_collector.py
```

Offline acceptance:

```text
powershell -ExecutionPolicy Bypass -File .\scripts\run_phase6_acceptance.ps1
```

## Phase 5 Commands

```text
python -m research_system discover market-scan --query "roman history" --output-dir outputs/market
python -m research_system competitor dataset-build --channel @channel --output-dir outputs/dataset
```

Market Scan also accepts `--queries-file`, deterministic `--anchor-time`, date/language/country filters, and `--legacy-output`.

Dataset Build accepts repeated `--channel`, `--channel-list`, `--topic-scan-csv`, collection limits, transcript/thumbnail toggles, `--operator-channel-id`, `--resume`, deterministic `--anchor-time`, and `--legacy-output`. Both Phase 5 commands accept `--domain-profile` as a frozen JSON reference; they do not implement domain methodology.

Existing Phase 4 commands remain:

```text
python -m research_system discover topic-scan --query "roman history"
python -m research_system competitor video-probe --video-id VIDEO_ID
```

Use `python -m research_system status` for readiness. API keys come from Shared Core explicit/env/config/legacy resolution and are never written to artifacts.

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

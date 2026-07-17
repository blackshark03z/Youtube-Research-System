#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
if [ -z "${YOUTUBE_API_KEYS:-}" ] && [ -z "${YOUTUBE_API_KEY:-}" ]; then
  echo "LIVE ACCEPTANCE: SKIPPED_NO_API_KEY"
  exit 0
fi
export PYTHONPATH="$ROOT/src"
STAMP=$(date -u +%Y%m%d_%H%M%S)
OUTPUT="$ROOT/.live_acceptance/phase7_$STAMP"
TOPIC="$OUTPUT/topic_scan"
PROBE="$OUTPUT/video_probe"
MARKET="$OUTPUT/market_scan"
DATASET="$OUTPUT/competitor_dataset"
python -m research_system discover topic-scan --query "ancient engineering documentary" --results 2 --recent 2 --output-dir "$TOPIC"
python -m research_system competitor video-probe --video-id "dQw4w9WgXcQ" --recent 2 --output-dir "$PROBE"
python -m research_system discover market-scan --query "ancient engineering documentary" --orders relevance --pages-per-order 1 --channel-snapshot-limit 1 --channel-history-uploads 2 --output-dir "$MARKET"
python -m research_system competitor dataset-build --channel "@TED" --videos-per-channel 2 --max-uploads-scanned 10 --no-download-transcripts --output-dir "$DATASET"
python "$ROOT/scripts/validate_phase7_outputs.py" "$TOPIC" "$PROBE" "$MARKET" "$DATASET"
python "$ROOT/scripts/scan_release_secrets.py" "$OUTPUT"
echo "LIVE ACCEPTANCE: PASSED $OUTPUT"

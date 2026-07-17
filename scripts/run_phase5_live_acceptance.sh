#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
if [ -z "${YOUTUBE_API_KEYS:-}" ] && [ -z "${YOUTUBE_API_KEY:-}" ]; then
  echo "CONDITIONAL / SKIPPED_NO_API_KEY"
  exit 0
fi
export PYTHONPATH="$ROOT/src"
STAMP=$(date -u +%Y%m%d_%H%M%S)
OUTPUT="$ROOT/.live_acceptance/phase5_$STAMP"
MARKET="$OUTPUT/market"
DATASET="$OUTPUT/dataset"
python -m research_system discover market-scan --query "ancient engineering documentary" --orders relevance --pages-per-order 1 --channel-snapshot-limit 1 --channel-history-uploads 2 --output-dir "$MARKET"
python -m research_system competitor dataset-build --channel "@TED" --videos-per-channel 2 --max-uploads-scanned 10 --no-download-transcripts --output-dir "$DATASET"
for path in \
  "$MARKET/research_run_manifest.json" "$MARKET/market_candidates.json" "$MARKET/topic_candidates.json" \
  "$DATASET/research_run_manifest.json" "$DATASET/competitor_dataset_manifest.json" \
  "$DATASET/competitor_channels.json" "$DATASET/competitor_videos.json"; do
  test -f "$path"
done
python "$ROOT/scripts/scan_release_secrets.py" "$OUTPUT"
echo "LIVE_ACCEPTANCE_PASSED: $OUTPUT"

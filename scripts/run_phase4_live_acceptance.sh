#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
if [ -z "${YOUTUBE_API_KEYS:-}" ] && [ -z "${YOUTUBE_API_KEY:-}" ]; then
  echo "CONDITIONAL / SKIPPED_NO_API_KEY"
  exit 0
fi
export PYTHONPATH="$ROOT/src"
STAMP=$(date -u +%Y%m%d_%H%M%S)
OUTPUT="$ROOT/.live_acceptance/$STAMP"
TOPIC="$OUTPUT/topic"
PROBE="$OUTPUT/probe"
python -m research_system discover topic-scan --query "ancient engineering documentary" --results 2 --recent 2 --output-dir "$TOPIC"
python -m research_system competitor video-probe --video-id "dQw4w9WgXcQ" --recent 2 --output-dir "$PROBE"
for path in \
  "$TOPIC/research_run_manifest.json" "$TOPIC/video_candidates.json" "$TOPIC/topic_candidates.json" \
  "$PROBE/research_run_manifest.json" "$PROBE/channel_baseline.json" "$PROBE/video_probe.json" "$PROBE/competitor_reference.md"; do
  test -f "$path"
done
python "$ROOT/scripts/scan_release_secrets.py" "$OUTPUT"
echo "LIVE_ACCEPTANCE_PASSED: $OUTPUT"

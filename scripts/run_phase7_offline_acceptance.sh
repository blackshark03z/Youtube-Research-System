#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
OUTPUT="${TMPDIR:-/tmp}/research-system-phase7-offline-$$"
export PYTHONPATH="$ROOT/src"
python "$ROOT/scripts/run_phase7_offline_acceptance.py" --output-root "$OUTPUT"
python "$ROOT/scripts/scan_release_secrets.py" "$OUTPUT"
echo "OFFLINE_PASS: $OUTPUT"

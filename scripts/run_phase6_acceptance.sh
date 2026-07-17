#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
OUTPUT="${TMPDIR:-/tmp}/research-system-phase6-$$"
PYTHONPATH="$ROOT/src" python "$ROOT/scripts/run_phase6_offline_fixture.py" --output-root "$OUTPUT"
python "$ROOT/scripts/scan_release_secrets.py" "$OUTPUT"
printf '%s\n' "OFFLINE_PASS"

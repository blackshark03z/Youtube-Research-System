#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PYTHONPATH="$ROOT/src" python -m unittest discover -s "$ROOT/tests" -p 'test_*.py' -v


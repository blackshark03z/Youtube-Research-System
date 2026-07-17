#!/usr/bin/env sh
set -eu
if [ "$#" -ne 2 ]; then
  echo "usage: $0 SOURCE WORK_ROOT" >&2
  exit 2
fi
SOURCE=$(CDPATH= cd -- "$1" && pwd)
WORK_ROOT=$2
if [ -e "$WORK_ROOT" ]; then
  echo "clean-install work root already exists: $WORK_ROOT" >&2
  exit 1
fi
mkdir -p "$WORK_ROOT"
python -m venv "$WORK_ROOT/venv"
PYTHON="$WORK_ROOT/venv/bin/python"
"$PYTHON" -m pip install --disable-pip-version-check "$SOURCE"
mkdir -p "$WORK_ROOT/neutral"
cd "$WORK_ROOT/neutral"
"$PYTHON" -m research_system --version
"$PYTHON" -m research_system status
"$PYTHON" -m research_system --help >/dev/null
"$PYTHON" "$SOURCE/scripts/run_phase7_offline_acceptance.py" --output-root "$WORK_ROOT/offline_acceptance"
"$PYTHON" "$SOURCE/scripts/run_phase7_cli_acceptance.py" --python "$PYTHON" --fixture-root "$WORK_ROOT/offline_acceptance"
"$PYTHON" "$SOURCE/scripts/scan_release_secrets.py" "$WORK_ROOT/offline_acceptance"
echo "CLEAN_INSTALL_PASS: $WORK_ROOT"

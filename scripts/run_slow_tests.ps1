$ErrorActionPreference = "Stop"
$env:PYTHONPATH = (Join-Path $PSScriptRoot "..\src")
python -m unittest discover -s (Join-Path $PSScriptRoot "..\tests_slow") -p "test_*.py" -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }


$ErrorActionPreference = "Stop"
$env:PYTHONPATH = (Join-Path $PSScriptRoot "..\src")
python -m pytest (Join-Path $PSScriptRoot "..\tests_slow") -q
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

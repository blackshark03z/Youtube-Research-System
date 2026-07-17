$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$output = Join-Path ([System.IO.Path]::GetTempPath()) ("research-system-phase7-offline-" + [guid]::NewGuid().ToString("N"))
$env:PYTHONPATH = Join-Path $root "src"
python (Join-Path $PSScriptRoot "run_phase7_offline_acceptance.py") --output-root $output
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python (Join-Path $PSScriptRoot "scan_release_secrets.py") $output
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output "OFFLINE_PASS: $output"

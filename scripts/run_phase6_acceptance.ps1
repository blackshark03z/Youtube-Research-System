$ErrorActionPreference = "Stop"
$output = Join-Path ([System.IO.Path]::GetTempPath()) ("research-system-phase6-" + [guid]::NewGuid().ToString("N"))
python (Join-Path $PSScriptRoot "run_phase6_offline_fixture.py") --output-root $output
if ($LASTEXITCODE -ne 0) { Write-Output "FAILED"; exit $LASTEXITCODE }
python (Join-Path $PSScriptRoot "scan_release_secrets.py") $output
if ($LASTEXITCODE -ne 0) { Write-Output "FAILED"; exit $LASTEXITCODE }
Write-Output "OFFLINE_PASS"

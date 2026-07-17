$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "run_fast_tests.ps1")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& (Join-Path $PSScriptRoot "run_slow_tests.ps1")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }


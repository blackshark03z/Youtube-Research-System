param(
    [Parameter(Mandatory = $true)][string]$Source,
    [Parameter(Mandatory = $true)][string]$WorkRoot
)
$ErrorActionPreference = "Stop"
$sourcePath = (Resolve-Path $Source).Path
$workPath = [System.IO.Path]::GetFullPath($WorkRoot)
if (Test-Path -LiteralPath $workPath) { throw "Clean-install work root already exists: $workPath" }
New-Item -ItemType Directory -Path $workPath | Out-Null
$venv = Join-Path $workPath "venv"
$neutral = Join-Path $workPath "neutral"
$fixture = Join-Path $workPath "offline_acceptance"
python -m venv $venv
$python = Join-Path $venv "Scripts\python.exe"
& $python -m pip install --disable-pip-version-check $sourcePath
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
New-Item -ItemType Directory -Path $neutral | Out-Null
Push-Location $neutral
try {
    & $python -m research_system --version
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $python -m research_system status
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $python -m research_system --help | Out-Null
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $python (Join-Path $sourcePath "scripts\run_phase7_offline_acceptance.py") --output-root $fixture
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $python (Join-Path $sourcePath "scripts\run_phase7_cli_acceptance.py") --python $python --fixture-root $fixture
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $python (Join-Path $sourcePath "scripts\scan_release_secrets.py") $fixture
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}
Write-Output "CLEAN_INSTALL_PASS: $workPath"

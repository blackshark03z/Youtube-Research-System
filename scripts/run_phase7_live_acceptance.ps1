$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$hasKey = -not [string]::IsNullOrWhiteSpace($env:YOUTUBE_API_KEYS) -or -not [string]::IsNullOrWhiteSpace($env:YOUTUBE_API_KEY)
if (-not $hasKey) {
    Write-Output "LIVE ACCEPTANCE: SKIPPED_NO_API_KEY"
    exit 0
}
$env:PYTHONPATH = Join-Path $root "src"
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$output = Join-Path $root ".live_acceptance\phase7_$stamp"
$topic = Join-Path $output "topic_scan"
$probe = Join-Path $output "video_probe"
$market = Join-Path $output "market_scan"
$dataset = Join-Path $output "competitor_dataset"
python -m research_system discover topic-scan --query "ancient engineering documentary" --results 2 --recent 2 --output-dir $topic
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m research_system competitor video-probe --video-id "dQw4w9WgXcQ" --recent 2 --output-dir $probe
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m research_system discover market-scan --query "ancient engineering documentary" --orders relevance --pages-per-order 1 --channel-snapshot-limit 1 --channel-history-uploads 2 --output-dir $market
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m research_system competitor dataset-build --channel "@TED" --videos-per-channel 2 --max-uploads-scanned 10 --no-download-transcripts --output-dir $dataset
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python (Join-Path $PSScriptRoot "validate_phase7_outputs.py") $topic $probe $market $dataset
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python (Join-Path $PSScriptRoot "scan_release_secrets.py") $output
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output "LIVE ACCEPTANCE: PASSED $output"

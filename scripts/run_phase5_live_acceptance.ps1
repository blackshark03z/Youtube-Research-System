$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$hasKey = -not [string]::IsNullOrWhiteSpace($env:YOUTUBE_API_KEYS) -or -not [string]::IsNullOrWhiteSpace($env:YOUTUBE_API_KEY)
if (-not $hasKey) {
    Write-Output "CONDITIONAL / SKIPPED_NO_API_KEY"
    exit 0
}

$env:PYTHONPATH = Join-Path $root "src"
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$output = Join-Path $root ".live_acceptance\phase5_$stamp"
$market = Join-Path $output "market"
$dataset = Join-Path $output "dataset"

python -m research_system discover market-scan --query "ancient engineering documentary" --orders relevance --pages-per-order 1 --channel-snapshot-limit 1 --channel-history-uploads 2 --output-dir $market
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m research_system competitor dataset-build --channel "@TED" --videos-per-channel 2 --max-uploads-scanned 10 --no-download-transcripts --output-dir $dataset
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$required = @(
    (Join-Path $market "research_run_manifest.json"),
    (Join-Path $market "market_candidates.json"),
    (Join-Path $market "topic_candidates.json"),
    (Join-Path $dataset "research_run_manifest.json"),
    (Join-Path $dataset "competitor_dataset_manifest.json"),
    (Join-Path $dataset "competitor_channels.json"),
    (Join-Path $dataset "competitor_videos.json")
)
foreach ($path in $required) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing live acceptance artifact: $path" }
}
python (Join-Path $root "scripts\scan_release_secrets.py") $output
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output "LIVE_ACCEPTANCE_PASSED: $output"

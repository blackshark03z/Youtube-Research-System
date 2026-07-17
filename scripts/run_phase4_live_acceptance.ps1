$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$hasKey = -not [string]::IsNullOrWhiteSpace($env:YOUTUBE_API_KEYS) -or -not [string]::IsNullOrWhiteSpace($env:YOUTUBE_API_KEY)
if (-not $hasKey) {
    Write-Output "CONDITIONAL / SKIPPED_NO_API_KEY"
    exit 0
}

$env:PYTHONPATH = Join-Path $root "src"
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$output = Join-Path $root ".live_acceptance\$stamp"
$topic = Join-Path $output "topic"
$probe = Join-Path $output "probe"

python -m research_system discover topic-scan --query "ancient engineering documentary" --results 2 --recent 2 --output-dir $topic
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m research_system competitor video-probe --video-id "dQw4w9WgXcQ" --recent 2 --output-dir $probe
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$required = @(
    (Join-Path $topic "research_run_manifest.json"),
    (Join-Path $topic "video_candidates.json"),
    (Join-Path $topic "topic_candidates.json"),
    (Join-Path $probe "research_run_manifest.json"),
    (Join-Path $probe "channel_baseline.json"),
    (Join-Path $probe "video_probe.json"),
    (Join-Path $probe "competitor_reference.md")
)
foreach ($path in $required) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing live acceptance artifact: $path" }
}
python (Join-Path $root "scripts\scan_release_secrets.py") $output
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output "LIVE_ACCEPTANCE_PASSED: $output"

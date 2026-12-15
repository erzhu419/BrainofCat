[CmdletBinding()]
param(
    [switch]$Smoke,
    [switch]$Status,
    [int]$MaxFiles = 0,
    [int]$MaxEncounters = 0,
    [double[]]$ArmorHypothesis = @(1721),
    [int[]]$LevelHypothesis = @(60),
    [string[]]$ForceSource = @(),
    [string]$OutputDir = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$projectRoot = Join-Path $repoRoot "o2o-dps"

if ([string]::IsNullOrWhiteSpace($OutputDir)) {
    $leaf = if ($Smoke) { "v1_smoke" } else { "v1" }
    $OutputDir = Join-Path $projectRoot "offline_data\derived\chronicle_encounter_batch\$leaf"
}
$manifestPath = Join-Path $OutputDir "manifest.json"

if ($Status) {
    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
        throw "Batch manifest does not exist: $manifestPath"
    }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    [pscustomobject]@{
        Completed = $manifest.summary.completed_file_count
        Failed = $manifest.summary.failed_file_count
        Pending = $manifest.summary.pending_file_count
        Encounters = $manifest.summary.reconstruction_totals.encounter_count
        Waves = $manifest.summary.reconstruction_totals.wave_count
        Scenarios = $manifest.summary.catalog_totals.scenario_count
        CompressedOutputBytes = $manifest.storage_projection.completed_compressed_output_bytes
        ProjectedFullOutputBytes = $manifest.storage_projection.projected_full_corpus_output_bytes
        ProjectionStatus = $manifest.storage_projection.status
        ProjectedSerialSeconds = $manifest.runtime_projection.projected_serial_seconds
        RuntimeProjectionStatus = $manifest.runtime_projection.status
        Manifest = $manifestPath
    } | Format-List
    exit 0
}

if ($Smoke) {
    if ($MaxFiles -eq 0) { $MaxFiles = 1 }
    if ($MaxEncounters -eq 0) { $MaxEncounters = 3 }
}

$cliArgs = @(
    "-B", "-m", "o2o_dps.chronicle_encounter_batch_v1",
    "--input-dir", (Join-Path $projectRoot "offline_data\normalized"),
    "--output-dir", $OutputDir,
    "--base-request", (Join-Path $projectRoot "configs\wowsims\fury_warrior_clean_dual.json")
)
foreach ($armor in $ArmorHypothesis) {
    $cliArgs += @("--armor-hypothesis", ([string]$armor))
}
foreach ($level in $LevelHypothesis) {
    $cliArgs += @("--level-hypothesis", ([string]$level))
}
foreach ($source in $ForceSource) {
    $cliArgs += @("--force-source", $source)
}
if ($MaxFiles -gt 0) {
    $cliArgs += @("--max-files", ([string]$MaxFiles))
}
if ($MaxEncounters -gt 0) {
    $cliArgs += @("--max-encounters", ([string]$MaxEncounters))
}

Push-Location $projectRoot
try {
    & py @cliArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Chronicle encounter batch exited with code $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}

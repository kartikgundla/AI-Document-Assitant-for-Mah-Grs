<#
.SYNOPSIS
  Daily GR ingest, made to be run by Windows Task Scheduler.

.DESCRIPTION
  1. git -C data pull        get the PDFs that GitHub's robot pushed
  2. ingestion.pipeline run  Mahi's pipeline: extract, quality gate, build the index
  3. ingestion.fill_metadata fill department / subject / source_url in the register
  4. POST /admin/reload      tell a running API server to load the new data

  Everything is written to logs\daily_ingest.log.
  Exit code 0 = the pipeline ran; 1 = something stopped it.

.EXAMPLE
  Test run, one GR, no git pull, no reload:
  powershell -File scripts\daily_ingest.ps1 -Limit 1 -SkipPull -SkipReload
#>
param(
    [string]$ApiUrl = "http://127.0.0.1:8000",
    [int]$Limit = 0,            # 0 = process everything that is pending
    [switch]$SkipPull,
    [switch]$SkipReload
)

$Root    = Split-Path -Parent $PSScriptRoot        # the project folder (scripts\ is inside it)
$Backend = Join-Path $Root "backend"
$DataDir = Join-Path $Root "data"
$Py      = Join-Path $Backend "venv\Scripts\python.exe"
$LogDir  = Join-Path $Root "logs"
$LogFile = Join-Path $LogDir "daily_ingest.log"

$ErrorActionPreference = "Continue"
$env:PYTHONUTF8 = "1"                # Python writes Marathi text as UTF-8
$env:GIT_TERMINAL_PROMPT = "0"       # if git needs a password, fail instead of waiting forever
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

# ------------------------------------------------------------------ logging
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
if ((Test-Path $LogFile) -and ((Get-Item $LogFile).Length -gt 2MB)) {
    Move-Item -Force $LogFile "$LogFile.old"             # keep one old copy, start a fresh log
}

function Log([string]$Message) {
    $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
    Write-Host $line
}

function Get-AdminKey {
    if ($env:GR_ADMIN_KEY) { return $env:GR_ADMIN_KEY }
    $envFile = Join-Path $Root ".env"
    if (Test-Path $envFile) {
        $line = Get-Content $envFile | Where-Object { $_ -match '^\s*GR_ADMIN_KEY\s*=' } | Select-Object -First 1
        if ($line) { return ($line -split '=', 2)[1].Trim().Trim('"').Trim("'") }
    }
    return $null
}

Log "================ daily ingest started ================"

if (-not (Test-Path $Py)) {
    Log "ERROR: $Py not found. Create the venv in backend\ first."
    exit 1
}

# ------------------------------------------------------------------ step 1: git pull
if ($SkipPull) {
    Log "Step 1: git pull skipped (-SkipPull)"
}
elseif (-not (Test-Path (Join-Path $DataDir ".git"))) {
    Log "Step 1: WARNING data\ is not a git repo, nothing to pull"
}
else {
    Log "Step 1: git -C data pull --ff-only"
    git -C $DataDir pull --ff-only 2>&1 | ForEach-Object { Log "  git: $_" }
    if ($LASTEXITCODE -ne 0) {
        Log "Step 1: WARNING pull failed (offline? local changes in data\?). Going on with the PDFs already on disk."
    }
}

# ------------------------------------------------------------------ step 2: pipeline
Log "Step 2: ingestion pipeline"
$pipeArgs = @("-m", "ingestion.pipeline", "run")
if ($Limit -gt 0) { $pipeArgs += @("--limit", "$Limit") }

Push-Location $Backend
& $Py @pipeArgs 2>&1 | ForEach-Object { Log "  pipeline: $_" }
$pipeCode = $LASTEXITCODE
Pop-Location
if ($null -eq $pipeCode) { $pipeCode = 1 }

$report = Join-Path $DataDir "ingest_report.json"
if (Test-Path $report) {
    try {
        $t = (Get-Content $report -Raw -Encoding UTF8 | ConvertFrom-Json).totals
        Log ("Report: ok={0} review={1} failed={2} quarantined={3} in_index={4}" -f `
             $t.ok, $t.review, $t.failed, $t.quarantined, $t.in_index)
        if ($t.needs_attention -and $t.needs_attention.Count -gt 0) {
            Log ("Needs attention: " + ($t.needs_attention -join ", "))
        }
    }
    catch { Log "Could not read ingest_report.json: $_" }
}

if ($pipeCode -ne 0) {
    Log "ERROR: the pipeline stopped with exit code $pipeCode. See the lines above."
    exit 1
}

# ------------------------------------------------------------------ step 3: metadata
Log "Step 3: fill register metadata"
Push-Location $Backend
& $Py -m ingestion.fill_metadata 2>&1 | ForEach-Object { Log "  metadata: $_" }
Pop-Location

# ------------------------------------------------------------------ step 4: reload the server
if ($SkipReload) {
    Log "Step 4: reload skipped (-SkipReload)"
}
else {
    $key = Get-AdminKey
    if (-not $key) {
        Log "Step 4: no GR_ADMIN_KEY found in the environment or .env, reload skipped"
    }
    else {
        try {
            $r = Invoke-RestMethod -Method Post -Uri "$ApiUrl/admin/reload" `
                 -Headers @{ "X-Admin-Key" = $key } -TimeoutSec 600
            Log "Step 4: reload OK (grs=$($r.grs) pages=$($r.pages))"
        }
        catch {
            Log ("Step 4: reload not done: " + $_.Exception.Message)
            Log "         Is the server running? If not, the new data is loaded the next time it starts."
        }
    }
}

Log "================ daily ingest finished ================"
exit 0
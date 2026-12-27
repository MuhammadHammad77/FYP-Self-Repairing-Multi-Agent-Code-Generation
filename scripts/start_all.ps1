# start_all.ps1 - starts the backend (FastAPI, port 8000) and the frontend (Vite, port 5173).
# Usage (from C:\fyp):   powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1
#   -Fake   use the recorded answers for this run, whatever .env says (demo without internet)
# Each server opens in its own PowerShell window. Close the windows to stop them.

param([switch]$Fake, [int]$BackendPort = 8000, [int]$FrontendPort = 5173)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$health = "http://127.0.0.1:$BackendPort/api/health"
$site = "http://localhost:$FrontendPort"

function Stop-WithMessage([string]$Text) { Write-Host $Text -ForegroundColor Red; exit 1 }

# Runs a program and returns $true when it worked. (Windows PowerShell stops at error output otherwise.)
function Test-Program([scriptblock]$Command) {
    $ErrorActionPreference = 'Continue'
    & $Command *> $null
    return $LASTEXITCODE -eq 0
}

function Wait-Url([string]$Url, [int]$Seconds) {
    $end = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $end) {
        try { return Invoke-WebRequest $Url -UseBasicParsing -TimeoutSec 3 } catch { Start-Sleep -Milliseconds 500 }
    }
    return $null
}

foreach ($port in $BackendPort, $FrontendPort) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        Stop-WithMessage "Port $port is already in use. Close the old server windows, then run this script again."
    }
}

if (-not (Test-Path $python)) {
    Write-Host "Backend venv missing. Creating it and installing packages..." -ForegroundColor Yellow
    & py -3.12 -m venv (Join-Path $backend '.venv')
    & $python -m pip install --disable-pip-version-check -r (Join-Path $backend 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'The backend packages could not be installed (see above).' }
}
if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Write-Host "Frontend packages missing. Running npm install..." -ForegroundColor Yellow
    Push-Location $frontend; & npm.cmd install --no-fund --no-audit; Pop-Location
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'The frontend packages could not be installed (see above).' }
}

# Docker and the sandbox image are needed to test generated code.
if (-not (Test-Program { docker info })) {
    Stop-WithMessage 'Docker is not running. Start Docker Desktop, wait until it is ready, then run this script again.'
}
if (-not (Test-Program { docker image inspect fyp-sandbox:latest })) {
    Write-Host "Building the sandbox image fyp-sandbox:latest..." -ForegroundColor Yellow
    $ErrorActionPreference = 'Continue'  # docker writes its normal progress to the error output
    & docker build -t fyp-sandbox:latest (Join-Path $root 'sandbox')
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'The sandbox image could not be built (see above).' }
    $ErrorActionPreference = 'Stop'
}

$mode = if ($Fake) { "`$env:LLM_MODE = 'fake'; " } else { '' }
Start-Process powershell -WorkingDirectory $backend -ArgumentList @(
    '-NoExit', '-Command', "$mode& '$python' -m uvicorn app.main:app --host 127.0.0.1 --port $BackendPort"
)
Start-Process powershell -WorkingDirectory $frontend -ArgumentList @(
    '-NoExit', '-Command', "`$env:BACKEND_URL = 'http://127.0.0.1:$BackendPort'; npm.cmd run dev -- --port $FrontendPort --strictPort"
)

Write-Host 'Starting the two servers (the first start after a reboot can take 1 to 2 minutes)...'
$answer = Wait-Url $health 180
if (-not $answer) { Stop-WithMessage 'The backend did not start. Read the message in its window.' }
if (-not (Wait-Url $site 60)) { Stop-WithMessage 'The frontend did not start. Read the message in its window.' }
$info = $answer.Content | ConvertFrom-Json

Write-Host ""
Write-Host "Ready (version $($info.version), LLM mode: $($info.llm_mode))." -ForegroundColor Green
Write-Host "Open this address in the browser: $site" -ForegroundColor Green
Write-Host "Close the two server windows to stop them."

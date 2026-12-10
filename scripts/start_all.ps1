# start_all.ps1 - starts the backend (FastAPI, port 8000) and the frontend (Vite, port 5173).
# Usage (from C:\fyp):   powershell -ExecutionPolicy Bypass -File scripts\start_all.ps1
# Each server opens in its own PowerShell window. Close the windows to stop them.

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    Write-Host "Backend venv missing. Creating it and installing packages..." -ForegroundColor Yellow
    & py -3.12 -m venv (Join-Path $backend '.venv')
    & $python -m pip install --disable-pip-version-check -r (Join-Path $backend 'requirements.txt')
}
if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Write-Host "Frontend packages missing. Running npm install..." -ForegroundColor Yellow
    Push-Location $frontend; & npm.cmd install --no-fund --no-audit; Pop-Location
}

# The sandbox image is needed to test generated code.
& docker image inspect fyp-sandbox:latest *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Building the sandbox image fyp-sandbox:latest..." -ForegroundColor Yellow
    & docker build -t fyp-sandbox:latest (Join-Path $root 'sandbox')
}

Start-Process powershell -WorkingDirectory $backend -ArgumentList @(
    '-NoExit', '-Command', "& '$python' -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
)
Start-Process powershell -WorkingDirectory $frontend -ArgumentList @(
    '-NoExit', '-Command', 'npm.cmd run dev'
)

Write-Host ""
Write-Host "Backend:  http://127.0.0.1:8000/api/health" -ForegroundColor Green
Write-Host "Frontend: http://localhost:5173" -ForegroundColor Green
Write-Host "Close the two server windows to stop them."

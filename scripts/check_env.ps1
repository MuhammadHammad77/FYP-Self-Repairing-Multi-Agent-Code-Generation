# check_env.ps1 - checks the development environment and prints PASS / FAIL for each item.
# Usage (from C:\fyp):   powershell -ExecutionPolicy Bypass -File scripts\check_env.ps1
# Exit code 0 = all required checks passed, 1 = at least one required check failed.

$ErrorActionPreference = 'Continue'
$script:failures = 0
$repoRoot = Split-Path -Parent $PSScriptRoot
$expectedRemote = 'https://github.com/MuhammadHammad77/FYP-Self-Repairing-Multi-Agent-Code-Generation.git'

function Write-Result {
    param([string]$Name, [string]$Status, [string]$Detail)
    $color = 'Green'
    if ($Status -eq 'FAIL') { $color = 'Red'; $script:failures++ }
    elseif ($Status -eq 'INFO') { $color = 'Yellow' }
    Write-Host ("[{0}] {1,-28} {2}" -f $Status, $Name, $Detail) -ForegroundColor $color
}

function Test-Check {
    param([string]$Name, [scriptblock]$Block, [switch]$Optional)
    try {
        $detail = & $Block
        Write-Result $Name 'PASS' $detail
    } catch {
        if ($Optional) { Write-Result $Name 'INFO' $_.Exception.Message }
        else { Write-Result $Name 'FAIL' $_.Exception.Message }
    }
}

function Invoke-Native {
    # Runs a native command, returns its stdout as one string, throws if the exit code is not 0.
    param([string]$Exe, [string[]]$Arguments)
    $out = & $Exe @Arguments 2>$null
    if ($LASTEXITCODE -ne 0) { throw "$Exe $($Arguments -join ' ') failed (exit $LASTEXITCODE)" }
    return (($out | Out-String).Trim())
}

Write-Host "Environment check - $(Get-Date -Format 'yyyy-MM-dd HH:mm')" -ForegroundColor Cyan
Write-Host ""

# ---------- Git ----------
Test-Check 'Git installed' { Invoke-Native 'git' @('--version') }
Test-Check 'Git user.name / email' {
    $n = Invoke-Native 'git' @('config', '--global', 'user.name')
    $e = Invoke-Native 'git' @('config', '--global', 'user.email')
    if (-not $n -or -not $e) { throw 'user.name or user.email is not set' }
    "name and email are set"
}

# ---------- Python ----------
Test-Check 'Python 3.11 or 3.12' {
    $v = Invoke-Native 'python' @('--version')
    if ($v -notmatch 'Python 3\.(11|12)\.') { throw "found '$v', need 3.11 or 3.12" }
    $v
}
Test-Check 'py launcher has 3.12/3.11' {
    $list = Invoke-Native 'py' @('-0p')
    if ($list -notmatch '3\.1[12]') { throw 'py -0p does not list 3.11 or 3.12' }
    (([regex]::Matches($list, '-V:(3\.\d+)') | ForEach-Object { $_.Groups[1].Value }) -join ', ')
}
Test-Check 'pip' { (Invoke-Native 'python' @('-m', 'pip', '--version')) -replace ' from .*', '' }
$tempVenv = Join-Path $env:TEMP ("fyp_check_venv_" + [guid]::NewGuid().ToString('N').Substring(0, 8))
Test-Check 'venv works' {
    Invoke-Native 'python' @('-m', 'venv', $tempVenv) | Out-Null
    $py = Join-Path $tempVenv 'Scripts\python.exe'
    if (-not (Test-Path $py)) { throw 'venv python.exe not created' }
    "temporary venv created"
}

# ---------- Node / npm ----------
Test-Check 'Node.js 20 or newer' {
    $v = Invoke-Native 'node' @('--version')
    $major = [int](($v -replace '^v', '') -split '\.')[0]
    if ($major -lt 20) { throw "found $v, need 20 or newer" }
    $v
}
Test-Check 'npm' { 'npm ' + (Invoke-Native 'npm.cmd' @('--version')) }

# ---------- Docker ----------
Test-Check 'docker version (client)' { 'client ' + (Invoke-Native 'docker' @('version', '--format', '{{.Client.Version}}')) }
Test-Check 'docker version (server)' { 'server ' + (Invoke-Native 'docker' @('version', '--format', '{{.Server.Version}}')) }
Test-Check 'docker info' {
    $i = Invoke-Native 'docker' @('info', '--format', '{{.OperatingSystem}}|{{.NCPU}}|{{.MemTotal}}')
    $p = $i -split '\|'
    "{0}, {1} CPUs, {2:N1} GB memory" -f $p[0], $p[1], ([double]$p[2] / 1GB)
}
Test-Check 'docker run hello-world' {
    $o = Invoke-Native 'docker' @('run', '--rm', 'hello-world')
    if ($o -notmatch 'Hello from Docker') { throw 'unexpected output' }
    'Hello from Docker!'
}
Test-Check 'sandbox: no network' {
    $o = Invoke-Native 'docker' @('run', '--rm', '--network', 'none', 'python:3.12-slim', 'python', '-c', "print('sandbox ok')")
    if ($o -notmatch 'sandbox ok') { throw "unexpected output: $o" }
    $o
}
Test-Check 'Docker SDK from Python' {
    $py = Join-Path $tempVenv 'Scripts\python.exe'
    if (-not (Test-Path $py)) { throw 'temporary venv missing' }
    Invoke-Native $py @('-m', 'pip', 'install', '-q', '--disable-pip-version-check', 'docker') | Out-Null
    $r = Invoke-Native $py @('-I', '-c', 'import docker; print(docker.from_env().ping())')
    if ($r -ne 'True') { throw "ping returned '$r'" }
    'docker.from_env().ping() = True'
}
Test-Check 'WSL 2 (Docker engine)' {
    $raw = (& wsl.exe -l -v 2>$null | Out-String) -replace "`0", ''
    if ($raw -notmatch 'docker-desktop\s+Running\s+2') { throw 'docker-desktop WSL 2 distro is not running' }
    'docker-desktop running on WSL 2'
}

# ---------- Other ----------
Test-Check 'VS Code (optional)' -Optional {
    $v = (& code --version 2>$null | Select-Object -First 1)
    if (-not $v) { throw 'not found (optional)' }
    "VS Code $v"
}
Test-Check 'Free disk on C: (15 GB)' {
    $free = [math]::Round((Get-PSDrive C).Free / 1GB, 1)
    if ($free -lt 15) { throw "only $free GB free" }
    "$free GB free"
}
Test-Check 'Project git remote' {
    $r = Invoke-Native 'git' @('-C', $repoRoot, 'remote', 'get-url', 'origin')
    if ($r -ne $expectedRemote) { throw "origin is '$r'" }
    $b = Invoke-Native 'git' @('-C', $repoRoot, 'branch', '--show-current')
    "origin OK, branch $b"
}

# ---------- Clean up ----------
if (Test-Path $tempVenv) { Remove-Item -Recurse -Force $tempVenv -ErrorAction SilentlyContinue }

Write-Host ""
if ($script:failures -eq 0) {
    Write-Host "RESULT: ALL REQUIRED CHECKS PASSED" -ForegroundColor Green
    exit 0
} else {
    Write-Host "RESULT: $($script:failures) CHECK(S) FAILED" -ForegroundColor Red
    exit 1
}

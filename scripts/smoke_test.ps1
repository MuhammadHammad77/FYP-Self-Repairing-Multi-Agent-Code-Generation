# smoke_test.ps1 - end-to-end test through the real API, in fake LLM mode (no internet, no key).
# Usage (from C:\fyp):   powershell -ExecutionPolicy Bypass -File scripts\smoke_test.ps1
# It starts its own backend on port 8010 with a temporary database, so your data is not touched,
# and stops it at the end. Exit code 0 = PASS, 1 = FAIL.
# Flow until Phase 6: register, login, create project, answer questions, confirm, design, code, tests,
# security scan, test run in the Docker sandbox, one repair, second test run, stage BundleReady.
# Docker Desktop must be running.

param([int]$Port = 8010)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$base = "http://127.0.0.1:$Port/api"
$tmp = Join-Path $env:TEMP ('fyp_smoke_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Path $tmp | Out-Null
$server = $null
$exitCode = 1

function Assert-That([bool]$Condition, [string]$Name) {
    if (-not $Condition) { throw "check failed: $Name" }
    Write-Host "[PASS] $Name" -ForegroundColor Green
}

function Invoke-Api([string]$Method, [string]$Path, $Body = $null) {
    $p = @{ Method = $Method; Uri = "$base$Path"; TimeoutSec = 10; Headers = $script:headers }
    if ($null -ne $Body) {
        $p.Body = [Text.Encoding]::UTF8.GetBytes(($Body | ConvertTo-Json))
        $p.ContentType = 'application/json; charset=utf-8'
    }
    Invoke-RestMethod @p
}

function Wait-Status([string]$ProjectId, [string]$Wanted, [int]$Seconds = 30) {
    $end = (Get-Date).AddSeconds($Seconds)
    do {
        $progress = Invoke-Api GET "/projects/$ProjectId/progress"
        if ($progress.status -eq $Wanted) { return $progress }
        if ($progress.status -eq 'Halted') { throw "pipeline halted: $($progress.error)" }
        Start-Sleep -Milliseconds 200
    } while ((Get-Date) -lt $end)
    throw "status is '$($progress.status)' after $Seconds s, expected '$Wanted'"
}

$settings = @{
    LLM_MODE        = 'fake'
    GOOGLE_API_KEY  = ''
    DATABASE_URL    = 'sqlite:///' + ("$tmp\smoke.db" -replace '\\', '/')
    CHECKPOINT_PATH = "$tmp\checkpoints.db"
    WORKSPACES_DIR  = "$tmp\workspaces"
    JWT_SECRET      = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
    PIPELINE_INLINE = 'false'
}
$old = @{}
foreach ($k in $settings.Keys) { $old[$k] = [Environment]::GetEnvironmentVariable($k); Set-Item "env:$k" $settings[$k] }

try {
    Write-Host "Smoke test - $(Get-Date -Format 'yyyy-MM-dd HH:mm') - fake LLM mode" -ForegroundColor Cyan
    if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
        throw "port $Port is already in use (try: smoke_test.ps1 -Port 8020)"
    }
    $server = Start-Process $python -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port $Port" `
        -WorkingDirectory $backend -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput "$tmp\out.log" -RedirectStandardError "$tmp\err.log"
    $null = $server.Handle  # keeps ExitCode readable
    $script:headers = @{}
    $health = $null
    for ($i = 0; $i -lt 60 -and -not $health; $i++) {
        if ($server.HasExited) { throw 'the backend stopped during start-up' }
        try { $health = Invoke-RestMethod "$base/health" -TimeoutSec 2 } catch { Start-Sleep -Milliseconds 500 }
    }
    Assert-That ($health.status -eq 'ok' -and $health.llm_mode -eq 'fake') "backend started (version $($health.version))"

    $user = @{ name = 'Smoke Test'; email = 'smoke@example.com'; password = [guid]::NewGuid().ToString('N') }
    $null = Invoke-Api POST '/auth/register' $user
    $login = Invoke-Api POST '/auth/login' @{ email = $user.email; password = $user.password }
    $script:headers = @{ Authorization = "Bearer $($login.access_token)" }
    Assert-That ((Invoke-Api GET '/auth/me').role -eq 'CLIENT') 'register and login'

    $project = Invoke-Api POST '/projects' @{
        app_type = 'BOOKING'
        client_request = 'A small clinic wants patients to book appointments with a doctor; the receptionist can cancel or reschedule.'
    }
    $id = $project.project_id
    Assert-That ($project.status -eq 'Submitted') 'project created'

    $null = Wait-Status $id 'AwaitingEscalationAnswer'
    $interps = (Invoke-Api GET "/projects/$id/interpretations").interpretations
    Assert-That (@($interps).Count -eq 5) '5 interpretations stored'
    $reqs = Invoke-Api GET "/projects/$id/requirements"
    $low = @($reqs | Where-Object { $_.confidence -lt 0.6 })
    $questions = Invoke-Api GET "/projects/$id/escalations"
    Assert-That ($low.Count -gt 0 -and $low.Count -eq @($questions).Count) "$($low.Count) low-confidence requirements, one question each"

    foreach ($q in $questions) {
        $null = Invoke-Api POST "/projects/$id/escalations/$($q.escalation_id)/answer" @{ answer = $q.options[0] }
    }
    $null = Wait-Status $id 'AwaitingConfirmation'
    $reqs = Invoke-Api GET "/projects/$id/requirements"
    Assert-That (@($reqs | Where-Object { $_.confidence -lt 0.6 }).Count -eq 0) 'answers used, every confidence is now 0.6 or more'

    $null = Invoke-Api PUT "/projects/$id/requirements/$($reqs[0].req_id)" @{ text = 'An appointment has a patient, a doctor, a date and a time.' }
    $done = Invoke-Api POST "/projects/$id/requirements/confirm"
    Assert-That (@($done | Where-Object { $_.status -ne 'CONFIRMED' }).Count -eq 0) "$(@($done).Count) requirements edited and confirmed"

    $progress = Wait-Status $id 'BundleReady' 120
    $types = @($progress.log | ForEach-Object { $_.type })
    Assert-That ($types -contains 'SpecContent' -and $types -contains 'ValidationReport') 'Architect Agent made a design, the template engine checked it'

    $result = Invoke-Api GET "/projects/$id/results"
    $runs = @($result.runs)
    $repairs = @($result.repairs)
    Assert-That ($runs.Count -eq 2 -and $runs[0].failed -eq 1 -and $runs[0].failure_class -eq 'ASSERTION') "test run 1 in the sandbox: $($runs[0].passed) passed, 1 failed (ASSERTION)"
    Assert-That ($repairs.Count -eq 1 -and $repairs[0].resolved -and $progress.repair_cycle -eq 1) "one repair, changed: $($repairs[0].changed_files -join ', ')"
    Assert-That ($runs[1].failed -eq 0 -and $runs[1].exit_code -eq 0) "test run 2 in the sandbox: $($runs[1].passed) passed, 0 failed"
    Assert-That (@($result.scans).Count -eq 2 -and @($result.scans | Where-Object { $_.blocked }).Count -eq 0) 'Bandit scan before every test run, nothing blocked'
    Assert-That (@($result.requirements | Where-Object { $_.coverage -ne 'covered' }).Count -eq 0) "all $(@($result.requirements).Count) requirements are covered by passing tests"
    $router = @($result.files | Where-Object { $_.path -eq 'app/routers/appointments.py' })[0]
    Assert-That ((@($router.versions | ForEach-Object { $_.version }) -join ',') -eq '0,1,2') 'router stored in 3 versions: skeleton, first code, repair'
    $workspace = Join-Path "$tmp\workspaces" $id
    Assert-That (Test-Path (Join-Path $workspace 'tests\test_requirements.py')) "application written ($(@(Get-ChildItem $workspace -Recurse -File -Include *.py, *.ini).Count) files)"
    Assert-That ($progress.tokens_used -gt 0) "stage BundleReady, $($progress.tokens_used) tokens, $(@($progress.log).Count) log lines"
    $exitCode = 0
    Write-Host 'SMOKE TEST: PASS' -ForegroundColor Green
} catch {
    Write-Host "SMOKE TEST: FAIL - $($_.Exception.Message)" -ForegroundColor Red
    if (Test-Path "$tmp\err.log") { Write-Host 'Last backend log lines:'; Get-Content "$tmp\err.log" -Tail 15 }
} finally {
    if ($server -and -not $server.HasExited) { & taskkill.exe /PID $server.Id /T /F | Out-Null; $server.WaitForExit(5000) | Out-Null }
    foreach ($k in $old.Keys) { [Environment]::SetEnvironmentVariable($k, $old[$k]) }
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue  # only the temporary folder of this run
}
exit $exitCode

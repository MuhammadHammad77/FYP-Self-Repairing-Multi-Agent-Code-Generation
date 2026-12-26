# create_admin.ps1 - creates one Administrator account in the platform database.
# Registration on the website creates only Clients (SRDS UC-01); use this script for the admin.
#
# Usage (from C:\fyp):
#   powershell -ExecutionPolicy Bypass -File scripts\create_admin.ps1 -Name "Admin" -Email admin@example.com
# The script asks for the password (hidden). The password is never stored in a file.

param(
    [Parameter(Mandatory = $true)][string]$Name,
    [Parameter(Mandatory = $true)][string]$Email
)

$ErrorActionPreference = 'Stop'
$backend = Join-Path (Split-Path -Parent $PSScriptRoot) 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { Write-Host "Backend venv not found. Run the setup in README.md first." -ForegroundColor Red; exit 1 }

if (-not $env:FYP_ADMIN_PASSWORD) {
    $secure1 = Read-Host -AsSecureString "Password for $Email (8+ characters)"
    $secure2 = Read-Host -AsSecureString "Type the password again"
    $p1 = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure1))
    $p2 = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure2))
    if ($p1 -ne $p2) { Write-Host "The passwords are not the same." -ForegroundColor Red; exit 1 }
    $env:FYP_ADMIN_PASSWORD = $p1
    $clearAfter = $true
}

Push-Location $backend
try {
    & $python -m app.create_admin --name $Name --email $Email
    $code = $LASTEXITCODE
} finally {
    Pop-Location
    if ($clearAfter) { Remove-Item Env:FYP_ADMIN_PASSWORD -ErrorAction SilentlyContinue }
}
exit $code

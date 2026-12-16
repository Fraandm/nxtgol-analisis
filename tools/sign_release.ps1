param([switch]$Init,[string]$Version)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Security
$keyPath = Join-Path $env:LOCALAPPDATA 'SofaScoreBuild\signing.dpapi'
$script = Join-Path $PSScriptRoot 'sign_release.py'
if ($Init) {
    if ((Test-Path $keyPath) -or (Test-Path "$PSScriptRoot\..\sofascore\update_key.py")) { throw "Ya existe una clave." }
    New-Item -ItemType Directory -Force (Split-Path $keyPath) | Out-Null
    $bytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    [IO.File]::WriteAllBytes($keyPath,[Security.Cryptography.ProtectedData]::Protect($bytes,$null,'CurrentUser'))
    [Convert]::ToBase64String($bytes) | python $script --init-public
} elseif ($env:SOFASCORE_SIGNING_KEY) {
    python $script --version $Version
} else {
    $bytes = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($keyPath),$null,'CurrentUser')
    [Convert]::ToBase64String($bytes) | python $script --version $Version
}
if ($LASTEXITCODE) { throw "Error de firma." }

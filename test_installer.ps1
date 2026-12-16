$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$uninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{AAD5B64A-F955-4C41-B9E2-C7C6121B090D}_is1'
foreach ($hive in "HKCU:", "HKLM:") {
    if (Test-Path -LiteralPath (Join-Path $hive $uninstallKey)) {
        throw "Ya existe una instalacion registrada. Ejecuta la prueba en un entorno limpio."
    }
}
$versionText = Get-Content -LiteralPath "sofascore\__init__.py" -Raw
if ($versionText -notmatch '__version__\s*=\s*"([^"]+)"') { throw "Version no disponible" }
$installer = Join-Path $PSScriptRoot "dist-installer\SofaScore-Setup-$($Matches[1]).exe"
$testDir = Join-Path $env:TEMP ("SofaScore-installer-test-" + [guid]::NewGuid().ToString("N"))
$appExe = Join-Path $testDir "SofaScore.exe"
$uninstaller = Join-Path $testDir "unins000.exe"
$flags = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/NOCLOSEAPPLICATIONS")
try {
    & $installer @flags /NOICONS "/DIR=$testDir" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Instalacion fallida ($LASTEXITCODE)" }
    if ((Get-FileHash -LiteralPath $appExe).Hash -ne (Get-FileHash .\SofaScore.exe).Hash) {
        throw "El instalador contiene otro ejecutable"
    }
    & $appExe --smoke-test | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Fallo la prueba de WebView2 y del motor ($LASTEXITCODE)" }
    Write-Host "SHA256, cliente Tauri, interfaz y motor verificados."
} finally {
    if (Test-Path -LiteralPath $uninstaller) {
        & $uninstaller @flags | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Fallo la desinstalacion ($LASTEXITCODE)" }
    }
}
if (Test-Path -LiteralPath $appExe) { throw "No se retiro la copia temporal" }
Write-Host "Desinstalacion de prueba correcta."

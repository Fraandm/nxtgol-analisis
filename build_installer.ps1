param(
    [switch]$SkipExe
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$versionFile = Join-Path $PSScriptRoot "sofascore\__init__.py"
$versionText = Get-Content -LiteralPath $versionFile -Raw
if ($versionText -notmatch '__version__\s*=\s*"([^"]+)"') {
    throw "No se pudo leer la version desde sofascore\__init__.py"
}
$version = $Matches[1]

if (-not $SkipExe) {
    Write-Host "Compilando NxtGol.exe..."
    & (Join-Path $PSScriptRoot "build_exe.ps1")
    if ($LASTEXITCODE -ne 0) {
        throw "Fallo al compilar NxtGol.exe."
    }
} else {
    & "$PSScriptRoot\tools\sync_portable.ps1" -AllowExisting
}

$appExe = Join-Path $PSScriptRoot "NxtGol.exe"
if (-not (Test-Path -LiteralPath $appExe)) {
    throw "No existe NxtGol.exe. Ejecuta build_exe.ps1 primero."
}

$isccCandidates = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 7\ISCC.exe"),
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 7\ISCC.exe",
    "C:\Program Files\Inno Setup 7\ISCC.exe"
)
$iscc = $null
foreach ($candidate in $isccCandidates) {
    if (Test-Path -LiteralPath $candidate) {
        $iscc = $candidate
        break
    }
}
if (-not $iscc) {
    throw "No se encontro Inno Setup. Instala Inno Setup 6 con: winget install JRSoftware.InnoSetup"
}

$outputDir = Join-Path $PSScriptRoot "dist-installer"
New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
$bootstrap = Join-Path $PSScriptRoot "dist/MicrosoftEdgeWebview2Setup.exe"
if (-not (Test-Path $bootstrap)) {
    New-Item -ItemType Directory -Force -Path (Split-Path $bootstrap) | Out-Null
    Invoke-WebRequest -UseBasicParsing -Uri "https://go.microsoft.com/fwlink/p/?LinkId=2124703" -OutFile $bootstrap
}
$signature = Get-AuthenticodeSignature $bootstrap
if ($signature.Status -ne "Valid" -or $signature.SignerCertificate.Subject -notmatch "O=Microsoft Corporation,") {
    throw "Firma de WebView2 no valida."
}

$scriptPath = Join-Path $PSScriptRoot "installer\SofaScore.iss"
Write-Host "Generando instalador para NxtGol $version..."
& $iscc "/DMyAppVersion=$version" $scriptPath
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup devolvio el codigo $LASTEXITCODE."
}

$installer = Join-Path $outputDir "NxtGol-Setup-$version.exe"
if (-not (Test-Path -LiteralPath $installer)) {
    throw "No se genero el instalador esperado: $installer"
}

$hash = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash.ToLowerInvariant()
$appHash = (Get-FileHash -LiteralPath $appExe -Algorithm SHA256).Hash.ToLowerInvariant()
# Los clientes 2.1.x exigen estos nombres exactos en GitHub.
Copy-Item -LiteralPath $appExe -Destination (Join-Path $outputDir "SofaScore.exe") -Force
Copy-Item -LiteralPath $installer -Destination (Join-Path $outputDir "SofaScore-Setup-$version.exe") -Force
$checksumPath = Join-Path $outputDir "SHA256SUMS.txt"
@(
    "$appHash  NxtGol.exe",
    "$appHash  SofaScore.exe",
    "$hash  SofaScore-Setup-$version.exe",
    "$hash  $(Split-Path -Leaf $installer)"
) | Set-Content -LiteralPath $checksumPath -Encoding ascii

Write-Host ""
Write-Host "Instalador listo: $installer"
Write-Host "SHA-256 instalador: $hash"
Write-Host "SHA-256 portable:   $appHash"
Write-Host "Sumas: $checksumPath"

$legacy = Join-Path $outputDir 'update.json'
if (Test-Path -LiteralPath $legacy) { Remove-Item -LiteralPath $legacy }
$manifest = Join-Path $outputDir 'nxtgol-update.json'
if (Test-Path -LiteralPath $manifest) { Remove-Item -LiteralPath $manifest }
if ($env:SOFASCORE_SIGNING_KEY -or (Test-Path "$env:LOCALAPPDATA\SofaScoreBuild\signing.dpapi")) {
    & "$PSScriptRoot\tools\sign_release.ps1" -Version $version
    Write-Host "Manifiesto firmado: $manifest"
}

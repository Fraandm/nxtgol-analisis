param([switch]$AllowExisting)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$client = Join-Path $root 'src-tauri\target\release\sofascore-desktop.exe'
$portable = Join-Path $root 'SofaScore.exe'
$metadata = Get-Content -LiteralPath "$root\sofascore\__init__.py" -Raw
if ($metadata -notmatch '__version__\s*=\s*"([^"]+)"') {
    throw 'No se pudo leer la version del motor.'
}
$version = $Matches[1]

function Test-SofaScoreVersion([string]$Path) {
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { return $false }
    $info = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($Path)
    return ($info.ProductName -eq 'SofaScore' -and $info.ProductVersion -eq $version)
}

# -SkipExe tambien admite empaquetar una copia ya verificada sin el arbol de Cargo.
if (!(Test-SofaScoreVersion $client)) {
    if ($AllowExisting -and (Test-SofaScoreVersion $portable)) { return }
    throw "Falta el cliente de SofaScore $version. Ejecuta build_exe.ps1."
}
$hash = (Get-FileHash -LiteralPath $client -Algorithm SHA256).Hash
if ((Test-Path -LiteralPath $portable) -and
    (Get-FileHash -LiteralPath $portable -Algorithm SHA256).Hash -eq $hash) {
    Write-Host "Portable de la raiz al dia: SofaScore $version"
    return
}

# Preparar en el mismo volumen evita dejar un ejecutable parcial si falla la copia.
$stage = Join-Path $root ("SofaScore-" + [guid]::NewGuid().ToString('N') + '.exe')
try {
    [IO.File]::Copy($client, $stage)
    if ((Get-FileHash -LiteralPath $stage -Algorithm SHA256).Hash -ne $hash) {
        throw 'El SHA-256 del portable no coincide con el cliente compilado.'
    }
    if (Test-Path -LiteralPath $portable) {
        # La instalacion de Windows usa el mismo nombre en otra carpeta.
        $running = Get-Process -Name SofaScore -ErrorAction SilentlyContinue |
            Where-Object { $_.Path -eq $portable }
        if ($running) {
            Write-Host "Esperando a que cierres $portable para actualizarlo..."
            $running | Wait-Process
        }
        $backup = Join-Path $root 'backups\portable'
        [IO.Directory]::CreateDirectory($backup) | Out-Null
        try {
            [IO.File]::Replace($stage, $portable, (Join-Path $backup 'SofaScore.exe'))
        } catch {
            throw "No se pudo sustituir $portable. Si esta abierto, cierralo y ejecuta tools\sync_portable.ps1. $_"
        }
    } else {
        [IO.File]::Move($stage, $portable)
    }
    Write-Host "Portable actualizado a $version en $portable"
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage }
}

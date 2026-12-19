# Genera NxtGol.exe (un solo archivo, sin consola).
# Uso: clic derecho > "Ejecutar con PowerShell" o:
#   powershell -ExecutionPolicy Bypass -File .\build_exe.ps1

param([switch]$Preview)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$pythonArgs = @()
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    $python = Get-Command python -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1 -ExpandProperty Source
}
if (-not $python) {
    $command = Get-Command py -ErrorAction SilentlyContinue
    if ($command) {
        $python = $command.Source
        $pythonArgs = @("-3")
    }
}
if (-not $python) {
    throw "No se encontro Python. Instala Python 3.10 o superior."
}

& $python @pythonArgs -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Instalando PyInstaller..."
    & $python @pythonArgs -m pip install --disable-pip-version-check pyinstaller
}

& $python @pythonArgs -c "from curl_cffi import requests; import numpy, tzdata, reportlab, xlsxwriter, cryptography.hazmat.primitives.asymmetric.ed25519"
if ($LASTEXITCODE -ne 0) {
    throw "Comprueba las dependencias de requirements.txt antes de compilar."
}

Write-Host "Compilando NxtGol.exe..."
& $python @pythonArgs -m PyInstaller --noconfirm --clean SofaScore.spec
if ($LASTEXITCODE -ne 0) { throw "Fallo PyInstaller. Se conserva el ejecutable previo." }

Write-Host "Compilando cliente Rust / Tauri..."
if ($Preview) {
    # Otro directorio de destino impide confundir la compilación con el portable estable.
    & cargo build --release --locked --features preview --manifest-path src-tauri/Cargo.toml --target-dir build/preview-target
    if ($LASTEXITCODE) { throw 'Fallo al compilar la vista previa.' }
    $exe = Join-Path $PSScriptRoot 'build/preview-target/release/sofascore-desktop.exe'
    & $exe --smoke-test | Out-Null
    if ($LASTEXITCODE) { throw 'Fallo al verificar el arranque de la vista previa.' }
    New-Item -ItemType Directory -Force dist/preview | Out-Null
    Copy-Item -LiteralPath $exe -Destination 'dist/preview/NxtGol-Preview.exe' -Force
    return
}
& cargo build --release --locked --manifest-path src-tauri/Cargo.toml --target-dir src-tauri/target
if ($LASTEXITCODE -ne 0) { throw "Fallo Cargo. Se conserva el ejecutable previo." }
& "$PSScriptRoot\tools\sync_portable.ps1"

# Construye la aplicacion (dist\DJ voz) y el instalador (dist\instalador\DJ-voz-Setup.exe).
# -SinGpu deja fuera las librerias de NVIDIA (unos 600 MB menos).
param([switch]$SinGpu)

$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $PSScriptRoot
Push-Location $raiz
try {
    if ($SinGpu) { uv sync --quiet } else { uv sync --quiet --extra gpu }
    if ($LASTEXITCODE -ne 0) { throw 'uv sync fallo' }
    uv run --no-sync python packaging\icono.py
    if ($LASTEXITCODE -ne 0) { throw 'No pude crear el icono' }
    uv run --no-sync pyinstaller packaging\dj-voz.spec --noconfirm --log-level WARN
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller fallo' }

    $iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" |
        Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $iscc) {
        Write-Host 'Aplicacion lista en dist\DJ voz. Sin Inno Setup no hay instalador: winget install JRSoftware.InnoSetup'
        exit 0
    }
    & $iscc /Q packaging\instalador.iss
    if ($LASTEXITCODE -ne 0) { throw 'Inno Setup fallo' }
    Write-Host 'Instalador: dist\instalador\DJ-voz-Setup.exe'
} finally {
    Pop-Location
}

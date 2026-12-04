# Arranca el bot en segundo plano y espera a que conecte.

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'comun.ps1')

if (Get-BotProceso) {
    Write-Host 'El bot ya esta encendido. Para apagarlo: .\scripts\detener.ps1'
    exit 0
}
if (-not (Select-String -Path (Join-Path $Raiz '.env') -Pattern '^DISCORD_TOKEN=\S' -Quiet -ErrorAction SilentlyContinue)) {
    Write-Host 'Falta DISCORD_TOKEN en el archivo .env'
    exit 1
}
foreach ($programa in 'uv', 'ffmpeg') {
    if (-not (Get-Command $programa -ErrorAction SilentlyContinue)) {
        Write-Host "No encuentro $programa. Instalalo y abre una terminal nueva."
        exit 1
    }
}

Push-Location $Raiz
try {
    uv sync --quiet --inexact  # no quita el extra gpu si está instalado
    if ($LASTEXITCODE -ne 0) { throw 'uv sync fallo' }
} finally {
    Pop-Location
}

New-Item -ItemType Directory -Force (Split-Path $Registro) | Out-Null
$env:PYTHONUTF8 = '1'
$python = Join-Path $Raiz '.venv\Scripts\python.exe'
$proceso = Start-Process $python -ArgumentList "-m dj_voz.bot" -WorkingDirectory $Raiz -WindowStyle Hidden `
    -RedirectStandardError $Registro -RedirectStandardOutput "$Registro.out" -PassThru

Write-Host 'Encendiendo (la primera vez descarga el modelo de voz)...'
$limite = (Get-Date).AddMinutes(5)
while ((Get-Date) -lt $limite) {
    Start-Sleep -Seconds 1
    if (Select-String -Path $Registro -Pattern 'Conectado como' -Quiet) {
        Write-Host 'Bot encendido. En Discord escribe: @DJ entra'
        Write-Host "Registro: $Registro"
        Write-Host 'Para apagarlo: .\scripts\detener.ps1'
        exit 0
    }
    if ($proceso.HasExited) {
        Write-Host 'El bot se cerro al arrancar:'
        Get-Content $Registro -Tail 20 -Encoding utf8
        exit 1
    }
}
Write-Host "Todavia no conecta. Revisa $Registro"
exit 1

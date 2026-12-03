# Apaga el bot y los procesos que haya abierto (por ejemplo FFmpeg).

. (Join-Path $PSScriptRoot 'comun.ps1')

$procesos = @(Get-BotProceso)
if (-not $procesos) {
    Write-Host 'El bot ya estaba apagado.'
    exit 0
}
foreach ($proceso in $procesos) {
    taskkill /PID $proceso.ProcessId /T /F *> $null
}
Start-Sleep -Seconds 1
if (Get-BotProceso) {
    Write-Host 'No pude apagar el bot.'
    exit 1
}
Write-Host 'Bot apagado. En Discord puede tardar un momento en salir del canal.'
exit 0

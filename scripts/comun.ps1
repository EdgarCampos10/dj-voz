# Funciones compartidas por iniciar.ps1 y detener.ps1.

$Raiz = Split-Path -Parent $PSScriptRoot
$Registro = Join-Path $Raiz 'logs\dj.log'

function Get-BotProceso {
    # Reconoce el bot lanzado con iniciar.ps1 o a mano con "uv run dj-voz".
    $venv = [regex]::Escape((Join-Path $Raiz '.venv'))
    Get-CimInstance Win32_Process | Where-Object {
        $_.CommandLine -match $venv -and $_.CommandLine -match 'dj_voz\.bot|dj-voz\.exe'
    }
}

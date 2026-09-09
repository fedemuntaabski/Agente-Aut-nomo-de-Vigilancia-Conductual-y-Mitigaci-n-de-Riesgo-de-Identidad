<#
Registra el agente PEP como Tarea Programada de Windows (arranque al inicio
de sesion del usuario actual, sin ventana de consola). NO es un servicio de
Windows: corre en la sesion interactiva del usuario logueado, sin privilegios
separados ni supervision de caidas — ver README.md para limitaciones.
#>
param(
    [string]$Uid = "demo-pfi",
    [string]$Country = "AR",
    # 127.0.0.1, no "localhost": en Windows resolver "localhost" contra un
    # proceso local cuesta ~1-2s (IPv6 antes de IPv4) -- ver CLAUDE.md.
    [string]$ApiUrl = "http://127.0.0.1:8001"
)
$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$pythonw = Join-Path $repoRoot ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $pythonw)) {
    throw "pythonw.exe no encontrado en $pythonw. Crear/reparar el venv del proyecto primero."
}

# Un wrapper .cmd evita el infierno de quoting anidado de `schtasks /tr` con
# argumentos que a su vez contienen espacios/comillas (cd + pythonw + flags).
$wrapperPath = Join-Path $PSScriptRoot "run_agent_task.cmd"
$wrapperContent = @"
@echo off
cd /d "$repoRoot"
"$pythonw" -m agent.main --uid $Uid --country $Country --api-url $ApiUrl
"@
Set-Content -Path $wrapperPath -Value $wrapperContent -Encoding ASCII -NoNewline

schtasks /create /tn "PFI-AgentePEP" /tr "`"$wrapperPath`"" /sc onlogon /rl limited /f
if ($LASTEXITCODE -ne 0) {
    throw "schtasks /create fallo (exit code $LASTEXITCODE)"
}

Write-Host "Tarea 'PFI-AgentePEP' registrada. Arranca en el proximo inicio de sesion."
Write-Host "Para probarla ahora sin reiniciar sesion: schtasks /run /tn PFI-AgentePEP"

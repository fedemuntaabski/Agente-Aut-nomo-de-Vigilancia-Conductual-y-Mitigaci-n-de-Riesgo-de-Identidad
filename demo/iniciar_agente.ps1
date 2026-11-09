<#
.SYNOPSIS
    Arranca el agente (PEP) de Lucia en esta PC, apuntado a la API de AWS (o a la local con -ApiUrlLocal).

.DESCRIPTION
    Correrlo en su propia ventana de PowerShell y dejarla abierta (Ctrl+C para detenerlo).
    - DEMO_ROOT = C:\Empresa; vigila Proveedores y "Sueldos 2026"; la carpeta protegida es "Sueldos 2026".
    - --hora-simulada 11: los eventos se sellan a las 11 ART aunque se grabe a otra hora (demo\sembrar.py usa el
      mismo dia).
    - Marcador de proceso: el default del agente ('demo_exfil'), que es el que lleva demo\demo_exfil_sueldos.ps1.
      No se pasa --process-marker a proposito: el marcador quedaria en la linea de comandos del lanzador de
      python.exe del venv y el enforcement lo terminaria.
    - La key de agente sale de Parameter Store (/pfi-ueba/DEMO_AGENT_KEYS) y vive solo en este proceso.
#>
[CmdletBinding()]
param([string]$ApiUrlLocal = '')

. "$PSScriptRoot\_demo.ps1"
Inicializar-Demo -ApiUrlLocal $ApiUrlLocal
$keys = Get-KeysDemo
if (-not $keys.ContainsKey($script:Uid)) { Fallar 'Falta la key de agente de Lucia: correr .\demo\preparar_estado.ps1' }
foreach ($c in @($script:CarpetaProveedores, $script:CarpetaSueldos)) {
    if (-not (Test-Path -LiteralPath $c)) { Fallar ('Falta ' + $c + ': correr .\demo\preparar_estado.ps1') }
}
$otro = Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match 'agent\.main' -and $_.CommandLine -notmatch '--revert' }
if ($otro) { Fallar ('Ya hay un agente corriendo (PID ' + (($otro | ForEach-Object { $_.ProcessId }) -join ', ') + '). Cerrar esa ventana primero.') }

$env:SCORING_AGENT_KEY = $keys[$script:Uid]
$env:AGENT_DEMO_ROOT = $script:DemoRoot
$env:AGENT_WATCH_DIRS = $script:CarpetaProveedores + ';' + $script:CarpetaSueldos
$Host.UI.RawUI.WindowTitle = 'Agente UMBRAL - ' + $script:AgentId + ' (' + $script:Uid + ')'
$log = Join-Path $PSScriptRoot ('registros\agente_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.log')
New-Item -ItemType Directory -Force -Path (Split-Path $log) | Out-Null

Escribir-Titulo ('Agente de ' + $script:Uid + ' -> ' + $script:ApiUrl)
Escribir-Info ('Log: ' + $log)
Push-Location (Get-RaizRepo)
try {
    & $script:Python -m agent.main --uid $script:Uid --agent-id $script:AgentId --country AR `
        --hora-simulada $script:HoraSimulada --api-url $script:ApiUrl --protected-path $script:CarpetaSueldos `
        --log-file $log
}
finally { Pop-Location }

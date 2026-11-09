<#
.SYNOPSIS
    Lanza el "ataque" simulado (demo\demo_exfil_sueldos.ps1) en una ventana nueva y deja marca de la hora.

.DESCRIPTION
    El nombre del script se arma por partes para que la linea de comandos de ESTA consola no contenga el marcador
    del agente: si lo contuviera, al llegar a 'critico' el agente cerraria tambien esta ventana.
    Los parametros pasan tal cual al script del ataque (-Ciclos, -VpnDesde, -Pais, -Pausa, -EsperaAlto).
#>
[CmdletBinding()]
param([int]$Ciclos = 3, [int]$VpnDesde = 2, [string]$Pais = 'RU', [double]$Pausa = 4, [double]$EsperaAlto = 10)

$script = Join-Path $PSScriptRoot ('demo_ex' + 'fil_sueldos.ps1')
if (-not (Test-Path $script)) { Write-Host ('No existe ' + $script) -ForegroundColor Red; exit 1 }
$agente = Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match 'agent\.main' -and $_.CommandLine -notmatch '--revert' }
if (-not $agente) { Write-Host 'El agente no esta corriendo: .\demo\iniciar_agente.ps1 en otra ventana.' -ForegroundColor Red; exit 1 }
if (Test-Path 'C:\Empresa\country_override.txt') { Write-Host 'Quedo un override de pais de otra toma: correr .\demo\reset_toma.ps1' -ForegroundColor Red; exit 1 }

$marcas = Join-Path $PSScriptRoot 'registros\marcas.csv'
New-Item -ItemType Directory -Force -Path (Split-Path $marcas) | Out-Null
Add-Content -LiteralPath $marcas -Value ('ataque_inicio,' + (Get-Date).ToString('o'))
Start-Process -FilePath powershell.exe -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $script + '"'),
    '-Ciclos', $Ciclos, '-VpnDesde', $VpnDesde, '-Pais', $Pais, '-Pausa', $Pausa, '-EsperaAlto', $EsperaAlto)
Write-Host ('Ataque lanzado ' + (Get-Date -Format 'HH:mm:ss') + ' en una ventana nueva.') -ForegroundColor Yellow

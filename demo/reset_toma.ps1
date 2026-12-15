<#
.SYNOPSIS
    Deja todo listo para repetir la toma: agente detenido, carpeta revertida, Lucia re-sembrada en 'bajo',
    Keycloak limpio y companeros con latido fresco. Idempotente.

.DESCRIPTION
    1. Detiene el agente si sigue corriendo (-NoDetenerAgente para solo avisar).
    2. demo\revertir.ps1 (ACL y overrides de pais).
    3. Borra los envio_*.zip que hayan quedado en "Sueldos 2026".
    4. demo\preparar_estado.ps1 -SoloLucia: DELETE de Lucia (estado + historial), nueva siembra, latido a los
       companeros, Keycloak sin nivel, sin OTP y sin sesiones (~4 min con la latencia de la nube).
    Despues: .\demo\iniciar_agente.ps1 en su ventana.
#>
[CmdletBinding()]
param([switch]$NoDetenerAgente, [string]$ApiUrlLocal = '')

. "$PSScriptRoot\_demo.ps1"
Escribir-Titulo 'Reset de la toma'
$agente = @(Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match 'agent\.main' -and $_.CommandLine -notmatch '--revert' })
if ($agente.Count -gt 0) {
    if ($NoDetenerAgente) { Fallar 'El agente sigue corriendo: Ctrl+C en su ventana y volver a correr este script.' }
    $agente | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 2
    Escribir-Ok 'Agente detenido'
}
& (Join-Path $PSScriptRoot 'revertir.ps1')
if ($LASTEXITCODE -ne 0) { Fallar 'La reversion fallo: ver arriba.' }
Get-ChildItem -LiteralPath $script:CarpetaSueldos -Filter 'envio_*' -ErrorAction SilentlyContinue | Remove-Item -Force
& (Join-Path $PSScriptRoot 'preparar_estado.ps1') -SoloLucia -ApiUrlLocal $ApiUrlLocal
if ($LASTEXITCODE -ne 0) { Fallar 'La preparacion fallo: ver arriba.' }
Escribir-Ok 'Listo para otra toma: .\demo\iniciar_agente.ps1 en su ventana.'

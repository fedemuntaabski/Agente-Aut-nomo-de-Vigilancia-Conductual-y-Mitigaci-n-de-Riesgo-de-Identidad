<#
.SYNOPSIS
    Cronometro de la toma (solo lectura): sondea GET /usuarios/<uid>/score cada segundo e imprime cada cambio de
    nivel y la confirmacion del agente, con segundos desde el inicio del ataque (demo\atacar.ps1 deja la marca).

.DESCRIPTION
    Pensado para una ventana fuera de cuadro durante la grabacion y para los ensayos: guarda todo en
    demo\registros\monitor_<fecha>.csv. Ctrl+C para cortar (o -Segundos).
#>
[CmdletBinding()]
param([int]$Segundos = 600, [string]$ApiUrlLocal = '')

. "$PSScriptRoot\_demo.ps1"
Inicializar-Demo -ApiUrlLocal $ApiUrlLocal
$csv = Join-Path $PSScriptRoot ('registros\monitor_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.csv')
New-Item -ItemType Directory -Force -Path (Split-Path $csv) | Out-Null
Set-Content -LiteralPath $csv -Value 'hora,t_ataque_s,nivel,score,accion_id,total_events,confirmacion,motivo'
$marcas = Join-Path $PSScriptRoot 'registros\marcas.csv'
$inicioMonitor = Get-Date
$ultimo = ''
Escribir-Titulo ('Monitor de ' + $script:Uid + ' (' + $script:ApiUrl + ')')
while (((Get-Date) - $inicioMonitor).TotalSeconds -lt $Segundos) {
    $ini = $null
    if (Test-Path $marcas) {
        $l = Get-Content $marcas | Where-Object { $_ -like 'ataque_inicio,*' } | Select-Object -Last 1
        if ($l) { $ini = [datetime]::Parse(($l -split ',', 2)[1]) }
        if ($ini -and $ini -lt $inicioMonitor) { $ini = $null }  # marca de una toma anterior
    }
    try { $s = Get-EstadoLucia } catch { Start-Sleep -Seconds 1; continue }
    $conf = [string]$s.last_confirmacion_accion_id + '/' + [string]$s.last_confirmacion_estado
    $clave = [string]$s.nivel_sugerido + '|' + $conf
    if ($clave -ne $ultimo) {
        $t = ''; if ($ini) { $t = '{0:N1}' -f ((Get-Date) - $ini).TotalSeconds }
        $score = '{0:N1}' -f [double]$s.risk_score_hibrido
        $color = @{ bajo = 'Green'; medio = 'Yellow'; alto = 'DarkYellow'; critico = 'Red' }[[string]$s.nivel_sugerido]
        if (-not $color) { $color = 'Gray' }
        Write-Host (('{0}  t={1,6}s  {2,-8} score={3,5}  accion={4,-19} eventos={5}  agente={6}' -f (Get-Date -Format 'HH:mm:ss'), $t,
            $s.nivel_sugerido, $score, $s.accion_id, $s.total_events, $conf)) -ForegroundColor $color
        $motivo = ([string]$s.motivo) -replace ',', ';'
        Add-Content -LiteralPath $csv -Value ((Get-Date).ToString('o') + ',' + $t + ',' + $s.nivel_sugerido + ',' + $score.Replace(',', '.') + ',' +
            $s.accion_id + ',' + $s.total_events + ',' + $conf + ',' + $motivo)
        $ultimo = $clave
    }
    Start-Sleep -Milliseconds 1000
}

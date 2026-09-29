<#
.SYNOPSIS
    Prende la instancia de la API y espera a que este lista.

.DESCRIPTION
    start-instances, espera running y que figure Online en SSM, y espera /health/ready:
    por CloudFront si la distribucion existe; si no, por SSM (curl a 127.0.0.1). Imprime la
    URL del dashboard y la del agente. AL FINAL SIEMPRE avisa que la instancia quedo prendida.

.PARAMETER MinutosSalud
    Minutos maximos de espera de /health/ready (default 10). Si no llega a 200 avisa y sigue:
    en el primer arranque, antes de desplegar la API, es lo esperado.
.PARAMETER DryRun
    Imprime cada comando AWS sin ejecutarlo.
#>
[CmdletBinding()]
param(
    [Alias('Profile')][string]$PerfilAws = 'pfi',
    [string]$Region = 'us-east-2',
    [string]$Proyecto = 'pfi-ueba',
    [int]$MinutosSalud = 10,
    [switch]$DryRun
)

. "$PSScriptRoot\_comun.ps1"

Escribir-Titulo 'Prender la instancia'
if (Test-DryRun) { Escribir-Aviso 'Modo -DryRun: los comandos AWS solo se imprimen.' }

$instancia = Get-InstanciaId
Escribir-Info ('Instancia: ' + $instancia)

$estado = Get-EstadoInstancia -InstanciaId $instancia
if ($estado -eq 'running') {
    Escribir-Aviso 'La instancia ya estaba running.'
}
else {
    Invoke-Aws -Argumentos @('ec2', 'start-instances', '--instance-ids', $instancia) | Out-Null
}
$prendida = $true

try {
    Invoke-Aws -Argumentos @('ec2', 'wait', 'instance-running', '--instance-ids', $instancia) | Out-Null
    if (-not (Test-DryRun)) { Escribir-Ok 'Estado: running.' }

    $ssm = Esperar-SsmOnline -InstanciaId $instancia -EsperaSegundos 300
    if (Test-DryRun) { Escribir-Info '(DryRun) se asume SSM Online.' }
    elseif ($ssm) { Escribir-Ok 'SSM: Online.' } else { Escribir-Aviso 'La instancia no figura Online en SSM (5 min). Revisa el rol/SCP: docs/infra/runbook_demo.md.' }

    $cf = Get-Distribucion
    $urlDashboard = $null
    $urlAgente = $null
    if ($null -ne $cf) {
        $urlDashboard = 'https://' + $cf.Dominio
        $urlAgente = $urlDashboard + '/api'
    }
    else {
        Escribir-Aviso 'No existe la distribucion de CloudFront: no hay URL publica todavia.'
    }

    # --- Salud -----------------------------------------------------------------------------------
    $sano = $false
    $limite = (Get-Date).AddMinutes($MinutosSalud)
    if (Test-DryRun) {
        if ($null -ne $cf) { Write-Host ('[DRY-RUN] GET ' + $urlAgente + '/health/ready  (hasta ' + $MinutosSalud + ' min)') -ForegroundColor DarkYellow }
        else { Write-Host '[DRY-RUN] salud por SSM: curl -fsS http://127.0.0.1:8001/health/ready' -ForegroundColor DarkYellow }
        if ($null -eq $cf) {
            Invoke-SsmComando -InstanciaId $instancia -Comandos @('curl -fsS -m 5 http://127.0.0.1:8001/health/ready') -Comentario 'pfi-ueba prender: salud' | Out-Null
        }
        $sano = $true
    }
    elseif ($null -ne $cf) {
        Escribir-Info ('Esperando ' + $urlAgente + '/health/ready ...')
        while ($true) {
            try {
                $resp = Invoke-WebRequest -Uri ($urlAgente + '/health/ready') -UseBasicParsing -TimeoutSec 15
                if ($resp.StatusCode -eq 200) { $sano = $true; break }
            }
            catch { }
            if ((Get-Date) -gt $limite) { break }
            Start-Sleep -Seconds 10
        }
    }
    elseif ($ssm) {
        Escribir-Info 'Esperando /health/ready por SSM (curl a 127.0.0.1:8001) ...'
        while ($true) {
            $s = Invoke-SsmComando -InstanciaId $instancia -Comandos @('curl -fsS -m 5 http://127.0.0.1:8001/health/ready') -Comentario 'pfi-ueba prender: salud' -TimeoutEjecucionSeg 60 -EsperaMaximaSeg 120
            if ($s.Estado -eq 'Success') { $sano = $true; break }
            if ((Get-Date) -gt $limite) { break }
            Start-Sleep -Seconds 15
        }
    }
    if (Test-DryRun) { Escribir-Info '(DryRun) se asume /health/ready 200.' }
    elseif ($sano) { Escribir-Ok '/health/ready: 200.' }
    else { Escribir-Aviso ('/health/ready no respondio 200 en ' + $MinutosSalud + ' min. Si todavia no desplegaste la API es lo esperado; si no, mira los logs: journalctl -u scoring-api (por SSM).') }

    if ($null -ne $urlDashboard) {
        Write-Host ''
        Write-Host ('Dashboard : ' + $urlDashboard)
        Write-Host ('Agente    : python -m agent.main --api-url ' + $urlAgente + '   (con SCORING_AGENT_KEY)')
    }
}
finally {
    if ($prendida) {
        Write-Host ''
        Write-Host '################################################################' -ForegroundColor Red
        Write-Host '#  LA INSTANCIA QUEDÓ PRENDIDA: cobra mientras esté así.       #' -ForegroundColor Red
        Write-Host '#  Apagala con apagar.ps1                                      #' -ForegroundColor Red
        Write-Host '################################################################' -ForegroundColor Red
    }
}

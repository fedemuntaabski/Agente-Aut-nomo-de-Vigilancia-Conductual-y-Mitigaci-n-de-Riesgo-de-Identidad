<#
.SYNOPSIS
    Prende la instancia de la API y espera a que este lista.

.DESCRIPTION
    start-instances, espera running y que figure Online en SSM, y espera a que
    https://<ip-con-guiones>.sslip.io/api/health/ready (Caddy, plan B) responda 200 (TLS
    verificado). Si no responde y SSM esta Online, prueba la API por loopback para distinguir
    "API viva, falta Caddy" de "API caida". Imprime la URL del dashboard y el comando del
    agente. AL FINAL SIEMPRE avisa que la instancia quedo prendida.

.PARAMETER MinutosSalud
    Minutos maximos de espera de /health/ready por HTTPS (default 3). Si no llega a 200 avisa y
    sigue: antes de instalar Caddy (instalar_caddy.ps1) es lo esperado.
.PARAMETER DryRun
    Imprime cada comando AWS sin ejecutarlo.
#>
[CmdletBinding()]
param(
    [Alias('Profile')][string]$PerfilAws = 'pfi',
    [string]$Region = 'us-east-2',
    [string]$Proyecto = 'pfi-ueba',
    [int]$MinutosSalud = 3,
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
elseif ($estado -eq 'pending') {
    Escribir-Aviso 'La instancia ya se esta iniciando (pending): no se vuelve a llamar start-instances.'
}
else {
    if ($estado -eq 'stopping') {
        # start-instances falla con IncorrectInstanceState mientras se apaga.
        Escribir-Aviso 'La instancia se esta apagando (stopping): se espera a que termine antes de prenderla.'
        Invoke-Aws -Argumentos @('ec2', 'wait', 'instance-stopped', '--instance-ids', $instancia) | Out-Null
    }
    Invoke-Aws -Argumentos @('ec2', 'start-instances', '--instance-ids', $instancia) | Out-Null
}
$prendida = $true

try {
    Invoke-Aws -Argumentos @('ec2', 'wait', 'instance-running', '--instance-ids', $instancia) | Out-Null
    if (-not (Test-DryRun)) { Escribir-Ok 'Estado: running.' }

    $ssm = Esperar-SsmOnline -InstanciaId $instancia -EsperaSegundos 300
    if (Test-DryRun) { Escribir-Info '(DryRun) se asume SSM Online.' }
    elseif ($ssm) { Escribir-Ok 'SSM: Online.' } else { Escribir-Aviso 'La instancia no figura Online en SSM (5 min). Revisa el rol/SCP: docs/infra/runbook_demo.md.' }

    $hostSslip = Get-HostSslip $instancia
    $urlDashboard = 'https://' + $hostSslip
    $urlAgente = $urlDashboard + '/api'

    # --- Salud por HTTPS (Caddy) ---------------------------------------------------------------
    $sano = $false
    if (Test-DryRun) {
        Write-Host ('[DRY-RUN] GET ' + $urlAgente + '/health/ready  (hasta ' + $MinutosSalud + ' min)') -ForegroundColor DarkYellow
        $sano = $true
    }
    else {
        Escribir-Info ('Esperando ' + $urlAgente + '/health/ready ...')
        $limite = (Get-Date).AddMinutes($MinutosSalud)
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
    if (Test-DryRun) { Escribir-Info '(DryRun) se asume /health/ready 200.' }
    elseif ($sano) { Escribir-Ok '/health/ready por HTTPS: 200.' }
    else {
        Escribir-Aviso ('/health/ready por HTTPS no respondio 200 en ' + $MinutosSalud + ' min.')
        if ($ssm) {
            $s = Invoke-SsmComando -InstanciaId $instancia -Comandos @('curl -fsS -m 5 http://127.0.0.1:8001/health/ready') -Comentario 'pfi-ueba prender: salud loopback' -TimeoutEjecucionSeg 60 -EsperaMaximaSeg 120
            if ($s.Estado -eq 'Success') { Escribir-Aviso 'La API responde por loopback: falta Caddy (instalar_caddy.ps1) o el certificado (journalctl -u caddy, por SSM).' }
            else { Escribir-Aviso 'La API tampoco responde por loopback: journalctl -u scoring-api (por SSM). Si todavia no desplegaste la API es lo esperado.' }
        }
    }

    Write-Host ''
    Write-Host ('Dashboard : ' + $urlDashboard)
    Write-Host ('Agente    : python -m agent.main --api-url ' + $urlAgente + '   (con SCORING_AGENT_KEY)')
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

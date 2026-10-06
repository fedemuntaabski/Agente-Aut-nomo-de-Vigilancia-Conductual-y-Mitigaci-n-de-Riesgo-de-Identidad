<#
.SYNOPSIS
    Muestra el estado de la infraestructura (solo lectura).

.DESCRIPTION
    Estado de la instancia, si figura Online en SSM, si existe la distribucion de CloudFront y
    la ultima release instalada (por SSM; solo si la instancia esta running y Online).

.PARAMETER DryRun
    Imprime cada comando AWS sin ejecutarlo.
#>
[CmdletBinding()]
param(
    [Alias('Profile')][string]$PerfilAws = 'pfi',
    [string]$Region = 'us-east-2',
    [string]$Proyecto = 'pfi-ueba',
    [switch]$DryRun
)

. "$PSScriptRoot\_comun.ps1"

Escribir-Titulo 'Estado'
if (Test-DryRun) { Escribir-Aviso 'Modo -DryRun: los comandos AWS solo se imprimen.' }

$instancia = Get-InstanciaId
$estado = Get-EstadoInstancia -InstanciaId $instancia -EnSeco 'running'
Write-Host ('Instancia      : ' + $instancia + '  (' + $estado + ')')
if ($estado -eq 'running') { Escribir-Aviso 'La instancia esta PRENDIDA y cobra. Apagala con apagar.ps1.' }

$ssm = 'no aplica (instancia no running)'
$online = $false
if ($estado -eq 'running') {
    $ping = Invoke-Aws -EnSeco 'Online' -Argumentos @(
        'ssm', 'describe-instance-information',
        '--filters', ('Key=InstanceIds,Values=' + $instancia),
        '--query', 'InstanceInformationList[0].PingStatus', '--output', 'text')
    $online = (([string]$ping).Trim() -eq 'Online')
    if ($online) { $ssm = 'Online' } else { $ssm = 'NO figura Online' }
}
Write-Host ('SSM            : ' + $ssm)

$cf = Get-Distribucion
if ($null -eq $cf) { Write-Host 'CloudFront     : no existe la distribucion' }
else {
    Write-Host ('CloudFront     : ' + $cf.Id + '  https://' + $cf.Dominio)
    Write-Host ('URL del agente : https://' + $cf.Dominio + '/api')
}
if ($estado -eq 'running') {
    $hostSslip = Get-HostSslip $instancia
    Write-Host ('Plan B (Caddy) : https://' + $hostSslip + '   agente: https://' + $hostSslip + '/api')
}

$release = 'no se consulta (la instancia no esta running y Online)'
if ($estado -eq 'running' -and $online) {
    $r = Invoke-SsmComando -InstanciaId $instancia -Comandos @('readlink -f /opt/scoring/current 2>/dev/null || echo "(sin release instalada)"') -Comentario 'pfi-ueba estado' -TimeoutEjecucionSeg 60 -EsperaMaximaSeg 120
    if (Test-DryRun) { $release = '(DryRun)' }
    elseif ($r.Estado -eq 'Success') { $release = $r.Salida.Trim() } else { $release = 'error al consultar (' + $r.Estado + ')' }
}
Write-Host ('Release activa : ' + $release)

<#
.SYNOPSIS
    Muestra el estado de la infraestructura y que recursos estan generando costo (solo lectura).

.DESCRIPTION
    Estado de la instancia (tipo, running/stopped), Elastic IP, volumen EBS, si figura Online en
    SSM, la URL del plan B (Caddy en la EC2), si existe la distribucion de CloudFront (hoy no) y
    la ultima release instalada (por SSM; solo si la instancia esta running y Online).
    Termina con el bloque "COSTOS ACTIVOS": que cobra por hora y que cobra aunque este apagada.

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

# Campos separados por espacios de una consulta --output text. 'None' (valor nulo del CLI) -> ''.
function Get-Campos([string]$Texto) {
    return @(([string]$Texto).Trim() -split '\s+' | ForEach-Object { if ($_ -eq 'None') { '' } else { $_ } })
}

Escribir-Titulo 'Estado'
if (Test-DryRun) { Escribir-Aviso 'Modo -DryRun: los comandos AWS solo se imprimen.' }

$instancia = Get-InstanciaId
$d = Get-Campos (Invoke-Aws -EnSeco 'running t3.medium 1.2.3.4 vol-0dryrun' -Argumentos @(
        'ec2', 'describe-instances', '--instance-ids', $instancia,
        '--query', 'Reservations[0].Instances[0].[State.Name,InstanceType,PublicIpAddress,BlockDeviceMappings[0].Ebs.VolumeId]',
        '--output', 'text'))
$estado = [string]$d[0]
$tipo = [string]$d[1]
$volumenId = [string]$d[3]
Write-Host ('Instancia      : ' + $instancia + '  (' + $estado + ', ' + $tipo + ')')

# Elastic IP del proyecto (tag Name de main.tf). Sigue cobrando con la instancia apagada.
$e = Get-Campos (Invoke-Aws -EnSeco '1.2.3.4 eipassoc-0dryrun' -Argumentos @(
        'ec2', 'describe-addresses',
        '--filters', ('Name=tag:Name,Values=' + $Proyecto + '-api-eip'),
        '--query', 'Addresses[0].[PublicIp,AssociationId]', '--output', 'text'))
$ip = [string]$e[0]
$eipAsociada = ($e.Count -gt 1 -and $e[1] -ne '')
if ($ip -eq '') { Write-Host ('Elastic IP     : no se encontro (tag Name=' + $Proyecto + '-api-eip)') }
else { Write-Host ('Elastic IP     : ' + $ip + $(if ($eipAsociada) { '  (asociada)' } else { '  (SIN ASOCIAR)' })) }

# Volumen raiz.
$gb = ''
if ($volumenId -ne '') {
    $v = Get-Campos (Invoke-Aws -EnSeco '30 gp3 in-use' -Argumentos @(
            'ec2', 'describe-volumes', '--volume-ids', $volumenId,
            '--query', 'Volumes[0].[Size,VolumeType,State]', '--output', 'text'))
    $gb = [string]$v[0]
    Write-Host ('EBS raiz       : ' + $volumenId + '  ' + $v[0] + ' GB ' + $v[1] + ' (' + $v[2] + ')')
}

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

# Plan B: el host sslip sale de la Elastic IP, asi que se muestra tambien con la instancia apagada.
if ($ip -match '^\d+\.\d+\.\d+\.\d+$') {
    $hostSslip = ($ip -replace '\.', '-') + '.sslip.io'
    Write-Host ('Plan B (Caddy) : https://' + $hostSslip + '   agente: https://' + $hostSslip + '/api')
    if ($estado -ne 'running') { Write-Host '                 (la URL no responde mientras la instancia no este running)' }
}

$cf = Get-Distribucion
if ($null -eq $cf) { Write-Host 'CloudFront     : no creada (plan B: cloudfront_habilitado=false)' }
else {
    Write-Host ('CloudFront     : ' + $cf.Id + '  https://' + $cf.Dominio)
    Write-Host ('URL del agente : https://' + $cf.Dominio + '/api')
}

$release = 'no se consulta (la instancia no esta running y Online)'
if ($estado -eq 'running' -and $online) {
    $r = Invoke-SsmComando -InstanciaId $instancia -Comandos @('readlink -f /opt/scoring/current 2>/dev/null || echo "(sin release instalada)"') -Comentario 'pfi-ueba estado' -TimeoutEjecucionSeg 60 -EsperaMaximaSeg 120
    if (Test-DryRun) { $release = '(DryRun)' }
    elseif ($r.Estado -eq 'Success') { $release = $r.Salida.Trim() } else { $release = 'error al consultar (' + $r.Estado + ')' }
}
Write-Host ('Release activa : ' + $release)

# --- Costos activos -------------------------------------------------------------------------------
Escribir-Titulo 'COSTOS ACTIVOS'
if ($estado -eq 'running') { Escribir-Error ('EC2 ' + $tipo + ' PRENDIDA: cobra por hora. Apagala con apagar.ps1.') }
elseif ($estado -eq 'stopped') { Escribir-Ok 'EC2 apagada: sin costo de computo.' }
else { Escribir-Aviso ('EC2 en estado "' + $estado + '": transitorio, volve a correr estado.ps1.') }
if ($ip -ne '') { Escribir-Aviso ('Elastic IP ' + $ip + ': cobra siempre (~USD 3,65/mes), este o no la instancia prendida.') }
if ($gb -ne '') { Escribir-Aviso ('EBS ' + $gb + ' GB: cobra siempre (~USD 2,40/mes por 30 GB gp3).') }
if ($ip -ne '' -and -not $eipAsociada) { Escribir-Aviso 'La Elastic IP esta SIN ASOCIAR: es costo sin uso.' }
if ($estado -eq 'stopped') { Escribir-Info 'Costo fijo con todo apagado: ~USD 6/mes (EIP + EBS). S3, SSM Standard y KMS aws/ssm: ~0.' }
Escribir-Info 'Para revisar el resto de la cuenta (otras regiones, snapshots, NAT, LB): revisar_gastos.ps1.'

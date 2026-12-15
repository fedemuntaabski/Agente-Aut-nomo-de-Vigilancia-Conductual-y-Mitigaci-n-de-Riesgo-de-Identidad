<#
.SYNOPSIS
    Revisa si hay algo en la cuenta que genere costo y cuanto se gasto en el mes (SOLO LECTURA).

.DESCRIPTION
    Usa unicamente comandos describe/list/get de AWS. No usa Cost Explorer (cobra por consulta): el
    gasto sale de "aws budgets describe-budgets" (CalculatedSpend), que es gratis.

    Por cada region de "ec2 describe-regions" (las que el SCP de la organizacion bloquea se
    informan y se sigue): instancias EC2, volumenes EBS, snapshots propios, Elastic IPs, NAT
    Gateways, load balancers (elbv2 y clasico) e instancias RDS. Globales: CloudFront, buckets S3
    y presupuesto.

    Semaforo y codigo de salida:
      VERDE    (0)  nada prendido; solo los costos fijos esperados (1 EIP + EBS de 30 GB, ~USD 6/mes).
      AMARILLO (1)  algo que cuesta poco y no deberia estar (volumen suelto, snapshot, EIP sin asociar)
                    o algo que no se pudo revisar.
      ROJO     (2)  instancia running u otro recurso con costo por hora. Se muestra el comando para
                    apagarlo/borrarlo, pero este script NUNCA lo ejecuta.

.PARAMETER SoloRegionPrincipal
    Revisa solo -RegionPrincipal (rapido).
#>
[CmdletBinding()]
param(
    [Alias('Profile')][string]$PerfilAws = 'pfi',
    [string]$RegionPrincipal = 'us-east-2',
    [switch]$SoloRegionPrincipal
)

. "$PSScriptRoot\_comun.ps1"

# Invoke-Aws lee $PerfilAws y $Region del scope del script.
$Region = $RegionPrincipal
$DryRun = $false

$script:Rojos = @()
$script:Amarillos = @()

function Marcar-Rojo([string]$Texto, [string]$Comando) {
    $script:Rojos += [pscustomobject]@{ Texto = $Texto; Comando = $Comando }
}
function Marcar-Amarillo([string]$Texto) { $script:Amarillos += $Texto }

function Formatear-Usd($Valor) {
    if ($null -eq $Valor) { return 'no disponible' }
    return ('USD ' + ([double]$Valor).ToString('0.00', [Globalization.CultureInfo]::InvariantCulture))
}

# Una consulta de lectura. No lanza: devuelve @{Estado = ok|denegado|error; Datos; Mensaje}.
# "denegado" = AccessDenied/UnauthorizedOperation (el SCP o IAM no dejan).
function Consultar([string[]]$Argumentos) {
    try {
        $t = Invoke-Aws -Argumentos ($Argumentos + @('--output', 'json'))
    }
    catch {
        $m = $_.Exception.Message
        $e = 'error'
        if ($m -match 'UnauthorizedOperation|AccessDenied|explicit deny') { $e = 'denegado' }
        return [pscustomobject]@{ Estado = $e; Datos = @(); Mensaje = $m }
    }
    $d = @()
    if ($t -ne '') {
        # Sin pipeline: en PS 5.1 ConvertFrom-Json entrega un array como un unico objeto.
        $x = ConvertFrom-Json -InputObject $t
        foreach ($i in @($x)) { if ($null -ne $i) { $d += $i } }
    }
    return [pscustomobject]@{ Estado = 'ok'; Datos = $d; Mensaje = '' }
}

# Recursos que cuestan por hora: ninguno deberia existir. {0}=id {1}=region {2}=perfil.
$costosPorHora = @(
    @{ Etiqueta = 'NAT Gateway'
        Argumentos = @('ec2', 'describe-nat-gateways', '--filter', 'Name=state,Values=pending,available,deleting', '--query', 'NatGateways[].{Id:NatGatewayId,Info:State}')
        Comando = 'aws ec2 delete-nat-gateway --nat-gateway-id {0} --region {1} --profile {2}' },
    @{ Etiqueta = 'Load balancer (ALB/NLB)'
        Argumentos = @('elbv2', 'describe-load-balancers', '--query', 'LoadBalancers[].{Id:LoadBalancerArn,Info:LoadBalancerName}')
        Comando = 'aws elbv2 delete-load-balancer --load-balancer-arn {0} --region {1} --profile {2}' },
    @{ Etiqueta = 'Load balancer clasico'
        Argumentos = @('elb', 'describe-load-balancers', '--query', 'LoadBalancerDescriptions[].{Id:LoadBalancerName,Info:DNSName}')
        Comando = 'aws elb delete-load-balancer --load-balancer-name {0} --region {1} --profile {2}' },
    @{ Etiqueta = 'RDS'
        Argumentos = @('rds', 'describe-db-instances', '--query', 'DBInstances[].{Id:DBInstanceIdentifier,Info:DBInstanceStatus}')
        Comando = 'aws rds delete-db-instance --db-instance-identifier {0} --skip-final-snapshot --region {1} --profile {2}   (ojo: borra los datos)' }
)

# Devuelve $true si la region es accesible. Usa (y deja seteado) $Region.
function Revisar-Region([string]$R) {
    $esPrincipal = ($R -eq $RegionPrincipal)

    # Sonda: si el SCP bloquea la region, falla aca y no se sigue.
    $ins = Consultar @('ec2', 'describe-instances',
        '--filters', 'Name=instance-state-name,Values=pending,running,stopping,stopped',
        '--query', "Reservations[].Instances[].{Id:InstanceId,Tipo:InstanceType,Estado:State.Name,Nombre:Tags[?Key=='Name']|[0].Value}")
    if ($ins.Estado -eq 'denegado') {
        Escribir-Info ($R + ': bloqueada por SCP (no se pueden crear recursos ahi)')
        return $false
    }
    if ($ins.Estado -eq 'error') {
        Escribir-Aviso ($R + ': no se pudo revisar: ' + $ins.Mensaje)
        Marcar-Amarillo ($R + ': no se pudo revisar la region')
        return $true
    }

    Write-Host ''
    Write-Host ('--- ' + $R + ' ---') -ForegroundColor Cyan
    $hallado = $false

    foreach ($i in $ins.Datos) {
        $hallado = $true
        $txt = ('EC2 ' + $i.Id + ' (' + $i.Tipo + ', Name=' + $i.Nombre + ', ' + $i.Estado + ')')
        if ($i.Estado -eq 'stopped') { Escribir-Info ($txt + ' - apagada, sin costo de computo'); continue }
        Escribir-Error ($txt + ' - COBRA POR HORA')
        if ($esPrincipal -and $i.Nombre -eq 'pfi-ueba-api') { $cmd = '.\infra\deploy\apagar.ps1' }
        else { $cmd = 'aws ec2 stop-instances --instance-ids ' + $i.Id + ' --region ' + $R + ' --profile ' + $PerfilAws }
        Marcar-Rojo ($R + ': instancia ' + $i.Id + ' en estado ' + $i.Estado) $cmd
    }

    $vol = Consultar @('ec2', 'describe-volumes', '--query', 'Volumes[].{Id:VolumeId,GB:Size,Estado:State,Instancia:Attachments[0].InstanceId}')
    if ($vol.Estado -ne 'ok') { Escribir-Aviso ('EBS: no se pudo revisar'); Marcar-Amarillo ($R + ': no se pudo revisar EBS') }
    foreach ($v in $vol.Datos) {
        $hallado = $true
        $txt = ('EBS ' + $v.Id + ' ' + $v.GB + ' GB')
        if ($null -eq $v.Instancia) {
            Escribir-Aviso ($txt + ' SUELTO (sin instancia, costo sin uso)')
            Marcar-Amarillo ($R + ': volumen suelto ' + $v.Id + ' (' + $v.GB + ' GB)')
        }
        else { Escribir-Info ($txt + ' asociado a ' + $v.Instancia) }
    }

    $snap = Consultar @('ec2', 'describe-snapshots', '--owner-ids', 'self', '--query', 'Snapshots[].{Id:SnapshotId,GB:VolumeSize}')
    if ($snap.Estado -ne 'ok') { Escribir-Aviso ('Snapshots: no se pudo revisar'); Marcar-Amarillo ($R + ': no se pudo revisar snapshots') }
    foreach ($s in $snap.Datos) {
        $hallado = $true
        Escribir-Aviso ('Snapshot ' + $s.Id + ' (' + $s.GB + ' GB) - cuesta por GB-mes')
        Marcar-Amarillo ($R + ': snapshot ' + $s.Id)
    }

    # Esperado: 1 EIP asociada en la region principal y ninguna en las demas.
    $eip = Consultar @('ec2', 'describe-addresses', '--query', 'Addresses[].{Ip:PublicIp,Id:AllocationId,Asoc:AssociationId}')
    if ($eip.Estado -ne 'ok') { Escribir-Aviso ('Elastic IP: no se pudo revisar'); Marcar-Amarillo ($R + ': no se pudo revisar Elastic IPs') }
    $asociadas = 0
    foreach ($a in $eip.Datos) {
        $hallado = $true
        if ($null -eq $a.Asoc) {
            Escribir-Aviso ('Elastic IP ' + $a.Ip + ' (' + $a.Id + ') SIN ASOCIAR - cobra igual (~USD 3,65/mes)')
            Marcar-Amarillo ($R + ': Elastic IP sin asociar ' + $a.Ip)
            continue
        }
        $asociadas++
        $esperada = ($esPrincipal -and $asociadas -eq 1)
        # USD 0,005/h por IPv4 publica, este o no en uso: ~USD 3,65/mes. Liberar tras la entrega final.
        if ($esperada) { Escribir-Info ('Elastic IP ' + $a.Ip + ' asociada (esperada, ~USD 3,65/mes)') }
        else {
            Escribir-Aviso ('Elastic IP ' + $a.Ip + ' asociada (no esperada, ~USD 3,65/mes)')
            Marcar-Amarillo ($R + ': Elastic IP no esperada ' + $a.Ip)
        }
    }

    if ($eip.Datos.Count -gt 0) {
        Escribir-Info ('Elastic IPs en la region: ' + $eip.Datos.Count + ' (~USD ' + (3.65 * $eip.Datos.Count).ToString('0.00', [Globalization.CultureInfo]::InvariantCulture) + '/mes en total)')
    }

    foreach ($c in $costosPorHora) {
        $res = Consultar $c.Argumentos
        if ($res.Estado -ne 'ok') {
            Escribir-Aviso ($c.Etiqueta + ': no se pudo revisar')
            Marcar-Amarillo ($R + ': no se pudo revisar ' + $c.Etiqueta)
            continue
        }
        foreach ($x in $res.Datos) {
            $hallado = $true
            Escribir-Error ($c.Etiqueta + ' ' + $x.Id + ' (' + $x.Info + ') - COBRA POR HORA')
            Marcar-Rojo ($R + ': ' + $c.Etiqueta + ' ' + $x.Id) ($c.Comando -f $x.Id, $R, $PerfilAws)
        }
    }

    if (-not $hallado) { Escribir-Ok 'sin recursos' }
    return $true
}

# ---------------------------------------------------------------- regiones
Escribir-Titulo 'Regiones'
if ($SoloRegionPrincipal) { $regiones = @($RegionPrincipal) }
else {
    $lista = Consultar @('ec2', 'describe-regions', '--query', 'Regions[].RegionName')
    if ($lista.Estado -ne 'ok' -or $lista.Datos.Count -eq 0) {
        Escribir-Aviso 'No se pudo listar las regiones; se revisa solo la principal.'
        Marcar-Amarillo 'no se pudo listar las regiones'
        $regiones = @($RegionPrincipal)
    }
    else { $regiones = @($RegionPrincipal) + @($lista.Datos | Where-Object { $_ -ne $RegionPrincipal } | Sort-Object) }
}

$accesibles = 0
$bloqueadas = 0
foreach ($r in $regiones) {
    $Region = $r
    if (Revisar-Region $r) { $accesibles++ } else { $bloqueadas++ }
}
$Region = $RegionPrincipal
Write-Host ''
Escribir-Info ('Regiones accesibles: ' + $accesibles + ' | bloqueadas por SCP: ' + $bloqueadas)

# ---------------------------------------------------------------- globales
Escribir-Titulo 'CloudFront'
$cf = Consultar @('cloudfront', 'list-distributions', '--query', 'DistributionList.Items[].{Id:Id,Dominio:DomainName,Estado:Status,Habilitada:Enabled}')
if ($cf.Estado -ne 'ok') { Escribir-Aviso 'No se pudo consultar CloudFront.' }
elseif ($cf.Datos.Count -eq 0) { Escribir-Info 'Sin distribuciones.' }
foreach ($d in $cf.Datos) { Escribir-Info ($d.Id + '  ' + $d.Dominio + '  estado=' + $d.Estado + '  habilitada=' + $d.Habilitada) }

Escribir-Titulo 'Buckets S3'
$s3 = Consultar @('s3api', 'list-buckets', '--query', 'Buckets[].Name')
if ($s3.Estado -ne 'ok') { Escribir-Aviso 'No se pudo listar buckets S3.' }
elseif ($s3.Datos.Count -eq 0) { Escribir-Info 'Sin buckets.' }
foreach ($b in $s3.Datos) {
    $loc = Consultar @('s3api', 'get-bucket-location', '--bucket', [string]$b, '--query', 'LocationConstraint')
    $reg = 'us-east-1'   # LocationConstraint null = us-east-1
    if ($loc.Estado -ne 'ok') { $reg = '(region no disponible)' }
    elseif ($loc.Datos.Count -gt 0) { $reg = [string]$loc.Datos[0] }
    Escribir-Info ($b + '  [' + $reg + ']')
}

Escribir-Titulo 'Presupuesto y gasto del mes'
$cuenta = ''
try { $cuenta = Get-CuentaId } catch { Escribir-Aviso ('No se pudo obtener la cuenta: ' + $_.Exception.Message) }
$gasto = 'no disponible'
if ($cuenta -ne '') {
    $bud = Consultar @('budgets', 'describe-budgets', '--account-id', $cuenta, '--query',
        'Budgets[].{Nombre:BudgetName,Limite:BudgetLimit.Amount,Unidad:TimeUnit,Real:CalculatedSpend.ActualSpend.Amount,Pronostico:CalculatedSpend.ForecastedSpend.Amount}')
    if ($bud.Estado -ne 'ok') { Escribir-Aviso 'No se pudo consultar el presupuesto (budgets describe-budgets).' }
    elseif ($bud.Datos.Count -eq 0) { Escribir-Aviso 'La cuenta no tiene presupuestos: no hay gasto para mostrar.' }
    foreach ($b in $bud.Datos) {
        $pct = ''
        if ($null -ne $b.Real -and $null -ne $b.Limite -and [double]$b.Limite -gt 0) {
            $pct = ' (' + (([double]$b.Real / [double]$b.Limite) * 100).ToString('0.0', [Globalization.CultureInfo]::InvariantCulture) + '% del limite)'
        }
        Escribir-Info ('"' + $b.Nombre + '" (' + $b.Unidad + '): limite ' + (Formatear-Usd $b.Limite) + ' | gasto real ' + (Formatear-Usd $b.Real) + $pct + ' | pronostico ' + (Formatear-Usd $b.Pronostico))
        if ($b.Unidad -eq 'MONTHLY' -and $gasto -eq 'no disponible') { $gasto = Formatear-Usd $b.Real }
    }
}

# ---------------------------------------------------------------- resumen
Escribir-Titulo 'Resumen'
Write-Host ('Gasto del mes (presupuesto mensual): ' + $gasto)

if ($script:Rojos.Count -gt 0) {
    Write-Host ''
    Write-Host '[ROJO] Hay recursos que cobran POR HORA:' -ForegroundColor Red
    foreach ($x in $script:Rojos) { Write-Host ('  - ' + $x.Texto) -ForegroundColor Red }
    Write-Host ''
    Escribir-Info 'Para apagarlos/borrarlos (este script NO ejecuta nada):'
    foreach ($x in $script:Rojos) { Escribir-Info ('  ' + $x.Comando) }
}
if ($script:Amarillos.Count -gt 0) {
    Write-Host ''
    Write-Host '[AMARILLO] Cuesta poco pero no deberia estar (o no se pudo revisar):' -ForegroundColor Yellow
    foreach ($x in $script:Amarillos) { Write-Host ('  - ' + $x) -ForegroundColor Yellow }
}

if ($script:Rojos.Count -gt 0) { exit 2 }
if ($script:Amarillos.Count -gt 0) { exit 1 }
Write-Host ''
Write-Host '[VERDE] Nada prendido. Solo costos fijos esperados: 1 Elastic IP + EBS de 30 GB (~USD 6/mes).' -ForegroundColor Green
exit 0

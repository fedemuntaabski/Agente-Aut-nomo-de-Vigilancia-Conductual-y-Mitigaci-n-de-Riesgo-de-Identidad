<#
.SYNOPSIS
    Instala en la EC2 una release ya subida con empaquetar_api.ps1.

.DESCRIPTION
    Verifica que la instancia este running (si no, lo dice y sale: NO la prende), que figure
    Online en SSM y manda instalar_release.sh con ssm send-command (AWS-RunShellScript, timeout
    de ejecucion de 1 hora: alcanza para un pip install de TensorFlow). Consulta el resultado
    hasta que termine y muestra la salida.

.PARAMETER Release
    Id de release que imprimio empaquetar_api.ps1 (yyyyMMdd-HHmmss-<commit7>).
.PARAMETER MinutosSalud
    Minutos que espera instalar_release.sh a que /health/ready responda 200 (default 10).
.PARAMETER DryRun
    Imprime cada comando AWS sin ejecutarlo.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Release,
    [Alias('Profile')][string]$PerfilAws = 'pfi',
    [string]$Region = 'us-east-2',
    [string]$Proyecto = 'pfi-ueba',
    [int]$MinutosSalud = 10,
    [int]$TimeoutEjecucionSeg = 3600,
    [switch]$DryRun
)

. "$PSScriptRoot\_comun.ps1"

Escribir-Titulo ('Desplegar la API: release ' + $Release)
if (Test-DryRun) { Escribir-Aviso 'Modo -DryRun: los comandos AWS solo se imprimen.' }

if ($Release -notmatch '^\d{8}-\d{6}-[0-9a-f]{7}$') {
    throw ('Id de release invalido: "' + $Release + '". Formato: yyyyMMdd-HHmmss-<commit7> (lo imprime empaquetar_api.ps1).')
}

$cuenta = Get-CuentaId
$bucket = Get-BucketDeploy $cuenta
$instancia = Get-InstanciaId
Escribir-Info ('Instancia: ' + $instancia + '   Bucket: ' + $bucket)

$estado = Get-EstadoInstancia -InstanciaId $instancia -EnSeco 'running'
if ($estado -ne 'running') {
    Escribir-Error ('La instancia esta "' + $estado + '", no "running". Este script no la prende: corre .\prender.ps1 y vuelve a intentar.')
    exit 1
}

if (-not (Esperar-SsmOnline -InstanciaId $instancia -EsperaSegundos 120)) {
    Escribir-Error 'La instancia esta running pero no figura Online en SSM. Revisa el rol (AmazonSSMManagedInstanceCore), el SCP y docs/infra/runbook_demo.md (plan de contingencia).'
    exit 1
}

$comandos = @(
    ('aws s3 cp s3://' + $bucket + '/releases/' + $Release + '/instalar_release.sh /tmp/instalar_release.sh --region ' + $Region + ' --only-show-errors && bash /tmp/instalar_release.sh ' + $Release + ' ' + $bucket + ' ' + $Region + ' ' + $MinutosSalud)
)

Escribir-Info 'Enviando instalar_release.sh por SSM (puede tardar varios minutos si cambiaron las dependencias)...'
$r = Invoke-SsmComando -InstanciaId $instancia -Comandos $comandos -Comentario ('pfi-ueba desplegar_api ' + $Release) -TimeoutEjecucionSeg $TimeoutEjecucionSeg -EsperaMaximaSeg ($TimeoutEjecucionSeg + 300)

if (Test-DryRun) { Escribir-Aviso 'DryRun: no se ejecuto nada.'; exit 0 }

Write-Host ''
Write-Host '--- salida de la instancia ---'
if ($r.Salida.Trim() -ne '') { Write-Host $r.Salida }
if ($r.Error.Trim() -ne '') { Write-Host $r.Error -ForegroundColor DarkYellow }
Write-Host '------------------------------'

if ($r.Estado -eq 'Success') {
    Escribir-Ok ('Release ' + $Release + ' desplegada y sana.')
}
else {
    Escribir-Error ('El despliegue termino con estado ' + $r.Estado + ' (codigo ' + $r.Codigo + '). Ver la salida de arriba.')
    exit 1
}

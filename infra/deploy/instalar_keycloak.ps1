<#
.SYNOPSIS
    Instala Keycloak (realm ueba-demo) en la EC2 por SSM, detras de Caddy en /auth.

.DESCRIPTION
    Manda keycloak/instalar_keycloak.sh y iam_keycloak/realm-ueba-demo.json (base64 en el comando
    SSM, sin S3 ni SSH). Idempotente. Los secretos (admin, client secret, password de usuarios demo)
    se generan EN la instancia, en /etc/scoring/keycloak.env, y no se imprimen: leerlos con
    `terraform output comando_sesion` + `sudo cat /etc/scoring/keycloak.env`.

    Despues de este script, actualizar Caddy (instalar_caddy.ps1 -Email ...) para que el Caddyfile
    con /auth quede aplicado. NO prende la instancia (prender.ps1). Con ~2 GB de RAM la API y
    Keycloak no entran comodas: ver infra/README.md (instance_type t3.medium).

.PARAMETER DryRun
    Imprime cada comando AWS y los comandos SSM, sin ejecutar nada.
#>
[CmdletBinding()]
param(
    [Alias('Profile')][string]$PerfilAws = 'pfi',
    [string]$Region = 'us-east-2',
    [string]$Proyecto = 'pfi-ueba',
    [switch]$DryRun
)

. "$PSScriptRoot\_comun.ps1"

Escribir-Titulo 'Instalar Keycloak (IAM de la demo)'
if (Test-DryRun) { Escribir-Aviso 'Modo -DryRun: los comandos AWS solo se imprimen.' }

$rutas = @{
    'instalar_keycloak.sh'  = Join-Path $PSScriptRoot 'keycloak\instalar_keycloak.sh'
    'realm-ueba-demo.json'  = Join-Path (Split-Path $PSScriptRoot -Parent | Split-Path -Parent) 'iam_keycloak\realm-ueba-demo.json'
}
$archivos = @{}
foreach ($nombre in $rutas.Keys) {
    if (-not (Test-Path $rutas[$nombre])) { throw ('Falta ' + $rutas[$nombre]) }
    # LF siempre: bash no tolera CRLF aunque el checkout sea de Windows.
    $texto = [System.IO.File]::ReadAllText($rutas[$nombre]).Replace("`r`n", "`n")
    $archivos[$nombre] = [Convert]::ToBase64String((New-Object System.Text.UTF8Encoding($false)).GetBytes($texto))
}

$instancia = Get-InstanciaId
$estado = Get-EstadoInstancia -InstanciaId $instancia -EnSeco 'running'
if ($estado -ne 'running') {
    Escribir-Error ('La instancia esta "' + $estado + '", no "running". Corre .\prender.ps1 y vuelve a intentar.')
    exit 1
}
if (-not (Esperar-SsmOnline -InstanciaId $instancia -EsperaSegundos 120)) {
    Escribir-Error 'La instancia esta running pero no figura Online en SSM (docs/infra/runbook_demo.md).'
    exit 1
}

$hostSslip = Get-HostSslip $instancia
Escribir-Info ('Instancia: ' + $instancia + '   Host: ' + $hostSslip)

$comandos = @(
    ('echo ' + $archivos['realm-ueba-demo.json'] + ' | base64 -d > /tmp/realm-ueba-demo.json'),
    ('echo ' + $archivos['instalar_keycloak.sh'] + ' | base64 -d > /tmp/instalar_keycloak.sh'),
    ('bash /tmp/instalar_keycloak.sh ' + $hostSslip + ' /tmp/realm-ueba-demo.json; rc=$?; rm -f /tmp/instalar_keycloak.sh /tmp/realm-ueba-demo.json; exit $rc')
)

Escribir-Info 'Enviando instalar_keycloak.sh por SSM (la primera vez baja ~100 MB) ...'
$r = Invoke-SsmComando -InstanciaId $instancia -Comandos $comandos -Comentario 'pfi-ueba instalar_keycloak' -TimeoutEjecucionSeg 900 -EsperaMaximaSeg 1200

if (Test-DryRun) { Escribir-Aviso 'DryRun: no se ejecuto nada.'; exit 0 }

Write-Host ''
Write-Host '--- salida de la instancia (stdout) ---'
Write-Host $r.Salida
Write-Host '--- salida de la instancia (stderr) ---'
Write-Host $r.Error
Write-Host '---------------------------------------'

if ($r.Estado -eq 'Success') {
    Escribir-Ok ('Keycloak instalado. Siguiente: .\instalar_caddy.ps1 -Email <mail> y probar https://' + $hostSslip + '/auth/realms/ueba-demo/account')
}
else {
    Escribir-Error ('La instalacion termino con estado ' + $r.Estado + ' (codigo ' + $r.Codigo + ').')
    exit 1
}

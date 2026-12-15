<#
.SYNOPSIS
    Plan B: instala Caddy en la EC2 por SSM (HTTPS con certificado sslip.io, dashboard y proxy a /api).

.DESCRIPTION
    Manda caddy/instalar_caddy.sh y caddy/Caddyfile (embebidos en base64 en el comando SSM, sin
    S3 ni SSH) y muestra la salida completa. El script remoto es idempotente: si ya esta la
    version fijada de Caddy no la reinstala. Tambien deja la API escuchando solo en 127.0.0.1
    (drop-in de systemd). NO prende la instancia: tiene que estar running (prender.ps1).

    El host (<ip-con-guiones>.sslip.io) se calcula con la IP publica de la instancia.

.PARAMETER Email
    Mail para Let's Encrypt / ZeroSSL (avisos de vencimiento; el respaldo ZeroSSL lo necesita).
    Queda solo en /etc/caddy/pfi.env de la instancia, no en el repo.
.PARAMETER DryRun
    Imprime cada comando AWS y los comandos que se mandarian por SSM, sin ejecutar nada.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Email,
    [Alias('Profile')][string]$PerfilAws = 'pfi',
    [string]$Region = 'us-east-2',
    [string]$Proyecto = 'pfi-ueba',
    [switch]$DryRun
)

. "$PSScriptRoot\_comun.ps1"

Escribir-Titulo 'Instalar Caddy (plan B)'
if (Test-DryRun) { Escribir-Aviso 'Modo -DryRun: los comandos AWS solo se imprimen.' }

if ($Email -notmatch '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$') { throw ('Email invalido: "' + $Email + '".') }

$dirCaddy = Join-Path $PSScriptRoot 'caddy'
$archivos = @{}
foreach ($nombre in @('instalar_caddy.sh', 'Caddyfile')) {
    $ruta = Join-Path $dirCaddy $nombre
    if (-not (Test-Path $ruta)) { throw ('Falta ' + $ruta) }
    # LF siempre: bash no tolera CRLF aunque el checkout sea de Windows.
    $texto = [System.IO.File]::ReadAllText($ruta).Replace("`r`n", "`n")
    $archivos[$nombre] = [Convert]::ToBase64String((New-Object System.Text.UTF8Encoding($false)).GetBytes($texto))
}

$instancia = Get-InstanciaId
$estado = Get-EstadoInstancia -InstanciaId $instancia -EnSeco 'running'
if ($estado -ne 'running') {
    Escribir-Error ('La instancia esta "' + $estado + '", no "running". Este script no la prende: corre .\prender.ps1 y vuelve a intentar.')
    exit 1
}
if (-not (Esperar-SsmOnline -InstanciaId $instancia -EsperaSegundos 120)) {
    Escribir-Error 'La instancia esta running pero no figura Online en SSM (docs/infra/runbook_demo.md).'
    exit 1
}

$hostSslip = Get-HostSslip $instancia
Escribir-Info ('Instancia: ' + $instancia + '   Host: ' + $hostSslip)

$comandos = @(
    ('echo ' + $archivos['Caddyfile'] + ' | base64 -d > /tmp/Caddyfile.pfi'),
    ('echo ' + $archivos['instalar_caddy.sh'] + ' | base64 -d > /tmp/instalar_caddy.sh'),
    ('bash /tmp/instalar_caddy.sh ' + $hostSslip + ' ' + $Email + ' /tmp/Caddyfile.pfi; rc=$?; rm -f /tmp/instalar_caddy.sh /tmp/Caddyfile.pfi; exit $rc')
)

Escribir-Info 'Enviando instalar_caddy.sh por SSM ...'
$r = Invoke-SsmComando -InstanciaId $instancia -Comandos $comandos -Comentario 'pfi-ueba instalar_caddy' -TimeoutEjecucionSeg 600 -EsperaMaximaSeg 900

if (Test-DryRun) { Escribir-Aviso 'DryRun: no se ejecuto nada.'; exit 0 }

Write-Host ''
Write-Host '--- salida de la instancia (stdout) ---'
Write-Host $r.Salida
Write-Host '--- salida de la instancia (stderr) ---'
Write-Host $r.Error
Write-Host '---------------------------------------'

if ($r.Estado -eq 'Success') {
    Escribir-Ok ('Caddy instalado. Dashboard: https://' + $hostSslip + '   (el certificado se emite en el primer arranque: journalctl -u caddy)')
}
else {
    Escribir-Error ('La instalacion termino con estado ' + $r.Estado + ' (codigo ' + $r.Codigo + ').')
    exit 1
}

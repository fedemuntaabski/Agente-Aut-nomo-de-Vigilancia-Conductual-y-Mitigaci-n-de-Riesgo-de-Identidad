<#
.SYNOPSIS
    Comprueba por SSM que el bootstrap de user_data termino bien (para el primer apply).

.DESCRIPTION
    Confirma /etc/scoring/.bootstrap-ok, python3.11, que exista el usuario scoring y que la
    unit scoring-api este enabled. Si SSM no ve la instancia, lo reporta como probable bloqueo
    del SCP y remite al plan de contingencia de docs/infra/runbook_demo.md.

.PARAMETER EsperaSsmMin
    Minutos que espera a que la instancia figure Online en SSM (default 5).
.PARAMETER DryRun
    Imprime cada comando AWS sin ejecutarlo.
#>
[CmdletBinding()]
param(
    [Alias('Profile')][string]$PerfilAws = 'pfi',
    [string]$Region = 'us-east-2',
    [string]$Proyecto = 'pfi-ueba',
    [int]$EsperaSsmMin = 5,
    [switch]$DryRun
)

. "$PSScriptRoot\_comun.ps1"

Escribir-Titulo 'Verificar el bootstrap de la instancia'
if (Test-DryRun) { Escribir-Aviso 'Modo -DryRun: los comandos AWS solo se imprimen.' }

$instancia = Get-InstanciaId
Escribir-Info ('Instancia: ' + $instancia)

$estado = Get-EstadoInstancia -InstanciaId $instancia -EnSeco 'running'
if ($estado -ne 'running') {
    Escribir-Error ('La instancia esta "' + $estado + '". Para el primer apply, aplica con -var instancia_encendida=true (o corre prender.ps1) y volve a intentar.')
    exit 1
}

if (-not (Esperar-SsmOnline -InstanciaId $instancia -EsperaSegundos ($EsperaSsmMin * 60))) {
    Escribir-Error 'La instancia esta running pero SSM no la ve (no figura Online).'
    Escribir-Info 'Causa probable: el SCP de la Organization bloquea SSM o AmazonSSMManagedInstanceCore no se pudo adjuntar al rol.'
    Escribir-Info 'Sin SSM ni SSH no hay forma de administrarla: segui el "Plan de contingencia si SSM no ve la instancia" de docs/infra/runbook_demo.md.'
    exit 1
}
if (Test-DryRun) { Escribir-Info '(DryRun) se asume SSM Online.' } else { Escribir-Ok 'SSM: Online.' }

$comandos = @(
    'if [ -f /etc/scoring/.bootstrap-ok ]; then echo "bootstrap-ok: SI"; else echo "bootstrap-ok: NO"; fi',
    'if python3.11 --version >/dev/null 2>&1; then echo "python3.11: $(python3.11 --version 2>&1)"; else echo "python3.11: NO"; fi',
    'if id scoring >/dev/null 2>&1; then echo "usuario-scoring: SI"; else echo "usuario-scoring: NO"; fi',
    'echo "unit-scoring-api: $(systemctl is-enabled scoring-api 2>&1 || true)"'
)
$r = Invoke-SsmComando -InstanciaId $instancia -Comandos $comandos -Comentario 'pfi-ueba verificar_bootstrap' -TimeoutEjecucionSeg 120 -EsperaMaximaSeg 300

if (Test-DryRun) { Escribir-Aviso 'DryRun: no se ejecuto nada.'; exit 0 }

Write-Host ''
Write-Host $r.Salida
if ($r.Estado -ne 'Success') {
    Escribir-Error ('El comando de verificacion termino con estado ' + $r.Estado + '.')
    if ($r.Error.Trim() -ne '') { Write-Host $r.Error }
    exit 1
}

$fallas = @()
if ($r.Salida -notmatch 'bootstrap-ok: SI') { $fallas += '/etc/scoring/.bootstrap-ok no existe (el bootstrap se corto: reejecutarlo o recrear la instancia)' }
if ($r.Salida -notmatch 'python3\.11: Python') { $fallas += 'python3.11 no esta instalado' }
if ($r.Salida -notmatch 'usuario-scoring: SI') { $fallas += 'no existe el usuario scoring' }
if ($r.Salida -notmatch 'unit-scoring-api: enabled') { $fallas += 'la unit scoring-api no esta enabled' }

if ($fallas.Count -eq 0) {
    Escribir-Ok 'Bootstrap completo: listo para empaquetar y desplegar la API.'
}
else {
    foreach ($f in $fallas) { Escribir-Error $f }
    exit 1
}

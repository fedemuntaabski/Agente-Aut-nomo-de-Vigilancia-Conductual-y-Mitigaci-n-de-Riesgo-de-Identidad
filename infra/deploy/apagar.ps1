<#
.SYNOPSIS
    Apaga la instancia de la API y confirma que quedo stopped.

.DESCRIPTION
    stop-instances, espera stopped y lee el estado otra vez para confirmarlo. La Elastic IP y el
    volumen EBS siguen cobrando aunque la instancia este apagada (~USD 6/mes).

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

Escribir-Titulo 'Apagar la instancia'
if (Test-DryRun) { Escribir-Aviso 'Modo -DryRun: los comandos AWS solo se imprimen.' }

$instancia = Get-InstanciaId
Escribir-Info ('Instancia: ' + $instancia)

$estado = Get-EstadoInstancia -InstanciaId $instancia -EnSeco 'running'
if ($estado -eq 'stopped') {
    Escribir-Aviso 'La instancia ya estaba stopped.'
}
else {
    if ($estado -eq 'pending') {
        # stop-instances falla con IncorrectInstanceState mientras arranca.
        Escribir-Aviso 'La instancia se esta iniciando (pending): se espera a que quede running antes de apagarla.'
        Invoke-Aws -Argumentos @('ec2', 'wait', 'instance-running', '--instance-ids', $instancia) | Out-Null
    }
    Invoke-Aws -Argumentos @('ec2', 'stop-instances', '--instance-ids', $instancia) | Out-Null
    Invoke-Aws -Argumentos @('ec2', 'wait', 'instance-stopped', '--instance-ids', $instancia) | Out-Null
}

# Confirmacion: se relee el estado, no se da por hecho.
$final = Get-EstadoInstancia -InstanciaId $instancia -EnSeco 'stopped'
if (Test-DryRun) {
    Escribir-Info '(DryRun) no se confirma el estado: nada se ejecuto.'
}
elseif ($final -eq 'stopped') {
    Escribir-Ok 'Confirmado: la instancia esta stopped.'
}
else {
    Escribir-Error ('La instancia figura "' + $final + '", NO "stopped". Sigue cobrando: revisala en la consola.')
    exit 1
}

Write-Host ''
Escribir-Aviso 'Con la instancia apagada siguen cobrando la Elastic IP y el volumen EBS (~USD 6/mes en total).'

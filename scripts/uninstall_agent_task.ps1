<#
Elimina la Tarea Programada registrada por install_agent_task.ps1 y su
wrapper .cmd.
#>
$ErrorActionPreference = "Stop"
schtasks /delete /tn "PFI-AgentePEP" /f
if ($LASTEXITCODE -ne 0) {
    throw "schtasks /delete fallo (exit code $LASTEXITCODE)"
}

$wrapperPath = Join-Path $PSScriptRoot "run_agent_task.cmd"
Remove-Item -Path $wrapperPath -ErrorAction SilentlyContinue

Write-Host "Tarea 'PFI-AgentePEP' eliminada."

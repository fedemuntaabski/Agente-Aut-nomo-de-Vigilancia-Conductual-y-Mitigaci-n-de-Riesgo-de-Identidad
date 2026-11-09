<#
.SYNOPSIS
    Reversion en vivo: `python -m agent.main --revert` sobre "Sueldos 2026" y comprobacion de que la carpeta vuelve
    a estar disponible y sin pais simulado. Idempotente (sin denegacion vigente no hace nada).

.DESCRIPTION
    Es la accion real del PEP (restaura la ACL guardada con icacls /save). No usa la API ni toca el score: el
    nivel de Lucia sigue en critico hasta el reset de la toma (demo\reset_toma.ps1), como en un caso real
    donde el analista revisa antes de limpiar.
#>
[CmdletBinding()]
param()

. "$PSScriptRoot\_demo.ps1"
Escribir-Titulo 'Reversion: python -m agent.main --revert'
$env:AGENT_DEMO_ROOT = $script:DemoRoot
Push-Location (Get-RaizRepo)
try {
    # python-dotenv avisa por cada linea del .env local que no entiende (separadores): ruido, se filtra.
    $ErrorActionPreference = 'Continue'
    & $script:Python -m agent.main --revert --protected-path $script:CarpetaSueldos 2>&1 |
        ForEach-Object { [string]$_ } | Where-Object { $_ -notmatch 'Python-dotenv|^\s*$|NativeCommandError|CategoryInfo|^\+|En l.nea|At line' } |
        ForEach-Object { Write-Host ('    ' + $_) }
    $codigo = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
}
finally { Pop-Location }

$ok = $true
try {
    $n = @(Get-ChildItem -LiteralPath $script:CarpetaSueldos -ErrorAction Stop).Count
    Escribir-Ok ('"Sueldos 2026" disponible otra vez (' + $n + ' archivos visibles)')
}
catch { Escribir-Error ('"Sueldos 2026" sigue sin acceso: ' + $_.Exception.Message); $ok = $false }
foreach ($f in @('country_override.txt', 'islocalip_override.txt')) {
    if (Test-Path -LiteralPath (Join-Path $script:DemoRoot $f)) { Escribir-Error ('Quedo ' + $f); $ok = $false }
}
if ($codigo -ne 0) { Escribir-Error ('agent.main --revert salio con ' + $codigo); $ok = $false }
if (-not $ok) { exit 1 }
Escribir-Ok 'El equipo quedo como estaba (ACL restaurada, sin pais simulado).'

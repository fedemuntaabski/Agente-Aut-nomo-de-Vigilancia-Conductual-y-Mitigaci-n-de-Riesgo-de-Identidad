# Prueba manual (Windows) de la reversion precisa de ACL del agente (E75, obj. 4).
#
# Verifica que `agent.main --revert` restaure la ACL desde acl_backup.txt
# (icacls /restore) y que una denegacion PREVIA del usuario, anterior al
# agente, siga en pie despues de revertir (con /remove:d se perderia).
#
# Uso, desde la raiz del repo, con el venv del agente activo:
#     powershell -NoProfile -ExecutionPolicy Bypass -File scripts\prueba_manual_revert_acl.ps1
# o copiar y pegar el contenido en una consola PowerShell abierta en la raiz.
#
# Solo toca $env:TEMP\pfi_revert_prueba (nada del sistema) y lo borra al final.

$root = Join-Path $env:TEMP "pfi_revert_prueba"
$carpeta = Join-Path $root "confidencial"
$previo = Join-Path $carpeta "previo.txt"
$backup = Join-Path $root "acl_backup.txt"
$usuario = "$env:USERDOMAIN\$env:USERNAME"
$resultados = @()

Write-Host "== 1. Preparar $root"
if (Test-Path $root) {
    icacls $root /remove:d $usuario /T /C | Out-Null
    Remove-Item $root -Recurse -Force
}
New-Item -ItemType Directory -Path $carpeta -Force | Out-Null
Set-Content -Path $previo -Value "denegacion previa"
Set-Content -Path (Join-Path $carpeta "otro.txt") -Value "otro"

Write-Host "== 2. Denegacion previa propia: (W) sobre previo.txt para $usuario"
icacls $previo /deny "$($usuario):(W)"
Write-Host "ACL de previo.txt ANTES del agente:"
icacls $previo

Write-Host "== 3. Enforcement denegar_carpeta de demo (sin API)"
$env:AGENT_DEMO_ROOT = $root
$codigo = @'
import os
from pathlib import Path
from agent.enforcement import Enforcer, EnforcementPolicy
r = Path(os.environ['AGENT_DEMO_ROOT'])
p = EnforcementPolicy(process_markers=('marcador_inexistente_prueba_revert',),
                      protected_path=r / 'confidencial',
                      acl_backup_path=r / 'acl_backup.txt',
                      suspended_state_path=r / 'suspended.json')
e = Enforcer(p)
print('acciones:', e.apply(None, 'denegar_carpeta'))
print('ultimos_fallos:', e.ultimos_fallos)
'@
python -c $codigo
Write-Host "Backup creado: $(Test-Path $backup)"
try {
    Get-ChildItem $carpeta -ErrorAction Stop | Out-Null
    Write-Host "FAIL: la carpeta sigue accesible, la denegacion no se aplico"
    $resultados += $false
} catch {
    Write-Host "PASS: acceso denegado a $carpeta"
    $resultados += $true
}

Write-Host "== 4. Revertir con el agente"
python -m agent.main --revert --protected-path $carpeta
$exit = $LASTEXITCODE
Write-Host "exit code de --revert: $exit (esperado 0; en el log: 'ACL restaurada desde acl_backup.txt', sin 'respaldo /remove:d')"
$resultados += ($exit -eq 0)

Write-Host "== 5. Verificar"
$acl = (icacls $previo) -join "`n"
Write-Host "ACL de previo.txt DESPUES de revertir:"
Write-Host $acl
if ($acl -match "DENY" -and $acl -match "\(W\)") {
    Write-Host "PASS: la denegacion previa (W) sigue en previo.txt"
    $resultados += $true
} else {
    Write-Host "FAIL: la denegacion previa (W) se perdio"
    $resultados += $false
}
try {
    Get-ChildItem $carpeta -ErrorAction Stop | Out-Null
    Write-Host "PASS: acceso a $carpeta restaurado"
    $resultados += $true
} catch {
    Write-Host "FAIL: la carpeta sigue denegada"
    $resultados += $false
}
if (Test-Path $backup) {
    Write-Host "FAIL: acl_backup.txt sigue existiendo (solo se borra si /restore salio bien)"
    $resultados += $false
} else {
    Write-Host "PASS: acl_backup.txt borrado tras el /restore exitoso"
    $resultados += $true
}

Write-Host "== 6. Limpieza"
icacls $root /remove:d $usuario /T /C | Out-Null
Remove-Item $root -Recurse -Force
Remove-Item Env:\AGENT_DEMO_ROOT

if ($resultados -contains $false) {
    Write-Host "RESULTADO: FAIL"
} else {
    Write-Host "RESULTADO: PASS ($($resultados.Count) chequeos)"
}

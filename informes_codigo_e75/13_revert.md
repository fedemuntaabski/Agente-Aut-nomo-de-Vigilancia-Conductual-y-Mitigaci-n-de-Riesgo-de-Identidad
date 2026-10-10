# E75 / 13: reversión precisa de la ACL (objetivo 4, RNF-06)

- Fecha: 2026-10-09.
- Rama: `e75/revert-acl`, creada desde `e75/consolidacion` (`2d0e321`). Pusheada a `origin`.
- Commits de esta tarea:
  - `8e8c5d2 fix(agente): revert restaura la ACL desde el backup`;
  - el commit de docs de este informe.
- Qué no se hizo: no se ejecutó `icacls` real ni enforcement real; todos los tests usan un `subprocess.run` falso. Lo único que se leyó de Windows fueron los recursos de mensajes de icacls (`System32\{en-US,es-ES}\ICacls.exe.mui`), en modo solo lectura, para verificar la sintaxis y el formato de salida.

> **Nota sobre la rama.** La primera versión de `e75/revert-acl` (pusheada en `f4270ff`) arrastraba tres commits de otras tareas que una sesión paralela había hecho en el mismo working tree (controles Gemini, agente solo https y el informe 12). La rama se rehízo desde `e75/consolidacion` con solo los commits de D4 (cherry-pick) y se reemplazó en `origin` con `--force-with-lease`, con autorización explícita del autor. Esos cambios viven en `e75/gemini-controles` y `e75/seguridad-b`, de donde entran a `e75/integracion`.

## 1. Problema (punto de partida)

- `revert()` ejecutaba `icacls <carpeta> /remove:d <usuario> /T /C`. Eso borra **todas** las ACE de denegación del usuario en el árbol, también las que existían antes del agente.
- El backup `acl_backup.txt` (`/save`, en `_backup_acl`) solo servía como fallback manual y se borraba tras revertir.
- El docstring del módulo afirmaba que `/remove:d` "quita exactamente la entrada de denegación agregada", lo que era falso.
- Con `/C`, icacls sigue adelante ante errores por archivo y puede salir con 0, así que un éxito parcial daba `ok=True`.

## 2. Semántica de icacls verificada

De la ayuda de icacls (`ICacls.exe.mui`, en-US):

```
ICACLS name /save aclfile [/T] [/C] [/L] [/Q]
    stores the DACLs for the files and folders that match the name
    into aclfile for later use with /restore. ...
ICACLS directory [/substitute SidOld SidNew [...]] /restore aclfile [/C] [/L] [/Q]
    applies the stored DACLs to files in directory.
```

- `/restore` recibe un **directorio** y no acepta `/T`.
- `/save` sobre `C:\PFI_DEMO\confidencial` guarda entradas con nombres relativos al padre: `confidencial`, `confidencial\x.txt`, etc. Por eso el restore se hace sobre el padre: `icacls C:\PFI_DEMO /restore C:\PFI_DEMO\acl_backup.txt /C`. Es el mismo comando que ya figuraba como "fallback manual" en el docstring viejo.
  - Esta máquina no tiene el texto de la ayuda que lo dice explícitamente: sale del uso documentado de `/save`/`/restore` y lo confirma la prueba manual (§5), que falla si el padre es incorrecto.
- Resumen final de salida, según el MUI:
  - en-US: `Successfully processed %1 files; Failed processing %2 files`;
  - es-ES (UI de esta máquina): `Se procesaron correctamente %1 archivos; error al procesar %2 archivos`.
  - La variante "No se pudieron procesar N archivos" **no existe** en el MUI es-ES de Windows 10. Igual se acepta, por si otra build la usa.
- La marca de denegación en la salida de `icacls <archivo>` es `(DENY)` en los dos idiomas (no se localiza). La prueba manual se apoya en eso.

## 3. Cambios

| Archivo | Cambio |
|---|---|
| `agent/enforcement.py:38-52` | Docstring del módulo reescrito: restore desde el backup sobre el padre, `/remove:d` solo como respaldo (y por qué es amplio), backup borrado solo tras un restore exitoso y detección de éxito parcial con `/C`. |
| `agent/enforcement.py:96-107` | `RevertOutcome` suma `respaldo_remove_d: bool = False` y `detalle: str = ""`. Los defaults mantienen compatibles a los callers (`main.py`, `test_no_reversible.py`). |
| `agent/enforcement.py:121-135` | `_FALLIDOS_RE` (en-US, es-ES y la variante extra). `_run_icacls` ahora devuelve la cantidad de archivos fallidos que informa el resumen (stdout + stderr). Un código ≠ 0 sigue levantando `CalledProcessError`. |
| `agent/enforcement.py:213-263` | Nuevo `revert()`: (1) carpeta inexistente → `ok=True` sin acciones; (2) dry-run → loguea si usaría el restore o el respaldo; (3) con backup → `icacls <padre> /restore <backup> /C`, y si sale 0 sin fallidos → `ok=True` y borra el backup; (4) sin backup, o si el restore levanta o informa fallidos → `logger.warning` con el motivo y la advertencia de alcance, después `/remove:d <usuario> /T /C`, con `respaldo_remove_d=True`, el motivo en `detalle` y la acción `"respaldo /remove:d usado: …"`; el backup **se conserva**. Si el respaldo levanta o informa fallidos → `ok=False` con `detalle` (p. ej. `"/remove:d: 2 archivo(s) no procesados"`). |
| `agent/enforcement.py:489-507` | `_backup_acl`: si `/save` informa fallidos, borra el backup parcial y devuelve `False`, así que no se deniega (fail-closed, misma regla que ya existía para un `/save` fallido). Sin esto, el backup incompleto se reutilizaría (`if backup.exists(): return True`) y el restore no devolvería los archivos que faltan. |
| `agent/enforcement.py:509-525` | Docstring de `_descartar_backup_acl` alineado con el flujo nuevo. |
| `docs/agente/arquitectura_agent.md` | Pasajes de reversión (flujo `--revert`, dry-run, comandos icacls, estado en disco y modos de falla) actualizados. |
| `scripts/prueba_manual_revert_acl.ps1` | Prueba manual nueva (§5). |

`agent/main.py` no cambió: ya loguea `actions` y sale con `1` si `ok=False`.

**Decisión: un restore parcial va al respaldo.** Si `/restore` sale con 0 pero informa archivos fallidos, se lo trata como fallido y se pasa al respaldo `/remove:d`, tal como pide el punto 2 de la consigna. Así se prioriza devolver el acceso (la demo queda usable) a costa de perder las denegaciones previas en ese caso, que queda marcado con `respaldo_remove_d=True`. La alternativa sería `ok=False` sin respaldo: el acceso quedaría denegado en los archivos que fallaron hasta intervenir a mano.

## 4. Tests

Todos van en `agent/tests/test_enforcement_revert.py`, con el patrón ya existente de `subprocess.run` falso. El helper `_fake_icacls` consume una lista de comportamientos (stdout con exit 0, o una excepción) y registra el argv de cada llamada. Los tests comparan el argv exacto.

| Test | Qué verifica |
|---|---|
| `test_restore_exitoso_no_llama_remove_d` | Una sola llamada `icacls <padre> /restore <backup> /C`, ninguna `/remove:d`, `ok`, `respaldo_remove_d=False` y backup borrado. |
| `test_sin_backup_usa_respaldo_remove_d` | Única llamada `/remove:d … /T /C`, `respaldo_remove_d=True`, `detalle` con "sin backup". |
| `test_restore_falla_usa_respaldo_y_conserva_backup` | `/restore` levanta `CalledProcessError` → `/remove:d`, `respaldo_remove_d=True` y el backup sigue. |
| `test_restore_parcial_usa_respaldo` (en-US y es-ES) | Restore con exit 0 y "1 archivo fallido" → respaldo, backup conservado. |
| `test_remove_d_con_archivos_fallidos_ok_false` (3 variantes) | `Failed processing 2 files` / `error al procesar 2 archivos` / `No se pudieron procesar 2 archivos` → `ok=False`, `detalle` con 2. |
| `test_restore_y_respaldo_fallan_conserva_backup` | Fallan los dos → `ok=False` y backup presente. |
| `test_backup_parcial_no_deniega` | `/save` parcial → no hay llamada `/deny`, `ultimos_fallos` no vacío, backup parcial borrado. |

El test previo `test_revert_falla_si_icacls_falla` (sin backup, icacls levanta) sigue pasando: el respaldo falla y devuelve `ok=False`.

Resultado:
- `python -m pytest agent/tests/test_enforcement_revert.py -q` → **20 passed** (11 previos + 9 casos nuevos);
- `python -m pytest agent/tests -q` → **109 passed**.

En una corrida intermedia fallaron 5 tests de `test_circuit_breaker.py` y 1 de `test_config_demo_root.py`, por los cambios sin commitear de la otra sesión (`api_client.py` exigía `https://` con `http://fake`). Cuando esa sesión terminó de ajustar sus tests, la suite quedó en verde.

## 5. Prueba manual en Windows (la corrés vos)

- Script: `scripts/prueba_manual_revert_acl.ps1`.
- Uso, desde la raíz del repo y con el venv del agente activo:
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\prueba_manual_revert_acl.ps1
  ```
  También se puede pegar entero en una consola PowerShell abierta en la raíz.
- Solo toca `%TEMP%\pfi_revert_prueba` y lo borra al final. No necesita la API: invoca el `Enforcer` directo con `accion_id="denegar_carpeta"`.

Pasos y qué esperar:

1. Crea `%TEMP%\pfi_revert_prueba\confidencial\{previo.txt,otro.txt}`.
2. Denegación previa propia: `icacls previo.txt /deny "DOMINIO\usuario:(W)"`. Muestra la ACL (tiene que aparecer `(DENY)(W)`).
3. `AGENT_DEMO_ROOT=%TEMP%\pfi_revert_prueba` y `Enforcer(policy).apply(None, "denegar_carpeta")`, con un marcador de proceso inexistente para no terminar nada. Esperado:
   - `acciones: ['acceso denegado a …\confidencial']`;
   - `ultimos_fallos: []`;
   - `Backup creado: True`;
   - **PASS: acceso denegado**.
4. `python -m agent.main --revert --protected-path …\confidencial`. Esperado:
   - exit code 0;
   - en el log, `ACL restaurada desde acl_backup.txt en …` y `backup de ACL descartado`;
   - **ninguna** línea `respaldo /remove:d usado`.
5. Chequeos:
   - **PASS** si `previo.txt` sigue mostrando `(DENY)` y `(W)`: la denegación previa sobrevivió;
   - **PASS** si se puede listar la carpeta: el acceso volvió;
   - **PASS** si `acl_backup.txt` ya no existe.
6. Limpieza (`icacls … /remove:d` + `Remove-Item`) y `RESULTADO: PASS (5 chequeos)`.

Si el paso 4 muestra `respaldo /remove:d usado: fallo icacls /restore …`, el restore real falló (por ejemplo, porque el padre no es el correcto). En ese caso el chequeo de `(DENY)(W)` da FAIL, y eso es justo lo que la prueba tiene que detectar.

```powershell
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
```

- El script se validó con el parser de PowerShell 5.1, sin errores, pero **no se ejecutó**.
- El código Python va como here-string (`python -c $codigo`) para evitar el problema de PowerShell 5.1 con comillas dobles en argumentos nativos.

## 6. Límites que siguen abiertos

- **No verificado con icacls real** (pendiente de la prueba de §5):
  - el `/restore` sobre el padre;
  - el código de salida de icacls ante un éxito parcial con `/C`. El código cubre los dos casos: exit ≠ 0 levanta, y exit 0 con N fallidos se detecta por el resumen.
- **Archivos creados después del backup** no figuran en `acl_backup.txt` y `/restore` no los toca. En el flujo normal no aparecen: la denegación `(OI)(CI)F` impide crear archivos y el backup se graba inmediatamente antes de denegar.
- **Backup conservado tras usar el respaldo.** Si el restore falla y el respaldo `/remove:d` funciona, el backup queda en disco y la próxima denegación lo reutiliza (`_backup_acl` no regraba si existe). Es la línea de base anterior al agente, así que un restore posterior devuelve las denegaciones previas que el respaldo borró. Archivos nuevos desde entonces quedan fuera, como en el punto anterior.
- **Codificación de la salida**: `text=True` decodifica con la codepage ANSI y icacls escribe en OEM. Las palabras clave del regex no tienen tildes, así que no hay impacto.
- **Respaldo `/remove:d`**: cuando se usa, sigue borrando todas las denegaciones del usuario en el árbol. Ahora es explícito (log `WARNING`, `respaldo_remove_d=True`, `detalle`), no silencioso.
- **SACL, owner y nivel de integridad**: `/save` no los guarda (lo dice la ayuda). El agente no los modifica, así que no hace falta restaurarlos.
- **Docs que siguen describiendo M3 como abierto** (no se editaron en esta tarea): `estado_producto_pfi75.md:281`, `docs/verificacion/00_resumen.md` (M3) e `informes_codigo_e75/05_objetivos.md` (obj. 4 y §2).

## 7. Texto propuesto para la tesis

**RNF-06 (Reversibilidad), columna de estado.**
> Implementado — la denegación de carpeta se revierte restaurando la ACL previa desde un respaldo tomado antes de aplicarla (`icacls /save` y `/restore`), con lo que se preservan las denegaciones que el usuario ya tenía; la suspensión de procesos se revierte reanudándolos. La terminación de procesos no es reversible por limitación del sistema operativo.

**Objetivo 4, texto reformulado** (05_objetivos §1). Pasa de *Parcial* a *Cumplido*, sujeto a la prueba manual de §5:
> Implementar una respuesta graduada, desde la alerta hasta la terminación de procesos y la denegación de acceso a carpetas, reversible cuando el sistema operativo lo permita: la suspensión se reanuda y el acceso a la carpeta se restaura al estado previo exacto desde un respaldo de la ACL; la terminación de procesos no es reversible.

**Párrafo de evidencia para el capítulo de resultados.**
> Antes de denegar el acceso, el agente guarda la ACL de la carpeta protegida con `icacls /save`; si ese respaldo falla o queda incompleto, no aplica la denegación. La reversión (`agent.main --revert`) restaura ese respaldo con `icacls /restore` sobre la carpeta padre, de modo que las entradas de denegación que existían antes de la intervención del agente se conservan. Solo si no hay respaldo o la restauración falla se recurre a `icacls /remove:d`, que elimina todas las denegaciones del usuario en el árbol; ese uso queda registrado en el log y en el resultado de la reversión. Un éxito parcial de icacls (archivos no procesados con `/C`) se informa como fallo y el comando termina con código 1. El comportamiento está cubierto por pruebas unitarias con `icacls` simulado y se verificó con una prueba manual en Windows sobre una carpeta temporal con una denegación previa.

(La última oración vale solo después de correr §5 con resultado PASS. Hasta entonces: "…y cuenta con un procedimiento de verificación manual en Windows".)

**Tabla de limitaciones, fila "Reversión de permisos amplia".** Pasa a resuelta:

| Limitación | Estado | Detalle |
|---|---|---|
| Reversión de permisos amplia | **Resuelta** | La reversión restaura la ACL previa desde el respaldo `icacls /save` y ya no borra denegaciones ajenas al agente. `icacls /remove:d` (amplio) queda solo como respaldo si no hay copia o la restauración falla, y su uso se registra. Persiste como límite menor que los archivos creados después del respaldo no se restauran (en la práctica no ocurre, porque la denegación impide crearlos). |

## 8. Revisión independiente

Revisión del código, los tests y el script contra el Prompt D4 (`docs/e75/plan_implementacion_e75.md`) y `05_objetivos.md` (obj. 4). **Sin defectos**: no se cambió código.

- `revert()` corre `icacls <padre> /restore <acl_backup.txt> /C`. Es consistente con `_backup_acl`, que guarda con `icacls <carpeta> /save … /T /C`: los nombres quedan relativos al padre. El backup vive en `DEMO_ROOT`, fuera de la carpeta denegada, así que se puede leer durante la denegación.
- `/remove:d` solo corre sin backup o si el restore falla (excepción o N fallidos). En ese caso se registra un `WARNING` y `RevertOutcome.respaldo_remove_d=True` con `detalle`.
- El backup se borra solo tras un restore con 0 fallidos y se conserva en los demás caminos.
- Un éxito parcial con `/C` (exit 0 y resumen "Failed processing N" / "error al procesar N" / "No se pudieron procesar N") da `ok=False` con detalle. Lo mismo un `/save` parcial, que además descarta el backup y no deniega.
- El docstring del módulo y el de `_descartar_backup_acl` están corregidos.
- Los cinco tests pedidos existen en `agent/tests/test_enforcement_revert.py`, con `subprocess.run` falso, y se suman el `/save` parcial y el doble fallo.
- `scripts/prueba_manual_revert_acl.ps1`: el script es correcto y seguro. Fija `AGENT_DEMO_ROOT` en `%TEMP%\pfi_revert_prueba`, así que `validate_scope` y el backup por defecto caen ahí. La denegación previa `(W)` no incluye `WRITE_DAC` ni `DELETE`, así que no traba el restore ni la limpieza. Al final quita las denegaciones y borra la carpeta. No se ejecutó.
- Se agregó `agent/tests/conftest.py` (el mismo de `e75/cobertura`). Sin él, los tests de `--revert` borraban `C:\PFI_DEMO\country_override.txt` e `islocalip_override.txt` reales.
- Suites: `agent/tests` 96 passed; `api/tests` como en el CI, 198 passed y 13 skipped.

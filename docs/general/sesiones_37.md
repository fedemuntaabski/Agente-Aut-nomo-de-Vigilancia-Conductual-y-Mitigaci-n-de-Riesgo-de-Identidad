# Sesión 37 — Escena 5 falso bloqueo + Escena 2 crítico inesperado + reporte con argv

Contexto: dos bugs reportados tras correr las 6 escenas con el sistema de
reportes de auditoría de sesión 36, más una mejora al reporte. Los 3 puntos
se investigaron primero con agentes de exploración en paralelo y después se
validaron en vivo contra API + Redis + agente reales — dos hallazgos
terminaron siendo distintos de la hipótesis inicial una vez probados contra
el sistema real, no solo leyendo código.

## 1. Escena 5 — causa real: 2 bugs de matching en el preflight, no procesos huérfanos

La hipótesis inicial (proceso huérfano de una sesión anterior, como en
[[orphan-agent-segundo-agente-confirmado-sesion37]]) se descartó en vivo:
el entorno estaba limpio (`Get-CimInstance Win32_Process` sin sobrantes) y
el bloqueo igual reproducía. La causa real fueron dos bugs de matching en
`_marker_en_cmdline()`/`marcador_en_uso()` (`scripts/caso_conexion_red.py`),
ninguno relacionado con `_es_proceso_agente()` (ese fix de sesión 26 seguía
intacto, confirmado por `git log -p` — un único commit tocó el archivo
desde entonces y nunca esa función).

**Bug A — substring crudo sobre cmdline completo.** El chequeo original
matcheaba `marker in cmdline` sobre el cmdline completo de *cualquier*
proceso del sistema. Reproducido en vivo: un proceso de diagnóstico
`python -c "..."` con el string `'caso_conexion_red.py'` en el *cuerpo* de
su propio código (no ejecutando nada relacionado) matcheaba igual.
Fix: `_marker_en_cmdline` ahora exige que el marker sea el nombre de
archivo exacto de algún argumento (`Path(token).name == marker`), no
cualquier substring de un argumento más largo.

**Bug B — el propio proceso se ve a sí mismo como "otro proceso".**
`.venv/Scripts/python.exe` en Windows es un stub "venvlauncher" (274 KB
vs. 103 KB del intérprete real en `AppData\...\Python311\python.exe`,
`pyvenv.cfg` confirma `home=`) que **siempre** lanza como hijo el
intérprete real con el mismo argv — cada corrida de cualquier script vía
`.venv/Scripts/python.exe` existe como 2 PIDs, no 1. El self-exclusion
original (`proc.pid == propio_pid`) solo excluye el PID exacto que corre el
chequeo, no a su propio lanzador/hijo — así que cada corrida se
autobloqueaba viendo a su propio par launcher/child como "otro proceso"
con el marcador. Confirmado también con un segundo caso real: un wrapper
de lanzamiento (`timeout.exe`, usado en el diagnóstico) es ancestro del
proceso real y también trae el nombre del script en su cmdline.
Fix: nueva `_pids_arbol_propio()` que excluye el PID propio **más todos
sus ancestros y descendientes** (`psutil.Process.parents()` +
`children(recursive=True)`), no solo el PID exacto.

**Evidencia de fix funcionando**: corrida real completa de Escena 5 (sin
VPN) contra API + Redis + agente reales, preflight pasa limpio
(`marcador libre, 25 puertos libres`), 0 anomalías —
`docs/general/reportes/5_caso_conexion_red_20260817_145518.md`.

## 2. Escena 2 — causa real: sin reset de uid entre corridas, no `--ciclos`

Hipótesis inicial (manual con `--ciclos` subido de 10 a 15, sin commitear,
más allá de lo validado en sesión 32) resultó **incompleta**: corriendo el
comando exacto validado (`--ciclos 10 --vpn-desde-ciclo 4`) contra el uid
`demo-pfi` tal como estaba en Redis en ese momento, llegó a `critico`
igual, en el primer dato observado (mismo timestamp que el inicio de la
corrida) — score 90.9, `n_distinct_countries` con z-score 10.29. Esa
señal tan alta desde el primer instante solo se explica por estado
heredado, no por algo generado en esos 10 ciclos.

Causa real: `scripts/demo_exfil.py` **no tiene ningún mecanismo de reset
de uid** (a diferencia de `caso_conexion_red.py`/`caso_bajo_riesgo.py`, que
sí resetean por default). El uid `demo-pfi` arrastraba estado de la
corrida original del autor (la que generó
`2_demo_exfil_20260817_135016.md`, con `--ciclos` desconocido) y de
corridas de prueba posteriores en la misma sesión, todas apilando
`n_distinct_countries` sin reset entre medio.

**Prueba decisiva**: `POST /usuarios/demo-pfi/reset` + reproducir el mismo
comando validado desde estado limpio → secuencia `medio(59.9)` →
`bajo(19.0)` → `medio(50.7)`, nunca crítico
(`docs/general/reportes/2_demo_exfil_20260817_145916.md`). El manual
revertido a `--ciclos 10` (estaba en 15 sin commitear, ver más abajo) no
fue la variable decisiva, aunque sí quedó revertido por las dudas.

**Fix**: portado el mismo patrón de `caso_conexion_red.py` a
`scripts/demo_exfil.py` — flag `--reset`/`--no-reset` (default `True`),
función `resetear_uid()`, llamada al arranque de `main()`, verificada en
la sección "Limpieza" del reporte vía
`demo_narracion.verificar_reset_uid()`. Confirmado con una tercera corrida
confiando solo en el default (sin resetear a mano por curl):
`uid=demo-pfi reseteado (estado limpio en Redis)` +
`reset uid: ... verificado OK` en
`docs/general/reportes/2_demo_exfil_20260817_150210.md`, secuencia
`bajo(35.5)` → `medio(48.0)`, otra vez sin crítico.

`docs/general/manual_grabacion_6_escenas.md`: revertido `--ciclos 15` a
`--ciclos 10` en el comando de Escena 2 (línea 232), quedó consistente con
sesión 32. El default `--vpn-desde-ciclo` de `demo_exfil.py` nunca cambió
(sigue en `1` desde que se introdujo, commit `c2d3ed3`) — no era la causa,
el manual siempre pasó `--vpn-desde-ciclo 4` explícito.

**Nota sobre variabilidad**: ninguna de las 2 corridas limpias de esta
sesión llegó ni siquiera a "alto" (llegaron a medio), a diferencia de
sesión 32 que documentó "alto" sostenido. Con estado limpio garantizado por
el reset, esto es la variabilidad de fondo ya conocida en otras escenas
(ruido de otros procesos/eventos en la máquina en el momento de la
corrida), no un problema nuevo — pero vale la pena una corrida adicional
antes de grabar en serio si se quiere específicamente el plateau "alto".

## 3. Reporte de auditoría — argv real capturado, cambio único compartido

`scripts/demo_narracion.py`: agregado campo `argv: list[str]` a
`AuditoriaEscena` (poblado automáticamente con `sys.argv` al construir el
objeto en `iniciar_auditoria()`) y una línea nueva en la sección
"1. Identificación" de `reporte_auditoria()`:
`comando del script: <argv completo>`. Como las 6 escenas comparten la
misma función de reporte, el cambio aplica a las 6 sin tocar los call
sites individuales — confirmado en los 4 reportes generados en esta
sesión (Escena 5 y las 3 corridas de Escena 2), todos con la línea
`comando del script:` presente y correcta.

## Archivos tocados

- `scripts/caso_conexion_red.py` — fix Bug A + Bug B (`_marker_en_cmdline`,
  nueva `_pids_arbol_propio`, `marcador_en_uso`).
- `scripts/demo_exfil.py` — `--reset`/`--no-reset` + `resetear_uid()`.
- `scripts/demo_narracion.py` — campo `argv` + línea de reporte.
- `docs/general/manual_grabacion_6_escenas.md` — Escena 2 revertida a
  `--ciclos 10`.

## Evidencia generada

- `docs/general/reportes/5_caso_conexion_red_20260817_145518.md`
- `docs/general/reportes/2_demo_exfil_20260817_145646.md` (estado sucio,
  reproduce el bug antes del fix de reset)
- `docs/general/reportes/2_demo_exfil_20260817_145916.md` (post-reset
  manual, prueba decisiva)
- `docs/general/reportes/2_demo_exfil_20260817_150210.md` (post-fix,
  auto-reset por default)

## Pendiente / a confirmar por el autor

- No se corrió `scripts/run_regression_test.py` (no aplica: ningún cambio
  toca `hybrid_service.py` ni constantes de negocio).
- No se verificó en esta sesión el comportamiento de enforcement real
  (todas las corridas fueron `--dry-run-enforcement`).
- Vale una corrida adicional de Escena 2 antes de grabar si se quiere
  reproducir específicamente el plateau "alto" (ver nota de variabilidad
  arriba).

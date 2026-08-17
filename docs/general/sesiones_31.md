# Sesión 31 — Visibilidad real en pantalla (Escenas 1-3) + diagnóstico Caso 2

Fecha: 2026-08-16. Continúa `sesiones_30.md` (manual único de grabación).
Objetivo: hacer visible en cámara lo que las Escenas 1, 2 y 3 ya hacían
realmente pero solo se veía como texto de log, y diagnosticar (sin ejecutar)
las opciones de enforcement real para Caso 2. `--dry-run-enforcement` se
mantuvo activo en todas las corridas de esta sesión.

## Corrección de dos supuestos del pedido original

1. **Escena 3 no tenía automatización de Notepad.** `caso_app_no_monitoreada.py`
   solo monitoreaba/reportaba; abrir/cerrar Notepad era manual del operador
   (`manual_grabacion_6_escenas.md:218` antes de esta sesión). Se confirmó con
   el autor: automatizar dentro del script, no dejarlo manual.
2. **El proceso que mata `terminar_procesos` en Escenas 2/4 no es un
   `bash.exe` auxiliar dedicado.** Es el propio proceso de `demo_exfil.py`
   (su cmdline contiene `"demo_exfil"`, matcheando `DEFAULT_PROCESS_MARKERS`
   en `agent/config.py:27`). `_lanzar_auxiliar` (`demo_exfil.py:88-95`) es un
   proceso efímero bloqueante sin relación con el kill target — nunca fue el
   objetivo. El cierre de la propia consola del script ya era la señal
   visual existente, sin necesidad de crear un auxiliar aislado.

## Caso 0 — Escenas 1 y 2: Explorer visible

**Cambios**: `scripts/demo_narracion.py` gana `abrir_explorer()` (Popen a
`explorer.exe <carpeta>`, nunca rompe la escena si falla) y
`agregar_flag_explorer()` (`--no-abrir-explorer`). Wireado en
`caso_bajo_riesgo.py` y `demo_exfil.py` junto al `abrir_dashboard` existente.

**Evidencia real** (no solo diff de código):

- Escena 1: agente + script reales contra la API local (`demo_exfil` uid
  `usuario-normal-demo`), 4 ciclos. `Get-Process explorer` confirmó una
  ventana real con título `normal - File Explorer` abierta apuntando a
  `C:\PFI_DEMO\normal`. Se crearon 4 archivos `nota_NN.txt` reales durante la
  corrida (confirmado por `ls` en la carpeta). Niveles alcanzados:
  `['bajo', 'medio']` — consistente con el resultado esperado documentado en
  el manual.
- Escena 2: agente + script reales (uid `demo-pfi`, 3 ciclos, sin VPN).
  `Get-Process explorer` confirmó ventana `confidencial - File Explorer`
  abierta apuntando a `C:\PFI_DEMO\confidencial`. Log confirma 3 ciclos
  completos de `copiando/comprimiendo/preparando envio/borrando rastros`
  (create→modify→rename→delete) mientras la ventana estaba abierta.

**Ritmo**: no se tocó `PAUSA_DEFAULT_SEG=2.0` (Escena 1) ni `--pausa 1.2`
(Escena 2, ya seteado en el manual) — ambos intervalos ya son perceptibles
(>1s por operación), confirmado en las corridas de arriba sin necesidad de
reajuste.

**Pendiente de confirmar en la grabación real** (no verificable desde este
entorno sin cámara): que el refresh en vivo de Explorer sea fluido a simple
vista durante una toma completa de varios minutos, y que la posición de
ventana persistida por carpeta sea suficiente sin ajuste manual repetido.

## Caso 1 — Escena 3: automatizar Notepad

**Cambios**: `caso_app_no_monitoreada.py` gana `_abrir_notepad_foreground()`,
`_resolver_pid_real_notepad()`, `_cerrar_notepad()`, `ciclo_app_no_monitoreada()`
y `_ciclo_app_loop()`, corridos en un hilo daemon en paralelo a `monitorear()`
(mismo patrón de threading que `caso_bajo_riesgo.py:199-202`). Nuevos flags
`--ciclos-app` (default 8) y `--pausa-app` (default 4.0s). Si `--app-marker`
no es `notepad.exe`, la automatización se desactiva sola y cae al flujo
manual anterior (la resolución de PID real solo está validada para Notepad).

**Dos bugs reales encontrados y corregidos durante la verificación en vivo**
(no hipotéticos — reproducidos con Notepad real corriendo):

1. **Resolución de PID ambigua.** La primera versión de
   `_resolver_pid_real_notepad()` buscaba por `psutil.process_iter()`
   filtrando solo por nombre `notepad.exe`, sin distinguir el stub de la app
   empaquetada de Windows 11 (sin ventana propia) del proceso real (con
   ventana). Confirmado en vivo: durante una corrida, `Get-Process notepad`
   mostró simultáneamente un PID con `MainWindowTitle="Untitled - Notepad"`
   y otro sin título — el resolver devolvía "el primero que aparezca", que a
   veces era el stub. Resultado: `_cerrar_notepad` terminaba el stub y la
   ventana visible quedaba abierta sin cerrarse. **Fix**: nueva función
   `_pids_con_ventana_visible()` (WinAPI `EnumWindows` +
   `IsWindowVisible`/`GetWindowTextLengthW`/`GetWindowThreadProcessId` vía
   `ctypes`, sin dependencia nueva) que exige que el PID candidato sea dueño
   de una ventana top-level visible con título — así el resolver nunca
   confunde el stub con la ventana real.
2. **`hilo_app.join(timeout=5)` cortaba la automatización a mitad de
   ciclo.** `monitorear()` puede terminar mucho antes que la automatización
   completa (en una corrida real llegó a `crítico` en 2.4s, mientras 2 ciclos
   de apertura/cierre con `--pausa-app 3` necesitan ~12s). Con un timeout de
   join fijo en 5s, el proceso salía con Notepad recién abierto y sin cerrar
   en el segundo ciclo, dejando una ventana huérfana. **Fix**: el timeout de
   join ahora se calcula como `ciclos_app * 2 * pausa_app + 5` — el proceso
   siempre espera lo que la automatización completa puede necesitar antes de
   salir.

**Evidencia real post-fix**: agente real (uid `demo-canal-no-monitoreado`,
`--app-marker notepad.exe --dry-run-enforcement`) + script con
`--ciclos-app 2 --pausa-app 3`. Log confirma los 2 ciclos completos
(`[01] abriendo` → `[01] cerrando` → `[02] abriendo` → `[02] cerrando`).
`Get-Process notepad` después de que el script terminó: sin resultados — cero
ventanas huérfanas, cierre limpio confirmado a nivel de proceso real, no solo
de log.

## Caso 2 — diagnóstico, sin código esta sesión

Ninguna variante real (no-dry-run) se ejecutó. Diagnóstico:

**Punto 1 — ¿el proceso objetivo es descartable o podría coincidir con algo
real del operador?** Confirmado por lectura de código: el target real de
`terminar_procesos` en Escenas 2/4 es el propio proceso de `demo_exfil.py`
(no `_lanzar_auxiliar`, que es efímero y bloqueante, sin relación con el
kill). El mecanismo de kill (`agent/enforcement.py:209-250`,
`_terminate_marked_processes`) barre **todos** los procesos vía
`psutil.process_iter()`, filtrando por: (a) `pid != propio`, (b) mismo
usuario del SO, (c) substring de `DEFAULT_PROCESS_MARKERS` (`"demo_exfil"`)
en el cmdline completo — deliberado, no un bug: un allowlist por nombre de
ejecutable mataría al propio agente si corriera como `python.exe`
(`agent/enforcement.py:26-28`). Riesgo real acotado: solo mataría un proceso
ajeno si su cmdline contuviera literalmente `"demo_exfil"` — no está ligado
a un PID específico lanzado por la escena, pero tampoco puede confundirse
con un `bash.exe`/`notepad.exe` genérico del operador.

**Opción 2 — dejar como está.** Recomendado. Sin riesgo nuevo, sin cambio de
código. El cierre de la consola del propio `demo_exfil.py` ya es la señal
visual existente y suficiente.

**Opción 3 — mostrar `denegar_carpeta` real + `--revert` en vivo.**
`_deny_path` (`agent/enforcement.py:373-397`) aplica
`icacls "<path>" /deny "<principal>:(OI)(CI)F" /T /C` sobre una ruta
restringida a `DEMO_ROOT` (validado en `agent/config.py:123-127`), después de
respaldar el ACL (`_backup_acl`). `revert()` (`agent/enforcement.py:165-185`,
invocado por `agent.main --revert`) corre
`icacls "<path>" /remove:d "<principal>" /T /C` y descarta el backup si sale
bien. Validado funcionalmente en múltiples sesiones anteriores con `icacls`
cruzado (`sesiones_2.md:103`, `sesiones_7.md:161,204`,
`hallazgos_agente_1.md:55,93`). **Bug conocido a tener en cuenta si se elige
esta opción**: `--revert` devuelve código de salida 0 aunque el `icacls
/remove:d` interno falle (`auditoria_codigo_pre50.md:284,388`,
`puntos_criticos_demo.md:17`) — si se graba esta opción, verificar el estado
real con `icacls` directo después del revert, nunca confiar en el exit code
solo. Queda a confirmar por el autor, no se ejecutó.

**Opción 4 — señal visual sin enforcement real (Task Manager/`Get-Process`
filtrado por PID antes del log de dry-run).** No existe ninguna pieza de
esto en el repo hoy (confirmado, cero coincidencias de `Get-Process`/
`tasklist`/`taskmgr` en código de `agent/`/`scripts/`) — sería código nuevo,
explícitamente fuera de alcance de esta sesión. Queda como opción futura.

**Cierre**: ninguna variante real de Caso 2 se ejecutó en esta sesión — el
diagnóstico es el entregable, no la implementación de la opción elegida.

## Archivos modificados

- `scripts/demo_narracion.py`
- `scripts/caso_bajo_riesgo.py`
- `scripts/demo_exfil.py`
- `scripts/caso_app_no_monitoreada.py`
- `docs/general/manual_grabacion_6_escenas.md`
- `docs/general/sesiones_31.md` (este documento)

## Verificación corrida

Las tres escenas se corrieron contra una API real (`uvicorn` local, puerto
8001, Supabase/Upstash reales por `.env`) y agentes PEP reales con
`--dry-run-enforcement`, no contra mocks. Evidencia real citada arriba para
cada caso. `scripts/run_regression_test.py` no se corrió — ningún cambio de
esta sesión tocó timing de eventos ni lógica de scoring, solo apertura de
ventanas OS y automatización de un proceso ya real (Notepad).

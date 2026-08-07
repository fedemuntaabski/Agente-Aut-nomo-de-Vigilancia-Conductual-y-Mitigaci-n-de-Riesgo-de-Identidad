# Hallazgos y changelog de sesión — agente (PEP), serie 3

Sesión de trabajo (2026-08-06), previa a la entrega del 50% (18/08). Prioridad: fix de un crash
reproducible del agente encontrado en la sesión anterior. Cambios reales de código en `agent/`,
`README.md` — no read-only, a diferencia de la serie 2. Todo verificado con `--dry-run-enforcement`,
sin excepción; ningún `icacls`/`terminar_y_denegar` real ejecutado.

## 1. Fix del crash de psutil en Windows (prioridad de la sesión)

### Reporte inicial vs. causa real

El bug reportado nombraba `ProcessCollector` (`agent/collectors.py`, cerca de la línea 310) como
origen de `OSError: [WinError 87] The parameter is incorrect: '(originated from ReadProcessMemory)'`.
Verificado contra el código: esa línea corresponde en realidad a `NetworkCollector._matched_pids`
(clase distinta, mismo archivo) — el número de línea coincidía, la clase no.

### Causa raíz (verificada contra el código fuente instalado de psutil, no asumida)

`psutil/__init__.py:1552-1561` (`.venv/Lib/site-packages/psutil/__init__.py`):

```python
for pid, proc in ls:
    try:
        if proc is None:
            proc = add(pid)
        if attrs is not None:
            proc.info = proc.as_dict(attrs=attrs, ad_value=ad_value)
        yield proc
    except NoSuchProcess:
        remove(pid)
```

`psutil.process_iter(attrs=[...])` llama a `proc.as_dict(attrs, ad_value)` **antes** de hacer
`yield proc`. `as_dict()` (`psutil/__init__.py:574-581`) solo atrapa `(AccessDenied, ZombieProcess)`
por atributo, sustituyendo `ad_value`; el propio `process_iter()` solo atrapa `NoSuchProcess`
alrededor de ese `yield`. Un `OSError` crudo — como WinError 87 de `cmdline()` vía
`ReadProcessMemory`, cuando el proceso listado termina o cambia de estado entre el listado y la
lectura — no es ninguna de esas excepciones. Escapa de ambas capas internas de psutil y aparece en
el `for proc in psutil.process_iter(...)` del *caller*, es decir, **fuera** del `try/except` que ya
estaba dentro del cuerpo del loop en los cuatro sitios afectados.

Consecuencia práctica: el fix ingenuo de simplemente ampliar el tipo de excepción atrapada en el
`except` existente **no habría arreglado nada** — el `try` seguía estando en el lugar equivocado,
protegiendo el cuerpo del loop, no la línea `for ... in process_iter(...)` donde ocurre el fetch real.

### Fix aplicado

Dejar de pasar `attrs=[...]` a `process_iter()`. Sin `attrs`, `process_iter()` solo hace
`Process(pid)` antes de yieldear (barato, solo puede lanzar `NoSuchProcess`, ya cubierto
internamente por psutil). Los atributos (`.pid`, `.name()`, `.cmdline()`, `.username()`) se leen
explícitamente dentro de nuestro propio `try/except`, ahora sí correctamente ubicado, atrapando
`(psutil.Error, OSError)` y logueando a `logger.debug` (convención ya usada en el archivo:
`logging.getLogger("agent.collectors")` / `logging.getLogger("agent.enforcement")`, formato `%s`
perezoso, mensajes en español).

Puntos modificados:

- `agent/collectors.py` — `ProcessCollector._snapshot` (líneas ~199-210)
- `agent/collectors.py` — `AppAccessCollector._snapshot` (líneas ~255-267)
- `agent/collectors.py` — `NetworkCollector._matched_pids` (líneas ~308-332) — sitio real del crash
  reportado en la sesión anterior
- `agent/collectors.py` — `NetworkCollector._snapshot` y `poll` — ya estaban correctamente ubicados
  (llamadas explícitas a `psutil.Process(pid)...`, no iterador con `attrs`); solo se amplió
  `except (psutil.NoSuchProcess, psutil.AccessDenied)` para incluir `ZombieProcess` y `OSError`

No se tocó la lógica de matching de marcadores (qué procesos considera "sospechosos") ni el loop
principal de `agent/main.py` — el fix quedó contenido a la lectura defensiva de atributos psutil.

### ⚠ DISCREPANCIA — el mismo patrón también crashea en `enforcement.py`

La verificación empírica (ver §2) reprodujo el crash en un lugar distinto al planeado:
`agent/enforcement.py:200`, dentro de `Enforcer._terminate_marked_processes`, con el mismo patrón
exacto (`psutil.process_iter(["pid", "name", "cmdline", "username"])`). Esto contradice la premisa
inicial de que el fix podía quedar contenido a `agent/collectors.py` — la consigna de la sesión
excluía explícitamente `enforcement.py`.

Dado el hallazgo, se consultó al autor y se aprobó extender el mismo fix (mismo patrón defensivo,
sin tocar qué procesos se terminan ni cómo) a `_terminate_marked_processes`. Se disparó porque el
agente, al arrancar, procesa un evento sintético `session:start` que en este entorno calculó
`nivel_sugerido=alto` / `accion_id=terminar_procesos` de entrada — el barrido de procesos para
terminar corre igual en `--dry-run-enforcement` (solo se gatea la terminación real, no el barrido),
así que el bug se dispara incluso en modo ensayo.

Con el fix aplicado también ahí, la verificación de §2 corrió sin crash.

## 2. Verificación empírica del fix (corrida real, no solo lectura de código)

Setup: API real (`uvicorn app.scoring.main:app --port 8001`, Redis/Postgres reales configurados en
esta máquina) + agente (`python -m agent.main --uid demo-pfi --country AR --dry-run-enforcement`)
+ `scripts/demo_exfil.py` con sus valores default (5 ciclos, pausa 1.5) corriendo en paralelo.

**Primera corrida (antes del fix en `enforcement.py`)**: crash confirmado en
`agent/enforcement.py:200` — mismo `OSError: [WinError 87]`, disparado al procesar el primer evento
(`session:start` → `nivel=alto` → `terminar_procesos`), no relacionado con `demo_exfil.py` en sí.
Traceback completo capturado, proceso del agente terminado (confirmado ausente del listado de
procesos tras el crash).

**Segunda corrida (con el fix también en `enforcement.py`)**:
- Mismo arranque, mismo evento inicial `nivel=alto`/`terminar_procesos` — sin crash esta vez.
- `demo_exfil.py --ciclos 5 --pausa 1.5` corrió sus 5 ciclos completos y terminó solo:
  `exfiltracion completada (el agente no intervino)`.
- Log del agente: **436 líneas**, sin ningún `Traceback` ni `OSError` (`grep` confirmado). Muy por
  encima de los ~9 eventos donde crasheaba antes de este fix.
- Proceso del agente confirmado vivo durante toda la corrida (`Get-CimInstance Win32_Process`),
  detenido manualmente al final (no murió solo).

**Conclusión: crash resuelto y verificado con corrida real**, no solo por lectura de código.

## 3. Revisión de `activate.ps1`

No existe un script propio del repo con ese nombre. El único hallado es
`.venv/Scripts/Activate.ps1`, el script estándar auto-generado por el módulo `venv` de Python
(firmado Authenticode — bloque `SIG # Begin/End signature block` al final del archivo).

Confirmado:
- Activa el `.venv` del proyecto correctamente: deriva su propia ubicación de
  `$MyInvocation.MyCommand.Definition` (`Activate.ps1:170-171`) y calcula `$VenvDir` como el
  directorio padre de `Scripts/` (`Activate.ps1:180-187`) — no hay ruta hardcodeada de un usuario
  específico. El único `C:\Users\MyUser\...` que aparece es un placeholder de ejemplo dentro del
  comentario de ayuda (`.Example`), no usado por la lógica real.
- Coherente con las convenciones de arranque ya documentadas: agente y scripts desde la raíz del
  repo, API desde `api/` (cruzado contra `docs/agente/hallazgos_agente_2.md` y
  `docs/api/hallazgos_api_5.md`).

**No se tocó este archivo** — es autogenerado y firmado; editarlo rompería la firma sin ningún
beneficio.

### ⚠ DISCREPANCIA — README describía venvs por componente que no existen en disco

`README.md:164-176` (antes de este cambio) mostraba como paso de instalación crear cuatro venvs
separados (`api/.venv`, `agent/.venv`, `ml_core/.venv`, `scripts/.venv`), presentados como opción
("si se quiere aislar dependencias"). En la práctica, este repo usa un único `.venv` en la raíz para
todo — confirmado por referencias reales a `../.venv/Scripts/python.exe` desde `api/` en hallazgos
previos (`docs/api/hallazgos_api_4.md`) y por ser el único `.venv` presente en el checkout. El
README nunca mencionaba esta opción real, solo la de venvs separados.

**Fix aplicado** (chico, sin riesgo, solo documentación): se agregó una línea a `README.md` antes
del bloque de venvs separados, aclarando que en la práctica se usa un único `.venv` en la raíz, y
que los venvs por componente son una alternativa opcional de aislamiento, no lo que está configurado
hoy.

## Resumen de la sesión

**Tocado:**
- `agent/collectors.py` — fix defensivo de psutil en 4 puntos (`ProcessCollector`,
  `AppAccessCollector`, `NetworkCollector` ×2)
- `agent/enforcement.py` — mismo fix defensivo en `_terminate_marked_processes` (fuera del alcance
  original, extendido tras confirmar el crash ahí durante la verificación, con aprobación explícita)
- `README.md` — aclaración sobre el `.venv` único en la raíz vs. venvs por componente

**No tocado:**
- Lógica de matching de marcadores / decisión de qué procesos terminar (sin cambios, solo la lectura
  defensiva alrededor)
- `.venv/Scripts/Activate.ps1` (autogenerado, firmado — no había nada que arreglar ahí de todos
  modos)
- Loop principal de `agent/main.py`

**Crash de la Parte 1: verificado como resuelto con corrida real** (ver §2) — no solo por lectura de
código.

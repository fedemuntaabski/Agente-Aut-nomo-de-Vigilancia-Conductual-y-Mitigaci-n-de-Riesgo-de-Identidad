# Fix P1 + M2 — `agent/` (snapshot compartido + filtro de proceso unificado)

Sesión de implementación de los hallazgos P1 y M2 de
`docs/general/auditoria_seguridad_mantenibilidad_agent.md`. Rama
`feature/auditoria-agent`, sin commitear (working tree solo).

## Resumen de qué se cambió

### Módulo nuevo: `agent/process_filter.py`

Único lugar que decide el filtro "excluir PID propio + exigir mismo usuario de SO + exigir
marker de `process_markers` en cmdline" (M2). Expone:

- `NETWORK_SCOPE_MARKED` / `NETWORK_SCOPE_ALL` (movidas desde `agent/collectors.py:262-263`,
  que las duplicaba localmente contra las mismas constantes ya existentes en `agent/config.py`
  — ver "Sorpresas" abajo).
- `_normalized_account_name()` (movida, misma lógica exacta, antes duplicada verbatim en
  `agent/collectors.py:65-71` y `agent/enforcement.py:102-108`).
- `matches_process_filter(proc, own_pid, own_user, markers, scope=NETWORK_SCOPE_MARKED) -> bool`
  — mismo criterio exacto que tenían los tres call-sites, verificado línea por línea antes de
  extraerlo. No atrapa excepciones (`proc.username()`/`.cmdline()` pueden tirar
  `psutil.Error`/`OSError`); se sigue llamando dentro del `try/except` por-proceso que ya
  existía en cada call-site, sin cambios en ese manejo.

### `agent/collectors.py`

- Import de `_normalized_account_name`/`matches_process_filter`/`NETWORK_SCOPE_MARKED` desde
  `agent.process_filter`, en vez de definirlos localmente.
- `ProcessCollector`: `__init__(denylist, procesos)` y `_snapshot(procesos)`/`poll(procesos)`
  ahora reciben la lista de procesos como parámetro en vez de llamar
  `psutil.process_iter()` ellos mismos. Cuerpo del `try/except` por-proceso sin cambios.
- `AppAccessCollector`: mismo cambio de firma (`__init__(app_markers, procesos)`,
  `_snapshot(procesos)`/`poll(procesos)`).
- `NetworkCollector`: `__init__(process_markers, procesos, scope=...)`,
  `_matched_pids(procesos)` (ahora ~5 líneas, delega en `matches_process_filter`, antes ~15
  líneas inline), `_snapshot(procesos)`/`poll(procesos)` mismo cambio de firma.

### `agent/enforcement.py`

- `_normalized_account_name`/`_is_same_user` locales eliminadas; importa
  `_normalized_account_name` de `agent.process_filter`.
- `Enforcer._terminate_marked_processes` y `Enforcer._suspend_marked_processes`: el bloque
  inline de filtro (PID propio + usuario + marker, ~4 líneas cada uno) reemplazado por una
  llamada a `matches_process_filter(proc, own_pid, own_user, self._policy.process_markers)`.
  `own_pid`/`own_user` se siguen calculando igual que antes (recomputados en cada llamada, sin
  cachearlos en el constructor — comportamiento sin cambios). Ambos métodos siguen llamando
  `psutil.process_iter()` ellos mismos: son reactivos (se disparan desde `Enforcer.apply()`
  cuando llega una acción de enforcement), no forman parte del loop de polling — P1 no les
  aplica, solo a los 3 colectores del ciclo de `run()`.
- `Enforcer.resume_suspended_processes` (`~355-404`): sin tocar — su criterio de matching
  (`exe`/`STATUS_STOPPED`) es distinto, no es parte de la triplicación de M2.

### `agent/main.py`

- Import de `psutil` agregado.
- `run()`: `sources` (tupla heterogénea) se separó en `fs_sources` (los
  `FileSystemCollector`, sin cambios) y `proc_collectors` (los 3 basados en `psutil`,
  construidos con `procesos_iniciales = list(psutil.process_iter())` — una sola llamada extra
  en el arranque, no repetida por ciclo).
- Loop principal: cada ciclo toma `procesos = list(psutil.process_iter())` **una vez** y se lo
  pasa a los 3 `proc_collectors` vía `collector.poll(procesos)`. Antes: cada uno de los 3
  llamaba `psutil.process_iter()` por su cuenta dentro de su propio `poll()`.

## Desviación deliberada respecto al pedido original (ver también AskUserQuestion de la sesión)

El pedido original de P1 decía "unificar los `attrs=[...]` que pide cada `process_iter()` de
los tres colectores". Verificado en código antes de tocar nada: **ninguno de los tres usaba
`attrs=`** — los tres iteraban `psutil.process_iter()` bare, a propósito, con un comentario
idéntico en los tres explicando por qué: `attrs=[...]` dispara el fetch de esos atributos ANTES
de yieldear cada proceso, y solo `NoSuchProcess` queda atrapado ahí adentro — un `OSError` crudo
(WinError 87 de Windows, un proceso que cambia de estado a mitad de lectura) escaparía del
`try/except` del cuerpo del loop porque el fetch ocurre en el propio `for`, no en el cuerpo.
Ese fue justamente el crash real que motivó pasar a iteración bare en una ronda anterior.

Usar `attrs=[...]` como pedía el texto original habría reintroducido ese bug. Se confirmó con
el autor antes de codear (pregunta explícita, respondida "sí, snapshot bare compartido") y se
implementó la solución real detrás del pedido: **un solo `list(psutil.process_iter())` bare por
ciclo**, compartido entre los tres colectores, cada uno leyendo sus propios atributos
por-proceso dentro de su propio `try/except` — mismo nivel de seguridad ante excepciones que
antes, pasa de 3 barridos a 1 por ciclo.

## Sorpresas encontradas

1. **`NETWORK_SCOPE_MARKED`/`NETWORK_SCOPE_ALL` ya estaban duplicadas** entre
   `agent/collectors.py` y `agent/config.py` antes de esta sesión (mismos valores, sin import
   compartido) — señalado como hallazgo de prioridad "Baja" en auditorías previas
   (`docs/general/analisis_sistema_completo_post50.md:500`,
   `docs/general/auditoria_codigo_pre50.md:281`). Aprovechando que M2 ya movía estas constantes
   a `process_filter.py`, se resolvió la duplicación del lado de `collectors.py` (ahora importa
   de `process_filter.py`) — la copia en `config.py` queda intacta, sin tocar (fuera de alcance
   de esta tarea, y `config.py` no importa de `agent/` hacia adentro hoy).
2. **Ningún test existente instanciaba `ProcessCollector`/`AppAccessCollector`/`NetworkCollector`
   directamente** — los 12 tests originales solo cubrían `Enforcer` y `AgentConfig`. El cambio
   de firma de estos tres constructores (ahora exigen `procesos` como parámetro) no rompió nada
   viejo, pero significa que hasta esta sesión esos tres colectores no tenían cobertura directa
   de test — ahora la tienen (`test_collectors_snapshot.py`).
3. El mock existente `test_suspend_marca_advertencia_si_save_falla` (apunta a
   `agent.enforcement.psutil.process_iter`) siguió funcionando sin tocar: `Enforcer` sigue
   llamando `process_iter()` él mismo (es reactivo, fuera del snapshot compartido de P1), y el
   `_FakeProc` de ese test ya exponía `.username()`/`.cmdline()` — compatible con
   `matches_process_filter` sin cambios.

## Resultado de tests

**Antes de tocar nada** (foto de referencia): `python -m pytest agent/tests/` → 12 passed.

**Al final** (viejos + nuevos): `python -m pytest agent/tests/` → **31 passed**, 0 fallos, 0
modificados de los 12 originales.

- `test_config_demo_root.py` (4) — sin cambios, sin tocar.
- `test_enforcement_revert.py` (8) — sin cambios, sin tocar.
- `test_process_filter.py` (15, nuevo, M2) — `matches_process_filter` directo (PID propio,
  usuario distinto, marker ausente, marker presente, normalización de dominio, scope
  `all`/`marked`) + los tres call-sites reales (`NetworkCollector._matched_pids`,
  `Enforcer._terminate_marked_processes`, `Enforcer._suspend_marked_processes`) con procesos
  fake, sin psutil real.
- `test_collectors_snapshot.py` (5, nuevo, P1) — `ProcessCollector` (inicio/fin, denylist),
  `AppAccessCollector` (allowlist, inicio/fin), `NetworkCollector` (solo consulta conexiones de
  PIDs ya matcheados por el filtro, ignora conexiones no-`ESTABLISHED`) — con listas de
  procesos fake.

`python -m agent.main --help` arranca sin error (verificado antes y después del refactor).

## Ahorro cualitativo (P1)

Confirmado por análisis estático, no por instrumentación en runtime (no hizo falta): grep de
`psutil.process_iter(` en `agent/`:

- **Antes**: 3 call-sites en `agent/collectors.py` (uno por colector), cada uno invocado una
  vez por ciclo del loop de `run()` → 3 barridos completos de la tabla de procesos por ciclo.
- **Después**: 0 call-sites en `agent/collectors.py` — los tres colectores reciben la lista.
  1 call-site en `agent/main.py`, dentro del `while True` del loop de `run()` → **1 barrido por
  ciclo** (más 1 barrido extra único en el arranque, para el snapshot inicial de los tres
  constructores — no se repite por ciclo).
- Los 3 call-sites de `agent/enforcement.py` (`_terminate_marked_processes`,
  `_suspend_marked_processes`, `resume_suspended_processes`) no cambiaron de cantidad: son
  reactivos (disparados por una acción de enforcement concreta), no por ciclo de polling — P1
  no les aplica.

Con `DEFAULT_POLL_INTERVAL_SEC = 1.0`, esto pasa de ~3 barridos/segundo a ~1 barrido/segundo
mientras el agente corre, sin contar los disparos reactivos de enforcement.

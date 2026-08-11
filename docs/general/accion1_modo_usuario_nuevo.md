# Acción 1 — modo "usuario nuevo" (cold-start enforcement más suave)

Sesión 2026-08-11, rama `coldstart-mejoras-pre18` (no mergeada). Implementa la mejora pre-50%
descrita en el plan de la sesión: para uids con pocos eventos históricos, fuerza
`accion_id="alertar"` sin tocar `nivel_sugerido`, `risk_score_hibrido` ni `regla_piso`.

## Motivación

`docs/general/sesiones_19.md` §2 ya documentó y reprodujo el problema: un uid nunca visto,
conectando en horario atípico, puede llegar a `nivel_sugerido="critico"` +
`accion_id="terminar_y_denegar"` desde el **primer evento** (`total_events=1`), porque
`regla_piso` fuerza el nivel a mínimo `alto` en cuanto IsoForest o LSTM marcan anomalía de forma
independiente — sin importar que el uid no tenga baseline propio todavía. Esa misma sesión lo
dejó como pregunta abierta ("Pendiente / a criterio del autor", §5).

## Parte 0 — Investigación (solo lectura)

### Punto exacto donde se decide `accion_id`

`api/app/scoring/hybrid_service.py:161-165` (dentro del closure puro `_mutate`, línea 100, dentro
de `process_event`, línea 86 — llamado desde `POST /eventos`, `routes.py:79-83`):

```python
umbrales = get_umbrales(artifacts)
nivel_sugerido = score_common.assign_nivel_con_piso(
    risk_score_hibrido, iso_result.is_anomaly, is_anomaly_lstm_user,
    thresholds=umbrales, nivel_piso=artifacts.config["regla_piso"]["nivel_minimo"],
)
accion_sugerida = ACCION_SUGERIDA[nivel_sugerido]
accion_id = get_acciones()[nivel_sugerido]
```

- `nivel_sugerido` (con `regla_piso` ya aplicado dentro de `assign_nivel_con_piso`,
  `scripts/_score_common.py:85-101`) queda resuelto **antes** de la línea de `accion_id` —
  confirmado.
- `coverage` (var local — el campo persistido se llama `cobertura`) ya está en scope desde
  `hybrid_service.py:137` (`coverage = determine_coverage(uid_type, state.total_events,
  state.lstm.chunks_completed)`).
- `state.total_events` está disponible desde antes — se incrementa en `hybrid_service.py:111`
  (`state.total_events += 1`), ya incluye el evento actual en el conteo.
- `get_acciones()` — `api/app/scoring/config_store.py:91-93` — lee `scoring:config:acciones` de
  Redis, default `ACCIONES_DEFAULT` si no hay override runtime.
- `accion_sugerida` (dict fijo `ACCION_SUGERIDA`, independiente del mapeo runtime) es lo que
  expone `GET /usuarios` y pinta el dashboard como columna "Acción" — **no se toca** en esta
  Acción 1, así que el dashboard sigue mostrando la misma etiqueta de siempre para el nivel
  calculado, aunque el enforcement real ejecutado (`accion_id`) sea más suave. Ya es el
  comportamiento actual del sistema (las dos variables ya son independientes hoy).
- Persistencia: `accion_id` se guarda en Redis (`state.last_accion_id`) y en la respuesta de
  `POST /eventos`/`GET /usuarios/{uid}/score` (`EventoScoreOut.accion_id`). **No se persiste en
  Postgres** — `historial_scores` solo guarda `accion_sugerida` (`history_store.py:42-49`).

### Escenario de demo afectado (hallazgo, reportado antes de implementar)

`guion_demo_50porciento_1.md` y `manual_demo_18082026.md` usan siempre el uid fijo `demo-pfi`
(reseteado con `DELETE /usuarios/demo-pfi` antes de cada corrida), corrido contra
`demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7`. `demo_exfil.py` genera ~6
eventos por ciclo (4 fs + 2 de proceso auxiliar, confirmado en su propio docstring), así que el
umbral `total_events < 20` cruza entre el ciclo 3 y el 4 de las 14 corridas del guion — mucho
antes de que el VPN/país simulado (el feature dominante documentado, activo recién desde el
ciclo 7) entre en juego. No había evidencia directa de que Acción 1 no ablandara esta demo, así
que se agregó una validación empírica explícita (Parte 2, abajo) antes de cerrar el cambio.

### Regression test — línea base

Comando: `SCORING_API_KEY= SCORING_ADMIN_KEY= .venv/Scripts/python.exe scripts/run_regression_test.py`
(prerrequisitos `export_train_references.py`/`extract_user_events.py` ya generados, no se
re-corrieron).

```
[MISMATCH] big-maroon-lynx-radiocontroller 2022-09-29: esperado=31.421232 actual=30.500986 diff=0.920245 (tolerancia=0.5)
FALLO: 1 discrepancia(s) real(es)
```

Único MISMATCH esperado, documentado en el propio script como residuo matemático (offline
promedia sobre toda la historia, online solo hasta el momento — no es bug). Línea base = **1
MISMATCH conocido, ninguno más**.

## Parte 1 — Implementación

`api/app/scoring/hybrid_service.py`:

```python
# Accion 1 (modo "usuario nuevo"): uids con pocos eventos reciben enforcement mas
# suave para evitar terminar_procesos/terminar_y_denegar en los primeros eventos por
# regla_piso + anomalia de horario en un uid sin baseline propio (ver sesiones_19.md
# S5 y docs/general/accion1_modo_usuario_nuevo.md, sesion 2026-08-11). No
# configurable en runtime todavia (CLAUDE.md, "Configuracion: fija vs runtime") --
# requiere evidencia empirica adicional antes de exponerse como umbral editable.
UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS = 20
ACCION_USUARIO_NUEVO = "alertar"
```

```python
accion_sugerida = ACCION_SUGERIDA[nivel_sugerido]
if state.total_events < UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS:
    accion_id = ACCION_USUARIO_NUEVO
else:
    accion_id = get_acciones()[nivel_sugerido]
```

No se tocó `nivel_sugerido`, `risk_score_hibrido`, `regla_piso`, `assign_nivel_con_piso`,
`ACCION_SUGERIDA` ni `config_store.py`/`get_acciones()`. Sin I/O nuevo dentro de `_mutate` (sigue
siendo puro, apto para reintento bajo WATCH/MULTI/EXEC).

## Parte 2 — Validación (API local, `uvicorn app.scoring.main:app --port 8001`, Redis/Postgres
reales, fail-open sin `SCORING_API_KEY`/`SCORING_ADMIN_KEY` para esta sesión de pruebas)

### 1. Repro de `sesiones_19.md` (uid nuevo, horario atípico)

`scripts/simulate_day_pass.py --uid coldstart-test-1 --start-date 2026-08-11 --days 1 --base-hour 3`
(uid confirmado 404 antes de arrancar):

```json
{"uid":"coldstart-test-1","risk_score_hibrido":89.91,"nivel_sugerido":"alto",
 "cobertura":"parcial","accion_id":"alertar",
 "explicacion":[{"feature":"off_hours_ratio","z_score":2.13,...}, ...]}
```

`nivel_sugerido` quedó en `alto` (regla_piso, sin tocar), `accion_id="alertar"` (softened).

**Prueba adicional, distinguiendo el override de la config runtime activa**: `GET
/config/acciones` mostró que el mapeo runtime vigente en este Redis real ya tenía `alto→alertar`
(no el default de código `terminar_procesos` — hallazgo aparte, ver `MEMORY:
accion-alto-override-activo`), lo cual hacía ambigua la prueba anterior (no se podía saber si
"alertar" venía del override nuevo o de la config ya vigente). Para descartar la ambigüedad, se
cambió temporalmente `PUT /config/acciones` con `alto→terminar_procesos` y se repitió el
experimento sobre el mismo uid (`coldstart-test-1`):

| evento | `total_events` | mapeo runtime activo | `accion_id` observado |
|---|---|---|---|
| 2do | 2 (`<20`) | `alto→terminar_procesos` | **`alertar`** (override activo) |
| ... | 3-19 (`<20`) | `alto→terminar_procesos` | `alertar` en todos |
| 20mo | **20** (`==20`, `<20` ya falso) | `alto→terminar_procesos` | **`terminar_procesos`** (override inactivo, mapeo normal) |

Confirma el corte exacto en `total_events < 20`, y que el override efectivamente anula la
config runtime cuando aplica (no era solo casualidad de la config vigente). Config revertida a
su valor original (`bajo/medio/alto→alertar, critico→terminar_y_denegar`) inmediatamente después
de la prueba.

### 2. Cobertura completa — enforcement normal, sin ablandar

`scripts/simulator.py --uid completa` (`structural-teal-starfish-homeeconomist`, historial real
vía CLUE-LDS) contra la API local, en curso (detenido tras confirmar el punto relevante, no hacía
falta terminar el replay completo):

```json
{"uid":"structural-teal-starfish-homeeconomist","nivel_sugerido":"alto",
 "cobertura":"completa","accion_id":"alertar"}
```

`cobertura="completa"` implica `total_events` muy por encima de 20 (requiere
`lstm_chunks_completed>=1`, es decir ≥50 eventos, `coverage.py:31-33`) — `accion_id` sigue el
mapeo normal de `get_acciones()` (que en este momento es `alto→alertar`), no forzado por el
override. Sin ablandamiento para uids con historial.

### 2b. Escenario de demo real (`demo-pfi`, hallazgo de Parte 0)

Se corrió `demo_exfil.py --ciclos 14 --pausa 1.2 --vpn RU --vpn-desde-ciclo 7` contra `demo-pfi`
(reseteado antes) 3 veces, con un poller propio (lectura de solo lectura sobre
`scoring:demo-pfi` en Redis + `GET /usuarios/demo-pfi/score`) registrando `total_events` y
`nivel_sugerido` en tiempo real:

- **Corridas 2 y 3**: `total_events` cruza 20 dentro de los primeros ~10-13s de la corrida
  (entre ciclo 2 y 3, según lo calculado en Parte 0). En ambas corridas `nivel_sugerido` se
  mantuvo en `bajo`/`medio` durante toda la ventana observada (hasta `total_events=100` y
  `total_events=126` respectivamente) — **nunca llegó a `alto`** en estas dos corridas
  (variabilidad de corrida a corrida ya documentada en el guion: Debouncer + ruido de fondo de
  apps reales de la máquina).
- **Corrida 1** (sin poller activo, revisada por estado final): sí llegó a `nivel_sugerido="alto"`,
  pero con `cobertura="completa"` — es decir, `total_events >= 50` en ese momento (requiere
  ≥1 chunk LSTM completo).

**Conclusión**: en las 3 corridas reales de esta sesión, `total_events` superó holgadamente 20
mucho antes de (o en el único caso que llegó, muy por encima de) que `nivel_sugerido` alcanzara
`alto`. No hay evidencia de que Acción 1 ablande el clímax de la demo — el umbral de 20 eventos
se cruza en los primeros ~3 ciclos de exfiltración, mientras el score todavía está subiendo desde
el arranque, no en el momento del clímax.

### 3. Regression test — comparación contra línea base

Ver resultado abajo (Parte 3).

## Parte 3 — Resultado final de `run_regression_test.py`

Re-corrida tras el cambio de `hybrid_service.py`, mismo comando:

```
[MISMATCH] big-maroon-lynx-radiocontroller 2022-09-29: esperado=31.421232 actual=30.500986 diff=0.920245 (tolerancia=0.5, ver docstring del modulo)
FALLO: 1 discrepancia(s) real(es) (cobertura parcial o convergencia de historial completo)
```

**Idéntico a la línea base de Parte 0**: mismo uid, misma fecha, mismo `diff` exacto
(0.920245). Ningún MISMATCH nuevo — esperable, ya que el cambio no toca ningún cálculo de score,
solo el punto de decisión de `accion_id` posterior a que `nivel_sugerido`/`risk_score_hibrido`
ya están resueltos.

## Conclusión

Acción 1 implementada y validada: uids con `total_events < 20` reciben `accion_id="alertar"`
en lugar del mapeo runtime normal, sin alterar `nivel_sugerido`/`risk_score_hibrido`/`regla_piso`.
Verificado el corte exacto en el umbral (evento 19 vs. evento 20), verificado que uids con
cobertura completa no se ven afectados, y verificado con evidencia real de 3 corridas que el
escenario de demo rehearsed (`demo-pfi`) no se ablanda porque `total_events` ya supera 20 mucho
antes de que el nivel escale. Rama `coldstart-mejoras-pre18`, no mergeada.

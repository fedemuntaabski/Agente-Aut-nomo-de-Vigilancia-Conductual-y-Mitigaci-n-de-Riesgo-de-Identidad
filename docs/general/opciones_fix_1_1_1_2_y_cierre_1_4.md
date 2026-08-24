# Opciones de fix para 1.1 y 1.2, y cierre de cobertura de 1.4 — serie hallazgos_api_7

Sesión de seguimiento sobre `docs/api/hallazgos_api_7.md`, rama `feature/auditoria-api`, sin
commits. 100% diagnóstico — ningún fix de esta sesión fue implementado. Parte A cierra el gap de
cobertura de 1.4 (trazando `scripts/_score_common.py`, fuera del alcance de la auditoría
original). Parte B da opciones con trade-offs para 1.1 y 1.2, sin elegir ninguna — queda para que
el autor decida antes de pedir el prompt de implementación.

## Parte A — Cierre de cobertura de 1.4

`assign_nivel_con_piso` (`scripts/_score_common.py`) es un wrapper fino sobre `assign_nivel`,
que es donde vive la comparación real contra los umbrales:

```python
def assign_nivel(score: float, thresholds: dict = DEFAULT_THRESHOLDS) -> str:
    for nivel, (low, high) in thresholds.items():
        if low <= score < high:
            return nivel
    raise ValueError(f"score {score} fuera de rango de thresholds {thresholds}")
```

Semántica de comparación con `NaN`/`Infinity` en Python (verificado en el entorno del repo):
`nan <= x` y `x < nan` son siempre `False`; `x < inf` es siempre `True` (para `x` finito);
`-inf <= x` es siempre `True`. Es decir: **`Infinity` es seguro en un boundary abierto,
`NaN` es venenoso para cualquier comparación** — un rango que contenga `NaN` en cualquiera de
sus dos extremos no matchea nunca.

Consecuencia directa: si `critico = (90.0, NaN)`, todo score >= 90 recorre `bajo`/`medio`/`alto`
(no matchean), llega a `critico`, `90.0 <= score` es `True` pero `score < NaN` es `False` — no
matchea tampoco. El loop se agota sin `return` y **explota `ValueError`, sin capturar en ningún
lado de `assign_nivel`/`assign_nivel_con_piso`**. Esa excepción no tiene try/except en el closure
de `_mutate` de `hybrid_service.py`, así que se propaga tal cual fuera de todo el pipeline de
scoring del evento.

### ¿`_validate_umbrales` bloquea este caso?

No en todas las posiciones. Rastreado con `critico.high = NaN`:

- El chequeo `ordered[0][0] != 0.0` (bajo empieza en 0) no aplica a `critico.high`.
- El chequeo de contigüidad `zip(ordered, ordered[1:])` compara `(high, next_low)` de niveles
  consecutivos — `critico` es el último elemento, nunca aparece como `high` de un par (ese
  chequeo cubre `bajo.high`/`medio.low`, `medio.high`/`alto.low`, `alto.high`/`critico.low`, pero
  no toca `critico.high`).
- El chequeo por-rango `low >= high` (¿`90.0 >= NaN`?) es `False` — no dispara.
- El chequeo final `ordered[-1][1] < 100.0` (¿`NaN < 100.0`?) es `False` — no dispara.

Confirmado empíricamente contra pydantic 2.13.4 de este repo: `UmbralesConfig` usa `float`
plano sin `allow_inf_nan=False` ni bounds — un body JSON con el literal `NaN` (no estándar pero
parseable por json/pydantic-core) para `critico=[90, NaN]` pasa el parseo de FastAPI/pydantic y
pasa `_validate_umbrales` sin ningún error. Se persiste tal cual en
`scoring:config:umbrales`.

### Severidad: sube de "media" a **alta**

El hallazgo original quedaba en "media" por incertidumbre sobre el comportamiento real aguas
abajo ("no se trazó de punta a punta"). Con el trace completo: no es un nivel-por-default ni un
estado indefinido tolerable — es una **excepción sin capturar que rompe `POST /eventos` para
cada evento subsiguiente con `risk_score_hibrido >= 90`**, es decir, exactamente los eventos de
mayor riesgo, hasta que alguien corrija el config a mano. Sigue requiriendo `admin_key` para
disparlarse, pero el disparador es trivial (un solo `PUT /config/umbrales` con un `NaN` en
`critico.high`, ya sea deliberado o por un bug de serialización aguas arriba — ej. una división
por cero en el lado que arma el config) y el radio de impacto es máximo: apaga el scoring
exactamente para el segmento de usuarios que el sistema existe para vigilar. `Infinity` no tiene
este problema (boundary abierto seguro) — el riesgo real es específicamente `NaN`.

## Parte B — Opciones para 1.1 y 1.2 (sin implementar)

### 1.1 — Cierre de día sin chequeo de monotonicidad

Estado actual (`hybrid_service.py:161-186`): la condición de cierre es
`state.iso_day.date != event_date` — no distingue evento posterior (caso normal) de backdated
(fuera de orden). Un evento backdated hoy: cierra prematuramente el día en curso con
`last_day_score` parcial, escribe una fila espuria en `historial_scores` (upsert por
`ON CONFLICT (uid, fecha)`, así que no duplica fila pero sí corrompe su contenido), resetea
`iso_day` al día backdated (descartando el progreso del día interrumpido), y dispara el mismo
cierre erróneo otra vez en sentido contrario cuando llega el siguiente evento del día correcto —
alimentando `apply_temporal_decay` con fechas fuera de orden, que produce un `weight` negativo
(extrapolación inválida, no un blend). El "ancla" en juego acá es específicamente
`state.hybrid_anchor` (`HybridAnchorState`) — distinto de `personal_baseline.anchor_iso/lstm`
(el ancla de rotación de drift en `drift_service.py`, que es de auditoría, no de enforcement).
Las opciones de abajo se refieren siempre a `hybrid_anchor`.

- **(a) Descartar el evento backdated del agregado diario, seguir procesándolo para scoring en
  tiempo real.** Agregar un guard en `_mutate` antes del branch de cierre:
  `if event_date < state.iso_day.date: no tocar iso_day/hybrid_anchor`, pero seguir corriendo
  el resto de `_mutate` (buffer LSTM, `continuity`, `personal_baseline`, cálculo de
  `risk_score_hibrido`/`nivel_sugerido`/`accion_id`) para que el evento siga generando una
  decisión de enforcement. El lado IsoForest queda sin este evento contado en ningún agregado
  diario (no hay a qué día sumarlo sin reabrir uno ya cerrado) — compromiso explícito, no
  gratis. Complejidad: media — un guard nuevo, sin estructuras nuevas. Qué pasa con
  `historial_scores`: nada que corregir, porque el guard previene que la fila espuria se llegue
  a escribir. Invariantes de `CLAUDE.md`: no rompe PEP/PDP ni "API único lugar con lógica de
  negocio" — es lógica nueva dentro de la API, no un parámetro de negocio, así que cae bajo el
  punto 4 del flujo de trabajo ("validar contra `scripts/run_regression_test.py`"), no bajo
  "requiere evidencia empírica" (eso es para constantes como `w_iso`/`vida_media_dias`).

- **(b) Permitir reabrir/corregir el día cerrado solo si todavía no se escribió a Postgres.**
  En la práctica esa ventana es casi nula: `write_closed_day` corre síncrono, en el mismo
  request, inmediatamente después de que `update_state()` (Redis) retorna — no hay fire-and-
  forget diferido que dé margen real para "todavía no se escribió". Para que esta opción tenga
  sentido haría falta trackear un estado "cerrado pero pendiente de commit" o consultar Postgres
  antes de decidir (round-trip extra en cada evento). Reabrir de verdad requeriría reconstruir
  el agregado del día interrumpido — la única fuente con el detalle por evento es
  `eventos_crudos` (Postgres, RF-19), y usarla para decidir el score en vivo choca directo con
  el invariante "Postgres... nunca se relee para decidir el score en vivo". Complejidad: alta.
  Qué pasa con la fila ya escrita: si ya se escribió, esta opción necesitaría además revertirla o
  dejarla inconsistente con el estado reabierto — sin mecanismo hoy para eso. Invariantes: en
  riesgo real de romper la separación Redis-fuente-de-verdad/Postgres-mirror si se implementa
  con replay desde `eventos_crudos`.

- **(c) Marcarlo para revisión, no tocar el anchor.** Mismo guard de entrada que (a)
  (`event_date < state.iso_day.date` → no mutar `iso_day`/`hybrid_anchor`), pero en vez de
  seguir el pipeline de scoring en tiempo real, solo registrar el evento backdated en una tabla
  de auditoría nueva (mismo patrón sin políticas RLS que `drift_alerts`/
  `historial_reentrenamientos`) para revisión manual — sin generar `nivel_sugerido`/`accion_id`
  para ese evento específico, o generándolo pero marcado como "no confiable". Complejidad:
  baja-media (el guard es igual de simple que (a); la tabla nueva es trabajo net-new pero sigue
  un patrón ya usado tres veces en el repo). Qué pasa con `historial_scores`: igual que (a), nada
  que corregir. Invariantes: no rompe ninguno, pero a diferencia de (a) implica que un evento
  backdated **no dispara enforcement** aunque sea genuinamente riesgoso — trade-off de seguridad
  a sopesar contra la simplicidad de (a).

Ninguna opción es gratis: (a) sacrifica precisión del agregado IsoForest para ese evento, (b) es
la más completa pero choca con un invariante fuerte y es la más cara de construir, (c) sacrifica
enforcement en tiempo real a cambio de simplicidad y trazabilidad.

### 1.2 — Llamadas Redis sin protección después de `update_state()`

Estado actual (`hybrid_service.py:288-309`, `notifications.py:280-289`): tras
`update_state(uid, _mutate)` (que ya persistió la decisión completa en `scoring:{uid}`), corren
sin try/except `push_recent_event` (LPUSH+LTRIM sobre `scoring:{uid}:eventos`) y, más abajo,
`notif_cooldown_activo` (GET sobre `scoring:{uid}:notif_cooldown`, **fuera** del try interno de
`notificar_admin_si_corresponde`, que solo arranca en la línea siguiente). Todas las escrituras a
Postgres en la misma cola (`write_evento_crudo`, `write_closed_day`, `write_drift_alerts`) ya son
best-effort (try/except interno, tragan y loguean) — la asimetría es específica de estas dos
llamadas Redis. `routes.py` solo atrapa `ValueError`/`KeyError` (→ 400); cualquier otra excepción
acá (ej. error transitorio de Redis) se propaga a un 500 sin manejar de Starlette, sin
`exception_handler` custom en `main.py`. Riesgo de duplicado confirmado: `EventoIn.id` existe en
el schema pero no se usa para deduplicar en ningún lado (ni en Redis ni en el `INSERT` de
`eventos_crudos`, que no tiene `ON CONFLICT`) — un cliente que reintenta tras el 500 vuelve a
correr `_mutate` entero (`total_events`, agregados IsoForest, buffer LSTM, Welford de
`personal_baseline` — todo se cuenta dos veces).

- **(a) try/except best-effort, igual que las escrituras a Postgres.** Envolver
  `push_recent_event` y el chequeo+llamada de notificación en el mismo patrón
  `try/except Exception: logger.exception(...)` ya usado en `history_store.py`. Impacto en
  `POST /eventos`: el cliente siempre recibe 200 con la decisión ya tomada
  (`risk_score_hibrido`/`nivel_sugerido`/`accion_id`), sin importar si el panel de eventos
  recientes o la notificación fallaron — mismo contrato de hoy, sin cambios de schema. Riesgo de
  duplicado: no lo reintroduce — al contrario, lo reduce, porque elimina el único disparador de
  500 identificado en esta cola (menos motivo para que un cliente reintente). Complejidad: baja
  — patrón ya existente en el repo, sin estructuras nuevas.

- **(b) Igual que (a), más un campo en la respuesta que indique si
  `push_recent_event`/notificación tuvieron éxito.** Mismo try/except de (a), pero capturando el
  resultado (bool) y agregándolo a `EventoScoreOut` (ej. `push_recent_event_ok`,
  `notificacion_ok: bool | None`). Impacto en `POST /eventos`: sigue siendo 200 siempre, pero el
  contrato de respuesta cambia (campo nuevo — no rompe consumidores existentes si es opcional
  con default, pero es un cambio de contrato real, no cosmético). El dashboard no lee hoy estos
  campos — decidir si mostrarlos queda fuera de esta sesión (el frontend no debe agregar lógica
  de negocio, solo reflejar lo que la API ya expone). Riesgo de duplicado: igual que (a), no lo
  reintroduce. Complejidad: media — toca `schemas.py` y el retorno de `hybrid_service.py`.

- **(c) Mover ambas llamadas a una background task separada de la respuesta HTTP.** Usar
  `BackgroundTasks` de FastAPI para que `push_recent_event`/notificación corran después de que la
  respuesta ya se envió. Impacto en `POST /eventos`: la respuesta se envía apenas
  `update_state()` retorna, sin esperar estos dos pasos — reduce latencia, pero el panel de
  "eventos recientes" puede quedar unos milisegundos atrás de lo que el cliente ya vio en la
  respuesta (carrera menor, sin impacto en la decisión de enforcement, que ya viaja en la
  respuesta). Riesgo de duplicado: no lo reintroduce — de hecho lo blinda mejor que (a)/(b),
  porque el cliente nunca ve una excepción de esta cola en absoluto. Complejidad: media-alta —
  `BackgroundTasks` no tiene precedente de uso en este repo (grep confirma cero usos hoy); es
  parte de FastAPI ya presente (no dependencia nueva), pero sí es un patrón nuevo — roza el punto
  11 de la filosofía de ingeniería ("minimizar dependencias nuevas, resolver con stack ya
  presente") en el sentido de patrón, no de paquete.

Ninguna de las tres resuelve la causa raíz del duplicado en sí (que es la falta de idempotencia
vía `evento.id` ante cualquier reintento, no solo ante fallos en esta cola específica) — las tres
solo achican la ventana en la que un fallo en esta cola específica puede *provocar* un reintento.
Idempotencia real vía `evento.id` es un cambio aparte, no evaluado acá.

## Qué no se hizo (a propósito)

- No se implementó ningún fix de 1.1, 1.2 ni 1.4 — sesión puramente diagnóstica.
- No se corrió `scripts/run_regression_test.py` ni se tocó ningún notebook.
- No se decidió entre las opciones de 1.1/1.2 — queda para el autor.
- No se evaluó idempotencia vía `evento.id` como fix independiente — mencionado como causa raíz
  del riesgo de duplicado en 1.2, pero fuera del alcance de las tres opciones pedidas.

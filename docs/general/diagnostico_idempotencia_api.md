# Diagnóstico: idempotencia y eventos tardíos en `POST /eventos` (lado API)

Fecha: 2026-08-28. Rama: `analysis/idempotencia-api-diagnostico`.

Diagnóstico de solo lectura, complementario a `diagnostico_resiliencia_agente_conectividad.md` (2026-08-28, lado agente). Ese diagnóstico confirmó: el agente no tiene buffer de eventos, pierde todo lo pendiente ante un crash, y el reintento actual (`agent/api_client.py`) solo cubre `requests.ConnectionError`, no `Timeout` ni respuestas no-2xx. Antes de implementar un buffer en disco (JSONL) con flush y reintento del lado agente, este documento releva dos huecos del lado API que quedaban fuera de ese alcance (era read-only y acotado al agente): qué pasa hoy con un evento duplicado, y qué pasa hoy con un evento que llega tarde (día ya cerrado).

No se modificó código de producción en esta sesión. No se propone una implementación completa de idempotencia — solo se evalúan opciones para que el autor decida antes de una sesión de implementación conjunta agente+API.

## 1. Cómo se identifica un evento hoy

`EventoIn` (`api/app/scoring/schemas.py:14-23`):

```python
class EventoIn(BaseModel):
    id: int
    time: str  # ISO8601, ej. '2017-07-07T08:57:57Z'
    uid: str = Field(min_length=1)
    uidType: str = Field(min_length=1)
    type: str = Field(min_length=1)
    params: dict = Field(default_factory=dict)
    location: dict | None = None
    role: str | None = None
    isLocalIP: bool | None = None
```

El campo `id: int` (`schemas.py:15`) parece un identificador, pero es **inservible para deduplicar**:

- Se genera en `agent/collectors.py:408` (`self._ids = itertools.count(int(time.time()))`) y se consume en `agent/collectors.py:412` (`"id": next(self._ids)`) — es un contador **en memoria del proceso agente**, sembrado con el timestamp de arranque.
- Se reinicia en cada arranque del agente — exactamente el escenario de crash que el buffer busca cubrir. Dos eventos generados en dos sesiones distintas del agente pueden compartir el mismo `id`.
- No persiste, no viaja de vuelta, y **nunca se lee del lado API** — confirmado trazando `routes.py:120` (`process_event(evento.uid, evento.model_dump(), artifacts)`) hasta el fondo de `hybrid_service.py`, `redis_state.py`, `history_store.py`: ninguno de esos módulos referencia la key `"id"` del dict del evento.

No existe ningún UUID ni identificador server-side. El único "identificador" implícito posible hoy es la tupla completa de campos del body (`uid, time, type, params, location, role, isLocalIP`).

## 2. Qué pasa hoy si el mismo evento llega dos veces

**Se cuenta dos veces, en todos los puntos del camino. No hay deduplicación en ningún lado, ni siquiera incidental.**

Camino de un evento — `routes.py:116-123`:

```python
@router.post("/eventos", response_model=EventoScoreOut, dependencies=[Depends(require_admin_key)])
def post_evento(evento: EventoIn) -> EventoScoreOut:
    artifacts = get_artifacts()
    result = process_event(evento.uid, evento.model_dump(), artifacts)
    return EventoScoreOut(**result)
```

`process_event` (`hybrid_service.py:177-395`), orden real de operaciones:

1. `update_state(uid, _mutate)` (`hybrid_service.py:370`) — transacción Redis WATCH/MULTI/EXEC (`redis_state.py:394-429`) que aplica `_mutate` y persiste el nuevo estado. Esto corre **antes** de tocar Postgres.
2. `push_recent_event` (`hybrid_service.py:372-379`, best-effort) — LPUSH a `scoring:{uid}:eventos`.
3. `write_evento_crudo(uid, event_time, event["type"], event)` (`hybrid_service.py:382` → `history_store.py:370-391`) — INSERT a Postgres.
4. Escrituras condicionales (`write_closed_day`, `write_drift_alerts`) si aplica.
5. Retorno de la respuesta (ya calculada en el paso 1).

**Postgres — `eventos_crudos`** (`api/app/scoring/sql/005_create_eventos_crudos.sql:30-40`): la única constraint es `id BIGSERIAL PRIMARY KEY` (surrogate, propio de la tabla). No hay unique constraint sobre `(uid, ts)` ni sobre ninguna combinación de campos del evento. `write_evento_crudo` (`history_store.py:381-389`) es un `INSERT` plano, sin `ON CONFLICT`, sin `SELECT` previo. Un duplicado exacto genera dos filas.

**Redis — todo lo que muta `_mutate` se duplica**, porque `_mutate` (`hybrid_service.py:192-368`) es una función pura de `(state, event)` sin ningún chequeo de repetición, y se ejecuta una vez por cada POST:

- `state.total_events += 1` (`hybrid_service.py:195`) — contado dos veces.
- `update_daily_aggregate` (`isoforest_service.py:48`, invocado en `hybrid_service.py:254`) — el aggregate diario de IsoForest (`n_events`, `sum_hours`, `n_off_hours`, `type_counts`, ...) absorbe el evento dos veces.
- `update_lstm_buffer` (`lstm_service.py:29`, invocado en `hybrid_service.py:242`) — el mismo vector de features se agrega dos veces al buffer de secuencia de 50 eventos.
- `update_personal_baseline` → `_update_welford` (`personal_baseline_service.py:20-25`, invocado en `hybrid_service.py:289-292`) — `n`, `mean`, `m2` de las 16 features Welford se actualizan dos veces con el mismo valor (salvo que el evento se marque anómalo, en cuyo caso se congela en ambas llamadas por igual — sin distinguir duplicado de evento real repetido).
- `push_recent_event` (`hybrid_service.py:372-379`) — dos entradas idénticas en `scoring:{uid}:eventos`.

`update_state`'s WATCH/MULTI/EXEC (`redis_state.py:394-429`) existe para evitar que dos eventos **distintos** concurrentes del mismo uid se pisen entre sí (control de concurrencia optimista) — no compara contenido de evento, no detecta ni salta una mutación repetida.

**Lado agente** (`agent/api_client.py`): `ScoringClient._request` (`api_client.py:44-65`) reintenta solo ante `requests.ConnectionError` (hasta `connect_retry_attempts`, default 2, `api_client.py:26`), y `post_event` (`api_client.py:67-71`) no envía ningún request-id ni idempotency key. Este es precisamente el escenario real que dispara duplicados: un reset de conexión después de que el servidor ya procesó el request pero antes de que el cliente reciba la respuesta produce un reintento con body idéntico.

## 3. Opciones para identificar un evento de forma única

**Opción A — UUID generado en el agente, viajando como campo nuevo del body.**

- Requiere tocar el contrato: nuevo campo en `EventoIn` (`schemas.py`) + generación en `agent/collectors.py`. Por la regla del proyecto ("el contrato del evento es frágil, no se cambia aisladamente del lado del agente"), implica coordinar ambos lados en el mismo cambio — aunque no requiere reentrenar modelos, porque un campo de identificación no es feature de IsoForest/LSTM (`features.py` no lo tocaría).
- Ventaja: id estable de origen, generado una sola vez al construir el evento (no al enviarlo), por lo que sobrevive un crash del agente si se genera y persiste junto con el registro en el buffer JSONL antes del primer intento de envío. No depende de que los campos del evento sean suficientemente distintivos.
- Costo: cambio de schema + cambio de agente + (al menos) actualizar la documentación del contrato en `CLAUDE.md`.

**Opción B — hash determinístico server-side de campos ya existentes.**

- Ej.: `sha256(canonical_json({uid, time, type, params, location, role, isLocalIP}))`.
- **No requiere ningún cambio de schema ni de contrato** — es derivable hoy mismo, enteramente del lado API, sin ningún campo nuevo y sin tocar el agente para el cálculo del id en sí (el agente solo necesitaría reenviar el mismo body byte-a-byte en un reintento, que ya es el comportamiento actual).
- Riesgo real, no solo teórico: dos eventos genuinamente distintos con exactamente los mismos `uid+time+type+params(+location/role/isLocalIP)` — mismo segundo de `time` (resolución del ISO8601 actual), mismo tipo, sin ningún campo que los distinga — colisionarían y el segundo se descartaría como si fuera un duplicado. Dado el polling del agente y tipos de evento con `params` vacío o poco variado, la probabilidad no es cero.

**Comparación, foco en costo de contrato:** B minimiza cambios (cero cambio de schema/contrato); A es más robusto ante colisión pero paga el costo de tocar el contrato frágil del proyecto. Ninguna opción resuelve por sí sola dónde debe vivir el chequeo de "ya visto" (ej. `SETNX scoring:dedup:{id}` en Redis con TTL acotado al horizonte plausible de reintento/buffer, verificado antes de `update_state`) ni la ventana de retención de ese registro — eso queda para la sesión de implementación conjunta.

## 4. Decay exponencial (`vida_media_dias`) — referencia siempre es el `time` del evento, nunca el reloj de arribo

- `parse_event_time(event)` (`api/app/scoring/features.py:37-38`) = `datetime.fromisoformat(event["time"].replace("Z","+00:00"))`. `event_date = event_time.date().isoformat()` (`hybrid_service.py:184`). No hay ningún `datetime.now()` en `hybrid_service.py`.
- El único estado de decay persistido en Redis es `HybridAnchorState.date`/`.score` (`redis_state.py:148-153`) — "último día CERRADO cuyo score decaído ya quedó persistido" — una fecha calendario, no un timestamp de reloj.
- Fórmula (`scripts/_score_common.py:55-75`, `apply_temporal_decay`): `delta_days = (dates[i] - dates[i-1]).days`; `weight = 1 - 0.5**(delta_days/half_life_days)`. Los dos puntos de referencia son siempre fechas derivadas del `time` de eventos, nunca de cuándo llegó el request a la API.
- **Concreto**: un evento bufferizado 3 horas y reenviado tarde se scorea con la fecha/hora de su propio `time` (`features.py:72-77` usa `event_time.hour`, etc.), y decae contra `state.hybrid_anchor.date` (última fecha cerrada). Si esas 3 horas no cruzan una medianoche calendario, el decay no cambia en nada respecto de si el evento hubiera llegado a horario. Si sí cruzan una medianoche, entra en el caso del punto 5 (evento "tardío" respecto del día ya abierto/cerrado en Redis).

## 5. Cierre de día / agregación diaria de IsoForest — guard parcial para eventos tardíos, con dos huecos

`hybrid_service.py:213-233` (dentro de `_mutate`):

```python
is_backdated = state.iso_day.date is not None and event_date < state.iso_day.date   # 213

if is_backdated:                                                                     # 215
    logger.warning(...)                                                             # 216-220
elif state.iso_day.date is not None and state.iso_day.date != event_date and state.last_day_score is not None:  # 221
    closing_date = state.iso_day.date
    state.hybrid_anchor = _fold_in_closed_day(state.hybrid_anchor, closing_date, state.last_day_score, artifacts.config["vida_media_dias"])  # 223-225
    closed_day.update({...})                                                        # 226-233
```

- El cierre de día es comparación pura de fecha calendario: `state.iso_day.date != event_date` (línea 221), sobre la fecha acumulada en Redis vs. la fecha del evento entrante — nunca fecha/hora de procesamiento. `update_daily_aggregate` (`isoforest_service.py:48-59`) resetea el acumulador con el mismo criterio: `if state.date != event_date: acc = DailyAggregateAccumulator(date=event_date)`.
- **Si un evento tardío llega con `event_date` anterior a `state.iso_day.date` (día ya cerrado/superado):** el guard `is_backdated` (línea 213) evita el peor caso — no dispara el cierre (`elif` en 221 se salta), no corrompe `state.hybrid_anchor`, no escribe fila espuria en `historial_scores` vía `write_closed_day` (`history_store.py:45-80`, llamado desde `hybrid_service.py:383-384`).
- **Hueco 1 — `state.last_day_score` se pisa igual, sin chequear `is_backdated`:** `hybrid_service.py:314` (`state.last_day_score = float(risk_score_hibrido_dia)`) no tiene guard. Para un evento tardío, `risk_score_hibrido_dia` se calculó (línea 255) sobre un `feature_dict` de un aggregate de un solo evento (`isoforest_service.py:53-54` crea un `DailyAggregateAccumulator(date=event_date)` nuevo porque `event_date != state.iso_day.date`), no sobre el aggregate real del día actualmente abierto. Este valor corrupto queda guardado como `last_day_score` y es exactamente el que el **próximo cierre real** del día abierto va a foldear en `hybrid_anchor` (línea 224) — corrupción silenciosa diferida.
- **Hueco 2 — score "provisional" de la respuesta HTTP de ese evento tardío:** `hybrid_service.py:316-318` llama `_fold_in_closed_day(state.hybrid_anchor, event_date, state.last_day_score, ...)` pasando el `event_date` tardío (anterior a `state.hybrid_anchor.date`) como si fuera la fecha de cierre. `apply_temporal_decay` calcula `delta_days` **negativo**, produciendo `weight` negativo — extrapolación inválida, no un blend acotado. Este valor corrupto solo se devuelve en la respuesta HTTP de ese evento puntual (no se persiste en `state.hybrid_anchor`, que es un dataclass local no mutado en esta rama), pero cualquier consumidor de esa respuesta (el agente/PEP) recibe un score matemáticamente inválido para ese evento.
- `write_evento_crudo` (`hybrid_service.py:382`) sigue escribiendo el evento crudo a `eventos_crudos` con su propio `event_time`, sin verse afectado — la inconsistencia queda confinada a `state.last_day_score` en Redis y a esa única respuesta HTTP.

## 6. Riesgos adicionales encontrados

- **`POST /eventos` requiere `require_admin_key`, no `require_api_key`** (`routes.py:116`) — el agente necesita la key de mayor privilegio del sistema solo para postear eventos, el mismo nivel que `PUT /config/umbrales`, `PUT /config/acciones`, etc. (ver lista completa de rutas en `routes.py`). No es un bug del diagnóstico de idempotencia en sí, pero es relevante si se agrega cualquier mecanismo nuevo en este endpoint.
- **Sin límite de tamaño de body configurado** — grep por límites de content-length/`max_content_length` en `api/` sin resultados. `params: dict` es arbitrario y sin cota; no hay protección explícita contra un body inusualmente grande.
- **LSTM buffer/continuity sin ningún guard `is_backdated`** (a diferencia del guard parcial de IsoForest): `hybrid_service.py:235-243` y `features.py:79-89` corren incondicionalmente, en orden de **procesamiento/arribo**, no de `ts`. `time_delta_sec = (event_time - last_time).total_seconds()` (`features.py:79-82`, usando `state.continuity.last_time`) da **negativo** ante un evento tardío, y ese valor entra directo al vector de features de la secuencia de 50 eventos del autoencoder (`LSTM_SEQUENCE_FEATURES`, `features.py:19-22`) — contamina el chunk sin protección alguna. `country_changed`/`type_changed` (`features.py:88-89`) también se calculan contra el vecino de arribo, no el vecino en orden de `ts`.
- **`personal_baseline` Welford sin guard** (`hybrid_service.py:289-292`): absorbe el evento tardío sin distinción. Matemáticamente orden-invariante (Welford no depende del orden de inserción), pero el `feature_dict`/`lstm_feature_dict` de origen ya está distorsionado por el Hueco 1 del punto 5.
- **`drift_service.check_and_rotate_anchor` sin guard** (`hybrid_service.py:301`): `dias = (date(event_date) - date(anchor_date)).days` (`drift_service.py:73-75`) puede dar negativo con un evento tardío — benigno en ese caso puntual (`dias < DRIFT_ROTATION_DAYS` da trivialmente cierto, no rota), pero sin protección contra una secuencia de eventos tardíos desordenados que crucen el umbral de 7 días (`DRIFT_ROTATION_DAYS`, `drift_service.py:26`) de forma no monótona, lo cual podría fijar el ancla de drift desde un evento no realmente "más reciente".
- **Concurrencia no serializa por `ts` del evento**: el WATCH/MULTI/EXEC de `update_state` (`redis_state.py:394-429`) solo evita que dos escrituras concurrentes al mismo uid se pisen — no garantiza que, entre dos requests casi simultáneos para el mismo uid, el que gane la carrera a `pipe.get` sea el que tiene el `time` más antiguo. Cuál de los dos se trata como "backdated" depende del orden de llegada al servidor, no del orden real de `event["time"]`.

## Resumen para decisión

- Idempotencia: no existe hoy en ningún punto del camino. Antes de activar reintento agresivo del lado agente (buffer JSONL), un reintento por timeout/no-2xx puede duplicar el conteo de eventos en Postgres y en todos los agregados de Redis (IsoForest, LSTM, Welford personal).
- Eventos tardíos: el decay y el cierre "duro" de IsoForest están protegidos por comparación de fecha calendario y un guard explícito (`is_backdated`), pero ese guard tiene dos huecos conocidos (`last_day_score`, score provisional) y no cubre LSTM/personal_baseline/drift, que procesan tardíos sin ninguna protección.
- Ambos problemas (idempotencia + tardíos) son independientes del buffer del agente en sí, pero el buffer los va a **exponer con mucha más frecuencia** que hoy (hoy un timeout simplemente pierde el evento; con buffer, se reintenta y potencialmente llega duplicado o tarde) — de ahí la necesidad de resolverlos antes de esa entrega.

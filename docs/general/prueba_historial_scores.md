# Investigación y prueba controlada: cierre de día en `historial_scores`

Fecha: 2026-08-11. Motivo: preparación de la entrega del 50% (2026-08-18).
`historial_scores` (Postgres/Supabase) ya sufrió dos vaciados previos — uno manual
documentado (`TRUNCATE` + reseed, 2026-07-24) y uno sin causa identificada (tabla en 0 filas
detectada el 2026-08-10, ver `docs/general/parte_a_historial_y_parte_b_notif_independiente.md:21-29`).
Este documento hace dos cosas, en orden: (A) audita con precisión file:línea el mecanismo
completo de escritura/borrado de esa tabla, para descartar que algún código del repo la vacíe
por su cuenta; (B) prueba en vivo, con fechas simuladas vía el campo `time` del evento (no
tiempo real), los casos límite del cierre de día, contra la API local apuntando al Postgres
real de Supabase.

No se tocó código de cálculo de score en ninguna parte de este trabajo.

---

## Parte A — Mecanismo de escritura, borrado y consumo (solo lectura)

### 1. `write_closed_day` — dónde y cuándo inserta

Definición: [`api/app/scoring/history_store.py:42-77`](../../api/app/scoring/history_store.py#L42-L77).

```python
def write_closed_day(uid, fecha, risk_score_hibrido, nivel_sugerido, cobertura, accion_sugerida) -> None:
    try:
        engine = get_engine()
        with engine.begin() as conn:
            conn.execute(text("""
                INSERT INTO historial_scores (uid, fecha, risk_score_hibrido, nivel_sugerido, cobertura, accion_sugerida)
                VALUES (:uid, :fecha, :risk_score_hibrido, :nivel_sugerido, :cobertura, :accion_sugerida)
                ON CONFLICT (uid, fecha) DO UPDATE SET
                    risk_score_hibrido = EXCLUDED.risk_score_hibrido, ...
            """), {...})
    except Exception:
        logger.exception("No se pudo persistir historial_scores uid=%r fecha=%r", uid, fecha)
```

Es un **upsert** sobre `(uid, fecha)` — nunca duplica filas para el mismo día. Toda excepción
se traga y solo se loguea (líneas 76-77, y docstring del módulo, líneas 1-5): Postgres
caído/pausado nunca debe tumbar `POST /eventos`. Esto también significa que si
`SUPABASE_DB_URL` no está configurada, la función no lanza error — simplemente no escribe
nada, en silencio.

**Único call site en producción**: [`api/app/scoring/hybrid_service.py:191-192`](../../api/app/scoring/hybrid_service.py#L191-L192),
dentro de `process_event`:

```python
191    if closed_day:
192        write_closed_day(**closed_day)
```

Ocurre **después** de que `update_state(uid, _mutate)` (línea 182 — transacción Redis
WATCH/MULTI/EXEC) ya comprometió el nuevo estado, y después de `push_recent_event` (183-190).
Es un side-effect best-effort al final del request — no un gate que el scoring espere.

### 2. El "día ancla": no es una clave Redis separada

No existe una clave Redis dedicada a la fecha ancla. Vive como dos campos dentro del único
blob JSON por uid, `scoring:{uid}` (`redis_state.py:180-181`):

- `iso_day.date` — día calendario que se está acumulando ahora mismo.
- `hybrid_anchor.date` — último día **cerrado** cuyo score decaído ya se persistió.

Se leen/escriben juntos en cada `update_state` (`redis_state.py:335,338`), dentro de la misma
transacción atómica que hace todo lo demás.

### 3. Condición exacta de cierre

[`api/app/scoring/hybrid_service.py:109-121`](../../api/app/scoring/hybrid_service.py#L109-L121):

```python
109    if state.iso_day.date is not None and state.iso_day.date != event_date and state.last_day_score is not None:
110        closing_date = state.iso_day.date
111        state.hybrid_anchor = _fold_in_closed_day(
112            state.hybrid_anchor, closing_date, state.last_day_score, artifacts.config["vida_media_dias"]
113        )
114        closed_day.update({
115            "uid": uid, "fecha": closing_date,
116            "risk_score_hibrido": state.hybrid_anchor.score,
117            "nivel_sugerido": state.last_nivel_sugerido,
118            "cobertura": state.last_cobertura,
119            "accion_sugerida": state.last_accion_sugerida,
120        })
```

Es una comparación de **igualdad/desigualdad de fecha pura** (`!=`), no una resta de días.
`event_date` se calcula en la línea 93 a partir del `time` del evento entrante
(`event_time.date().isoformat()`).

### 4. Salto de varios días — ¿1 fila o reconstrucción de días intermedios?

Como la condición del punto 3 es un `!=` plano (no calcula la diferencia en días), un salto de
5 días se comporta **exactamente igual** que uno de 1 día: se inserta **una sola fila**, para
`closing_date = state.iso_day.date` (el último día que efectivamente tuvo eventos), con el
score/nivel/cobertura/acción congelados del último evento de ese día
(`state.last_day_score`/`last_nivel_sugerido`/`last_cobertura`/`last_accion_sugerida`, fijados
en `hybrid_service.py:164-168`).

No hay ningún loop ni iteración sobre el rango de fechas — confirmado también en
[`api/app/scoring/isoforest_service.py:48-59`](../../api/app/scoring/isoforest_service.py#L48-L59)
(`update_daily_aggregate`), que usa el mismo criterio `!=` para arrancar un acumulado limpio,
sin verificar cuántos días pasaron. Los días intermedios sin eventos **nunca generan fila**.
El decay (`_fold_in_closed_day` → `apply_temporal_decay`, `hybrid_service.py:47-55`) recibe
solo las dos fechas (ancla y día que cierra) y calcula el decaimiento matemáticamente sobre
el gap, sin necesitar materializar los días vacíos. Verificado empíricamente en el **Caso 2**
de la Parte B.

### 5. Uid que nunca tiene un segundo evento en fecha distinta

En el primer evento de un uid nuevo, `state.iso_day.date` (pre-mutación) es `None`, así que el
guard `is not None` de la línea 109 nunca dispara. `closed_day` queda vacío (se limpia al
principio de `_mutate`, línea 101, y nada lo repuebla). De vuelta en `process_event`, la línea
191 (`if closed_day:`) nunca llama a `write_closed_day`.

**Confirmado: cero filas en Postgres para ese uid**, sin importar cuántos eventos reciba
mientras todos caigan en la misma fecha calendario — su estado (score, nivel, cobertura,
acción) existe únicamente en el JSON `scoring:{uid}` de Redis, leíble en vivo vía
`GET /usuarios/{uid}/score`, pero nunca espejado a Postgres hasta que llegue un evento de otro
día. Verificado empíricamente en la parte A del **Caso 3** de la Parte B.

### 6. Corte `sin_score` (uidType=ipaddress / cuenta de servicio) y su efecto en el cierre

[`api/app/scoring/hybrid_service.py:100-107`](../../api/app/scoring/hybrid_service.py#L100-L107),
al principio de `_mutate`, **antes** del chequeo de cierre de día (línea 109):

```python
100    def _mutate(state: UserScoringState) -> UserScoringState:
101        closed_day.clear()
102        state.total_events += 1
103
104        if uid_type == "ipaddress" or state.total_events > SERVICE_ACCOUNT_VOLUME_THRESHOLD:
105            response.clear()
106            response.update(_sin_score_response(uid))
107            return state
```

`SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000` (línea 29). El `return state` de la línea 107
sale de `_mutate` antes de llegar a la línea 109: `closed_day` nunca se repuebla para ese
evento, y `state.iso_day`/`state.last_day_score` tampoco se tocan (todo el bloque de
scoring/agregación se saltea). Efecto: **el cierre de día también queda suprimido** para
eventos `sin_score`, y si había un día previo pendiente de cerrar, queda diferido (no perdido
ni corrompido) hasta el próximo evento no-`sin_score` que cruce fecha. Verificado
empíricamente en el **Caso 4** de la Parte B.

### 7. `POST /eventos` — orden relativo al scoring

Entrypoint real de la API: `api/app/scoring/main.py` (no `api/app/main.py`, per
`CLAUDE.md`). Ruta: [`api/app/scoring/routes.py:79-83`](../../api/app/scoring/routes.py#L79-L83):

```python
79    @router.post("/eventos", response_model=EventoScoreOut, dependencies=[Depends(require_admin_key)])
80    def post_evento(evento: EventoIn) -> EventoScoreOut:
81        artifacts = get_artifacts()
82        result = process_event(evento.uid, evento.model_dump(), artifacts)
83        return EventoScoreOut(**result)
```

Toda la lógica de cierre de día vive dentro de `process_event`; la ruta no tiene un chequeo
separado. Orden interno confirmado (`hybrid_service.py:182-200`): 1) `update_state` (mutación +
commit atómico en Redis, incluye el chequeo de cierre) → 2) `push_recent_event` → 3)
`write_closed_day` si corresponde → 4) notificación admin si el nivel lo amerita. El insert en
Postgres siempre ocurre después de que el nuevo estado ya quedó comprometido en Redis, nunca
antes ni entrelazado.

---

## Parte B — Qué puede vaciar la tabla (búsqueda exhaustiva, sin conjetura)

Grep sobre **todo el repo** (no solo `api/`), evidencia por ítem:

| Búsqueda | Resultado |
|---|---|
| `TRUNCATE` (repo completo, case-insensitive) | **No encontrado en código.** Único hit real: mención en `docs/general/parte_a_historial_y_parte_b_notif_independiente.md:21-22`, documentando un `TRUNCATE` + reseed manual del 2026-07-24 (fuera del repo, no un script). |
| `DELETE FROM historial_scores` sin filtro de uid | **No encontrado.** Único DELETE contra esta tabla en todo el repo: [`history_store.py:105`](../../api/app/scoring/history_store.py#L105), `DELETE FROM historial_scores WHERE uid = :uid`, siempre acotado por uid, dentro de `delete_historial(uid)`. |
| Scripts de seed/drop/migración automática | **No encontrado.** La única migración es [`api/app/scoring/sql/001_create_historial_scores.sql`](../../api/app/scoring/sql/001_create_historial_scores.sql) — `CREATE TABLE IF NOT EXISTS`, documentada como ejecución manual/una-vez (no hay Alembic ni runner automático). `scripts/` no contiene nada que toque esta tabla. |
| Endpoints admin/reset no documentados | **No encontrado nada fuera de lo ya conocido.** Único endpoint que borra filas de esta tabla: `DELETE /usuarios/{uid}` (`routes.py:139-158`, admin-key), siempre uid-scoped — no puede vaciar la tabla entera en una llamada. `POST /usuarios/{uid}/reset` (`routes.py:132-136`) solo toca Redis, nunca Postgres. |
| Volumen Docker para Postgres | **No aplica.** `docker_config/docker-compose.yml` no define ningún servicio Postgres — es Supabase externo, no containerizado; no hay volumen que resetear al recrear contenedores. |
| Procedimiento documentado de reset manual repetible | **No encontrado.** El único `TRUNCATE` real fue un evento puntual documentado (2026-07-24). El vaciado detectado el 2026-08-10 **sigue sin causa identificada** en ningún log o código revisado — se deja como hallazgo abierto, sin atribuirlo a nada sin evidencia. |

**Conclusión de esta sección: ningún código del repo puede vaciar `historial_scores` por
completo.** El único camino de borrado (`DELETE /usuarios/{uid}`) es admin-gated y siempre
está acotado a un uid.

### Qué consume la tabla (radio de impacto si estuviera vacía)

- `GET /usuarios/{uid}/historial` (`routes.py:170-186`) y `GET /usuarios/historial`
  (`routes.py:189-203`) — ambos degradan a lista vacía sin error; el segundo distingue
  explícitamente "vacía" de "Postgres caído" vía el campo `postgres_ok`.
- `GET /health` usa `list_historial_uids(limit=1)` solo para chequear conectividad — una tabla
  vacía (pero alcanzable) no afecta `postgres_ok`.
- Frontend: `UserDetailPage.tsx` (gráfico "Histórico de score") y `HistorialUsuariosPage.tsx`
  (tab "Con historial") — ambos degradan a un mensaje de "sin datos", no a un error.
- **`scripts/run_regression_test.py` no lee `historial_scores`** (corrige un supuesto
  inicial): compara la respuesta *online* de `POST /eventos` contra CSVs *offline*
  pre-calculados, nunca consulta Postgres. Un vaciado de la tabla no lo afecta.

---

## Parte C — Prueba controlada con tiempo simulado

### Mecanismo usado

`scripts/simulator.py` no tiene flag `--time`/`--date` para inyectar fechas arbitrarias: solo
reproduce `.jsonl` pre-extraídos por uid, con el `time` que ya traen. Para uids descartables
`smoketest-*` con fechas a medida se usó el mecanismo real vigente: **`POST /eventos` armado a
mano** contra el contrato `EventoIn` ([`api/app/scoring/schemas.py:8-17`](../../api/app/scoring/schemas.py#L8-L17)),
con el campo `time` seteado explícitamente por caso — sin esperar tiempo real.

### Entorno de la corrida

- API levantada localmente (`uvicorn app.scoring.main:app`, puerto 8001) con
  `SCORING_FAKE_REDIS=1` (stand-in en memoria para Redis — no se necesitó Docker; irrelevante
  para lo que se prueba, ya que el cierre de día se decide en Redis pero lo que se verifica es
  el resultado en Postgres).
- `SUPABASE_DB_URL` y `SCORING_ADMIN_KEY` tomados del `.env` real del repo (cargados por
  `main.py` vía `load_dotenv` al arrancar) — **Postgres real de Supabase**, no un mock.
- `GET /health` antes de arrancar confirmó `postgres_configurado: true, postgres_ok: true`.
- Cada caso usó un uid único `smoketest-<caso>-<timestamp-de-la-corrida>` y terminó con
  `DELETE /usuarios/{uid}` + un `SELECT` posterior para confirmar 0 filas remanentes.

### Caso 1 — Normal, 4 días calendario consecutivos

uid: `smoketest-normal4dias-1786455174`. 4 eventos, uno por día (2026-01-05 a 2026-01-08),
`uidType: "user"`, `type: "file_created"`.

Requests (idénticos salvo `id`/`time`), ejemplo del primero:
```json
POST /eventos
{"id": 1000, "time": "2026-01-05T10:00:00Z", "uid": "smoketest-normal4dias-1786455174",
 "uidType": "user", "type": "file_created", "params": {"file": "test_1000.txt"}}
```
Response del primero:
```json
{"uid": "smoketest-normal4dias-1786455174", "risk_score_hibrido": 50.99086609036046,
 "nivel_sugerido": "medio", "cobertura": "parcial",
 "accion_sugerida": "Registrar para revision periodica. Sin alerta activa.",
 "accion_id": "alertar",
 "explicacion": [{"feature": "type_entropy", "z_score": -1.64, "direccion": "por_debajo"},
                 {"feature": "n_distinct_types", "z_score": -1.3, "direccion": "por_debajo"}]}
```
Los eventos 2, 3 y 4 (2026-01-06, 01-07, 01-08) devolvieron el mismo score/nivel (score
provisional recalculado sobre el mismo ancla, sin variación porque cada día solo tuvo 1
evento idéntico).

**Query `SELECT ... FROM historial_scores WHERE uid = 'smoketest-normal4dias-1786455174'`:**

| uid | fecha | risk_score_hibrido | nivel_sugerido | cobertura | accion_sugerida |
|---|---|---|---|---|---|
| smoketest-normal4dias-1786455174 | 2026-01-05 | 50.9908660903605 | medio | parcial | Registrar para revision periodica. Sin alerta activa. |
| smoketest-normal4dias-1786455174 | 2026-01-06 | 50.9908660903605 | medio | parcial | Registrar para revision periodica. Sin alerta activa. |
| smoketest-normal4dias-1786455174 | 2026-01-07 | 50.9908660903605 | medio | parcial | Registrar para revision periodica. Sin alerta activa. |

**Resultado: 3 filas — 2026-01-05, 01-06, 01-07 cerraron. El 2026-01-08 (día 4) NO tiene
fila, queda abierto.** Comportamiento esperado, confirmado.

**Limpieza:** `DELETE /usuarios/smoketest-normal4dias-1786455174` → HTTP 204. Query posterior:
0 filas. OK.

### Caso 2 — Salto de varios días (día 1 → día 1+5)

uid: `smoketest-salto5dias-1786455174`. Evento en 2026-01-05, siguiente evento directo en
2026-01-10 (salto de 5 días calendario, sin eventos intermedios).

```json
POST /eventos
{"id": 2000, "time": "2026-01-05T10:00:00Z", "uid": "smoketest-salto5dias-1786455174",
 "uidType": "user", "type": "file_created", "params": {"file": "test_2000.txt"}}
```
```json
-> {"risk_score_hibrido": 50.99086609036046, "nivel_sugerido": "medio", "cobertura": "parcial", ...}
```
```json
POST /eventos
{"id": 2001, "time": "2026-01-10T10:00:00Z", "uid": "smoketest-salto5dias-1786455174",
 "uidType": "user", "type": "file_created", "params": {"file": "test_2001.txt"}}
```
```json
-> {"risk_score_hibrido": 50.99086609036047, "nivel_sugerido": "medio", "cobertura": "parcial", ...}
```

**Query:**

| uid | fecha | risk_score_hibrido | nivel_sugerido | cobertura | accion_sugerida |
|---|---|---|---|---|---|
| smoketest-salto5dias-1786455174 | 2026-01-05 | 50.9908660903605 | medio | parcial | Registrar para revision periodica. Sin alerta activa. |

**Resultado: exactamente 1 fila, para el 2026-01-05** (el día que cerró al llegar el evento
del 01-10). **No se generó ninguna fila para los días intermedios sin eventos (01-06 a
01-09)** — confirma lo documentado en la Parte A punto 4: la condición de cierre es una
comparación de igualdad de fecha, no un cálculo de gap, así que un salto de 5 días se trata
igual que uno de 1 día.

**Limpieza:** `DELETE /usuarios/smoketest-salto5dias-1786455174` → HTTP 204. Query posterior:
0 filas. OK.

### Caso 3 — Día que nunca cierra

uid: `smoketest-diaNuncaCierra-1786455174`. Parte A: 4 eventos, todos con fecha
2026-01-05 (horas distintas: 10:00, 11:00, 12:00, 13:00 UTC).

**Query tras los 4 eventos del mismo día: 0 filas.** Confirmado — comportamiento esperado
(el día sigue abierto, nada se persiste todavía).

Parte B (para probar que el estado no queda corrupto y que el día sí cierra cuando
corresponde): se agregó un 5to evento en 2026-01-06:
```json
POST /eventos
{"id": 3010, "time": "2026-01-06T10:00:00Z", "uid": "smoketest-diaNuncaCierra-1786455174",
 "uidType": "user", "type": "file_created", "params": {"file": "test_3010.txt"}}
```
```json
-> {"risk_score_hibrido": 53.452166245355194, "nivel_sugerido": "medio", "cobertura": "parcial", ...}
```

**Query tras el evento de cierre:**

| uid | fecha | risk_score_hibrido | nivel_sugerido | cobertura | accion_sugerida |
|---|---|---|---|---|---|
| smoketest-diaNuncaCierra-1786455174 | 2026-01-05 | 54.0919099657478 | medio | parcial | Registrar para revision periodica. Sin alerta activa. |

**Resultado: 1 fila, para 2026-01-05**, apareció recién cuando llegó el evento del día
siguiente — confirma que mientras el día no cierra no hay fila (0 bug), y que sí cierra
correctamente y sin corrupción cuando finalmente llega un evento de otra fecha.

**Limpieza:** `DELETE /usuarios/smoketest-diaNuncaCierra-1786455174` → HTTP 204. Query
posterior: 0 filas. OK.

### Caso 4 — `sin_score` (uidType=ipaddress), 3 fechas distintas

uid: `smoketest-sinscore-1786455174`. 3 eventos, `uidType: "ipaddress"`, en 2026-01-05,
01-06 y 01-07 (fechas distintas, para probar específicamente que el corte por
`uidType`/volumen también suprime el cierre de día pese al cambio de fecha).

```json
POST /eventos
{"id": 4000, "time": "2026-01-05T10:00:00Z", "uid": "smoketest-sinscore-1786455174",
 "uidType": "ipaddress", "type": "file_created", "params": {"file": "test_4000.txt"}}
```
```json
-> {"uid": "smoketest-sinscore-1786455174", "risk_score_hibrido": null, "nivel_sugerido": null,
    "cobertura": "sin_score", "accion_sugerida": "Fuera de alcance del scoring.",
    "accion_id": null, "explicacion": null}
```
Los eventos 2 y 3 (01-06, 01-07) devolvieron respuestas idénticas (`sin_score`, todo `null`).

**Query `SELECT ... FROM historial_scores WHERE uid = 'smoketest-sinscore-1786455174'`:
0 filas.**

**Resultado: cero filas en ningún momento**, pese a que los 3 eventos cruzan 3 fechas
calendario distintas — confirma lo documentado en la Parte A punto 6: el corte de
`hybrid_service.py:104` corta antes de llegar al chequeo de cierre de día (línea 109), así
que un uid `sin_score` nunca genera historial en Postgres.

**Limpieza:** `DELETE /usuarios/smoketest-sinscore-1786455174` → HTTP 204. Query posterior:
0 filas. OK.

---

## Conclusión

- El mecanismo de cierre de día (Parte A) es simple y determinista: comparación de igualdad
  de fecha, upsert por `(uid, fecha)`, sin reconstrucción de días intermedios y sin fallar
  nunca `POST /eventos` aunque Postgres esté caído. Los 4 casos de la Parte C reprodujeron
  exactamente el comportamiento documentado, sin sorpresas.
- Ningún código del repo puede vaciar `historial_scores` por completo — el único camino de
  borrado es uid-scoped y admin-gated. Los dos vaciados históricos de la tabla fueron
  eventos externos al repo (uno documentado como manual, el otro sin causa identificada
  todavía — sigue como hallazgo abierto, no atribuible a código sin evidencia).
- No se modificó ninguna constante de negocio, ningún archivo de cálculo de score, ni se
  dejó ningún uid `smoketest-*` residual en la tabla real (las 4 limpiezas confirmaron 0
  filas post-delete).

# Contraprueba con Redis real (Upstash) y diagnóstico de `demo-pfi`

Fecha: 2026-08-11. Motivo: preparación de la entrega del 50% (2026-08-18). Continúa el
trabajo de `docs/general/prueba_historial_scores.md`, que auditó el mecanismo de cierre de
día y lo probó contra Postgres real pero con `SCORING_FAKE_REDIS=1` (Redis stand-in en
memoria). Este documento hace dos cosas: (A) repite el "Caso 2" (salto de varios días) de ese
trabajo, ahora contra Redis real de Upstash, con una herramienta reutilizable en vez de
requests armados a mano, dejando el resultado sin borrar para poder confirmarlo en el
dashboard/Supabase; (B) diagnostica, solo lectura, por qué `demo-pfi` no tiene filas en
`historial_scores`.

No se modificó ninguna constante de negocio ni código de cálculo de score.

---

## Parte A — Script reutilizable + contraprueba con Redis real

### A.1 — Script

Nuevo: [`scripts/simulate_day_pass.py`](../../scripts/simulate_day_pass.py). Recibe `--uid`,
`--start-date`, `--days` (default 1), `--events-per-day` (default 1), y arma/envía eventos
`POST /eventos` con el campo `time` seteado explícitamente por día (mismo contrato `EventoIn`,
`api/app/scoring/schemas.py:8-17`), reusando `agent/api_client.py::ScoringClient` (mismo
cliente HTTP que `scripts/simulator.py` y el agente PEP). Por cada evento imprime la respuesta
de la API (`risk_score_hibrido`/`nivel_sugerido`/`cobertura`/`accion_id`) y al final imprime un
resumen de qué filas debería esperar ver en `historial_scores`, razonado a partir del mecanismo
de cierre ya auditado (`hybrid_service.py:109`, comparación de fecha `!=`, sin reconstrucción
de días intermedios).

No tiene flag de "salto" propio: para reproducir un salto de N días entre dos eventos se lo
invoca dos veces con `--days 1` y fechas distintas para el mismo uid — el gap lo resuelve la
API igual que si fueran dos POST sueltos.

### A.2 — Entorno de la corrida

- API levantada localmente: `python -m uvicorn app.scoring.main:app --host 127.0.0.1 --port 8001`
  (cwd `api/`), **sin overrides de env** — el `.env` raíz ya tiene `SCORING_FAKE_REDIS=0`,
  `REDIS_URL` apuntando a Upstash real (`rediss://`) y `SUPABASE_DB_URL` apuntando a Supabase
  real. `api/.env` tiene `SCORING_FAKE_REDIS=1`, pero `main.py` solo toma `SMTP_*`/`GEMINI_*`
  de `api/.env` (nunca `SCORING_FAKE_REDIS`), así que ese valor se ignora — confirmado en la
  práctica por el `GET /health` de abajo.
- `GET /health` antes de mandar eventos:
  ```json
  {"status":"healthy","artefactos_cargados":true,"redis_ok":true,"redis_modo":"real",
   "postgres_configurado":true,"postgres_ok":true, ...}
  ```
  `redis_modo: "real"` confirma que esta corrida pega contra Upstash real, no el stand-in en
  memoria.

### A.3 — Corrida (Caso 2: salto de 5 días)

**uid usado: `smoketest-redisreal-1786456432`** — prefijo `smoketest-` identificable, con
timestamp de la corrida. Fechas cercanas a hoy (2026-08-11), no de 2026-01: **2026-08-05** y
**2026-08-10** (mismo patrón de salto de 5 días que el Caso 2 original).

```
python scripts/simulate_day_pass.py --uid smoketest-redisreal-1786456432 --start-date 2026-08-05 --days 1 --start-id 5000
```
```
2026-08-05T10:00:00Z file_created -> score=50.99086609036046 nivel=medio cobertura=parcial accion=alertar
```

```
python scripts/simulate_day_pass.py --uid smoketest-redisreal-1786456432 --start-date 2026-08-10 --days 1 --start-id 5001
```
```
2026-08-10T10:00:00Z file_created -> score=50.99086609036047 nivel=medio cobertura=parcial accion=alertar
```

Los scores (`50.99086609036046` / `...47`) coinciden, salvo el ruido de punto flotante de
siempre en la última cifra, con los del Caso 2 original en FakeRedis
(`prueba_historial_scores.md:270,278`) — mismo uidType/tipo de evento/parámetros.

**No se ejecutó `DELETE /usuarios/{uid}`** — el uid y la fila quedan a propósito en Postgres
para poder confirmarlos en el dashboard/Supabase.

### A.4 — Verificación contra Postgres real

Query ejecutada directo contra `SUPABASE_DB_URL` (ad hoc, solo lectura, mismo criterio que las
`SELECT` ya usadas a mano en el doc anterior):

```sql
SELECT uid, fecha, risk_score_hibrido, nivel_sugerido, cobertura, accion_sugerida
FROM historial_scores WHERE uid = 'smoketest-redisreal-1786456432' ORDER BY fecha;
```

Resultado exacto (1 fila):

| uid | fecha | risk_score_hibrido | nivel_sugerido | cobertura | accion_sugerida |
|---|---|---|---|---|---|
| smoketest-redisreal-1786456432 | 2026-08-05 | 50.9908660903605 | medio | parcial | Registrar para revision periodica. Sin alerta activa. |

**Resultado: exactamente 1 fila, para 2026-08-05** (el día que cerró al llegar el evento del
2026-08-10). Sin fila para los días intermedios (2026-08-06 a 2026-08-09) ni para 2026-08-10
(queda abierto). **Coincide exactamente con lo documentado y probado contra FakeRedis** en
`prueba_historial_scores.md:281-291` — mismo conteo de filas, misma fecha, mismo score
(salvo el ruido de punto flotante en la última cifra decimal, ya presente también entre los
dos eventos originales). No se encontró ninguna diferencia de comportamiento entre el stand-in
en memoria y Redis real para este caso: el mecanismo de cierre vive enteramente en
`hybrid_service.py`, no en la implementación de Redis detrás de `update_state()`.

**Para ubicarlo en el dashboard/Supabase**: uid `smoketest-redisreal-1786456432`, única fila
con fecha `2026-08-05`.

---

## Parte B — Diagnóstico `demo-pfi` (solo lectura, sin fix)

Sin `DELETE`, sin `reset`, sin eventos sintéticos contra este uid. Todo vía consultas ad hoc de
solo lectura contra Redis/Postgres reales (mismos `REDIS_URL`/`SUPABASE_DB_URL` del `.env`
raíz usados en la Parte A).

### B.1 — Redis real: `GET scoring:demo-pfi`

```
TTL: -1  (-1 = sin TTL, -2 = key no existe)
```

JSON completo (tal cual, sin editar):

```json
{
  "continuity": {
    "last_time": "2026-08-10T14:02:46+00:00",
    "last_country": "RU",
    "last_type": "app_enabled"
  },
  "lstm": {"buffer": ["... 19 vectores de 8 features, omitidos por brevedad, ver detalle abajo ..."],
           "chunks_completed": 2, "error_sum": 3.1218159064113604},
  "iso_day": {
    "date": "2026-08-10",
    "n_events": 119,
    "distinct_types": ["app_disabled", "app_enabled", "file_created", "file_deleted",
                        "file_renamed", "file_written", "login_successful"],
    "distinct_countries": ["AR", "RU"],
    "n_file_events": 11,
    "n_login_events": 1,
    "sum_hours": 1666.0,
    "n_off_hours": 0,
    "type_counts": {"login_successful": 1, "app_disabled": 45, "app_enabled": 45,
                     "file_created": 7, "file_deleted": 7, "file_renamed": 10, "file_written": 4}
  },
  "hybrid_anchor": {"date": null, "score": null},
  "total_events": 119,
  "last_day_score": 89.31857036502618,
  "last_risk_score_hibrido": 89.31857036502618,
  "last_nivel_sugerido": "alto",
  "last_cobertura": "completa",
  "last_accion_sugerida": "Alertar a equipo de seguridad. Revision manual.",
  "last_accion_id": "terminar_procesos",
  "last_confirmacion_accion_id": null,
  "last_confirmacion_estado": null,
  "last_confirmacion_timestamp": null,
  "last_confirmacion_detalle": []
}
```

Campos pedidos explícitamente:
- `iso_day.date`: **2026-08-10**
- `hybrid_anchor.date`: **null**
- `total_events`: **119**
- `continuity.last_time` (último evento recibido): **2026-08-10T14:02:46+00:00**

(Nota sobre `lstm.buffer`: son 19 vectores de 8 floats cada uno, JSON completo capturado en la
corrida pero omitido acá por longitud — no aporta a este diagnóstico, disponible si hace
falta.)

### B.2 — Postgres real: filas de `demo-pfi`

```sql
SELECT fecha, risk_score_hibrido, nivel_sugerido, cobertura, accion_sugerida
FROM historial_scores WHERE uid = 'demo-pfi' ORDER BY fecha;
```

**Resultado: 0 filas.** Confirmado, no asumido.

### B.3 — ¿Día abierto, no bug?

Hoy es 2026-08-11. `iso_day.date` = `2026-08-10` (ayer). `hybrid_anchor.date` = `null` —
esto es más fuerte que "el último día quedó abierto": significa que **ningún día se cerró
nunca** para este uid (`hybrid_anchor` solo se actualiza en `_fold_in_closed_day`,
`hybrid_service.py:111-113`, exclusivamente dentro de la rama de cierre). Consistente con
`total_events == iso_day.n_events == 119`: los 119 eventos que tiene este uid en toda su
historia cayeron todos dentro del mismo día calendario (2026-08-10) — nunca llegó, ni antes ni
después, un evento con fecha distinta que disparara el cierre (`hybrid_service.py:109`,
guard `state.iso_day.date != event_date`).

**Esta es la explicación completa y suficiente**: `demo-pfi` tuvo su única sesión de
actividad el 2026-08-10 (`continuity.last_time` confirma la hora exacta del último evento,
14:02:46 UTC) y, desde entonces, no llegó ningún evento nuevo con fecha 2026-08-11 (hoy) ni
posterior. Mientras eso no pase, el día 2026-08-10 sigue "abierto" y por diseño no genera fila
en `historial_scores` — mismo patrón que el Caso 3 ("día que nunca cierra") de
`prueba_historial_scores.md:296-326`. **Confirmado como comportamiento esperado, no un bug.**
Apenas llegue un evento de `demo-pfi` con fecha distinta a 2026-08-10 (incluyendo hoy mismo si
se lo usa en una demo), el día 2026-08-10 va a cerrar solo y aparecer 1 fila en
`historial_scores`.

### B.4 — Descartes adicionales (no eran necesarios para B.3, se confirman igual)

- **TTL**: `-1` — sin expiración. Consistente con la auditoría de código: ningún punto del
  pipeline activo (`redis_state.py`, `hybrid_service.py`, `routes.py`) llama
  `.expire()`/`setex`/`EX=` sobre `scoring:{uid}`; ese patrón solo existe en
  `legacy/app/services/redis_service.py` (código muerto, no importado). Sin sorpresas.
- **`SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000`** (`hybrid_service.py:29`, duplicado en
  `coverage.py:19`): `total_events = 119`, muy por debajo. Descartado — no aplica el corte
  `sin_score` por volumen.
- **Camino de borrado**: único en todo el repo es `DELETE /usuarios/{uid}` (admin-gated,
  uid-scoped, `routes.py:139-158`) y `POST /usuarios/{uid}/reset` (solo Redis,
  `routes.py:132-136`). Ninguno se ejecuta solo; ninguno de los dos se llamó contra `demo-pfi`
  (la key sigue viva en Redis con TTL `-1` y `total_events=119`, lo que sería imposible si se
  hubiera reseteado).

### B.5 — Cierre

No se aplicó `POST /usuarios/demo-pfi/reset`, no se mandó ningún evento sintético contra
`demo-pfi`, no se forzó ningún cierre de día. Queda documentado como comportamiento esperado:
`demo-pfi` no tiene historial en Postgres porque su único día de actividad (2026-08-10) sigue
abierto a falta de un evento posterior con fecha distinta — no porque algo lo haya borrado ni
porque haya cruzado el umbral de cuenta de servicio.

---

## Conclusión

- El mecanismo de cierre de día se comporta **idéntico** entre FakeRedis y Redis real de
  Upstash: mismo conteo de filas (1), misma fecha, mismo score, para el mismo escenario de
  salto de 5 días. El script `scripts/simulate_day_pass.py` queda commiteado para reutilizarlo
  en pruebas futuras sin volver a armar requests a mano.
- El uid de prueba `smoketest-redisreal-1786456432` y su única fila (`fecha=2026-08-05`)
  quedaron sin borrar a propósito, para confirmación visual en dashboard/Supabase.
- `demo-pfi` no tiene historial en Postgres por diseño: su día de actividad (2026-08-10) nunca
  cerró porque no llegó ningún evento posterior con fecha distinta. No hay TTL, no cruzó el
  umbral de cuenta de servicio, y no fue borrado — el estado en Redis (119 eventos,
  `total_events` intacto) es incompatible con un reset. No se aplicó ningún fix: es
  comportamiento esperado, documentado, no un hallazgo abierto.

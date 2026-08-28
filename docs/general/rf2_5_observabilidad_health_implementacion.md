# RF 2.5 — Observabilidad operativa: implementación

Fecha: 2026-08-28. Rama: `feature/observabilidad-health` (creada desde `analysis/observabilidad-health`, sin commit — a cargo del autor). Continúa `docs/general/relevamiento_observabilidad_health.md`, que ya había diagnosticado el alcance y las decisiones tomadas por el autor (3 métricas, N=100 en memoria, split `/health`/`/health/metrics`). Este documento resume la implementación y su validación.

## 1. Campos nuevos en `/health`

`HealthStatus` (`api/app/scoring/schemas.py`) suma tres campos:

| Campo | Tipo | Fuente | Degradación |
|---|---|---|---|
| `total_eventos_crudos` | `int \| None` | `contar_eventos_crudos()` (`history_store.py`, ya existente — no se duplicó la query), envuelta en `_con_fallback_postgres` (`routes.py:102-110`, ya existente) | `None` si Postgres no responde en el momento de la consulta — nunca tumba `/health` |
| `errores_redis_total` | `int` | acumulador in-memory a nivel de módulo en `redis_state.py`, incrementado en el único `except redis.exceptions.RedisError` de toda la API (`routes.py`, dentro de `health()`) | se resetea en cada reinicio del proceso — no persiste |
| `errores_postgres_total` | `int` | acumulador in-memory a nivel de módulo en `history_store.py`, incrementado en cada punto de captura de excepción Postgres ya existente que la traga (10 puntos: ver sección 2) | se resetea en cada reinicio del proceso — no persiste |

Ningún try/except nuevo: los tres campos se apoyan en captura de excepciones y queries que ya existían en el código.

## 2. Contador de errores — puntos de incremento exactos

El diagnóstico previo asumía que `_con_fallback_postgres` vivía en `history_store.py`; el código real lo ubica en `routes.py:102-110`. Se ajustó el diseño a lo que el código realmente hace, evitando doble conteo:

- **Redis**: 1 punto — `routes.py`, `except redis.exceptions.RedisError` dentro de `health()` (único en toda la API, confirmado por grep).
- **Postgres**: 10 puntos — 1 en `_con_fallback_postgres` (`routes.py`, cubre `list_historial_uids`, `list_reentrenamiento_log`, `list_drift_alerts`, `list_audit_entries` y el `contar_eventos_crudos` nuevo) + 9 en `history_store.py`, en cada función que ya traga su excepción sin re-lanzar: `write_closed_day`, `get_historial`, `write_audit_entry`, `write_reentrenamiento_log`, `update_variacion_metrica`, `write_drift_alerts`, `write_evento_crudo`, `write_metrica_modelo`, `marcar_metrica_no_vigente`.

Funciones que loguean y **re-lanzan** (`list_historial_uids`, `delete_historial`, `list_audit_entries`, `list_drift_alerts`, `list_reentrenamiento_log`, `get_metrica_vigente`) **no** incrementan el contador en su propio `except` — su excepción termina resolviéndose en `_con_fallback_postgres` (cuando el caller lo usa) o se propaga sin capturar. Esto evita contar el mismo error dos veces.

## 3. Diseño de `GET /health/metrics`

- **Tier de auth**: `require_api_key` — mismo tier que el resto de endpoints GET de solo lectura/config/diagnóstico ya existentes (`/config/auditoria`, `/config/drift-alerts`, `/config/reentrenamiento-log`, `/usuarios`, etc., confirmados por lectura de `routes.py`). `/health` es la única excepción sin auth hoy en toda la API — no es el patrón a replicar para un endpoint nuevo que expone datos de performance interna.
- **Punto de medición**: se instrumentó `process_event()` completo (`hybrid_service.py:177-397` tras el cambio, antes 177-395), no solo la closure interna `_mutate`. Razón: `_mutate` puede ejecutarse más de una vez por reintento WATCH/MULTI/EXEC dentro de `update_state()` (`redis_state.py`), así que no representa "una muestra por evento". `process_event()` tiene un único punto de entrada y un único `return`, y mide cálculo + I/O real de Redis + escrituras Postgres + notificación — exactamente la demora end-to-end que el agente percibe en `POST /eventos`, que es lo que RNF-01 describe como "demora perceptible en el flujo de trabajo del usuario monitoreado". Solo se registra el camino exitoso (si `update_state` agota reintentos y lanza, no se registra muestra).
- **Almacenamiento**: `collections.deque(maxlen=100)` a nivel de módulo en `hybrid_service.py`, mismo patrón sin lock que los demás acumuladores (proceso único, sin `--workers`, confirmado en el relevamiento previo).
- **Cálculo**: promedio y p95 (nearest-rank, `ceil(0.95*n) - 1`) on-the-fly al consultar, sin librerías nuevas (stdlib únicamente). Con menos de 2 muestras, `promedio_ms`/`p95_ms` devuelven `null` explícito ("datos insuficientes") en vez de un número engañoso.
- **No poleado por el dashboard**: `frontend/src/hooks/useHealth.ts` y `SystemHealthPage.tsx` no se tocaron — el endpoint nuevo es de consulta puntual/diagnóstica, por diseño (evita forzar cálculo de p95 en cada refresco de 2s de `/health`).

## 4. Validación — resultado punto por punto

Entorno: API real contra Redis (Upstash) y Postgres (Supabase) reales, sin `SCORING_FAKE_REDIS`, con `SCORING_API_KEY`/`SCORING_ADMIN_KEY` configuradas (auth activa, confirmado que rechaza sin key).

1. **`total_eventos_crudos` coherente con `COUNT(*)` manual**: `GET /health` devolvió `total_eventos_crudos: 184`; un `SELECT COUNT(*) FROM eventos_crudos` manual (mismo engine, misma URL) devolvió `184`. Coincide exacto.
2. **Contadores arrancan en 0 y se pueden forzar**: en la instancia principal, recién levantada, `errores_redis_total`/`errores_postgres_total` arrancaron en `0`. Para forzar un incremento real (sin tocar la instancia principal ni el entorno del autor) se levantó una **segunda instancia aislada** en el puerto 8002, con `SUPABASE_DB_URL`/`REDIS_URL` apuntando a hosts inexistentes (`127.0.0.1:1`), dejando el resto del entorno intacto. Resultado real, sin fabricar:
   - 1ª llamada a `GET /health` en esa instancia: `redis_ok:false`, `postgres_ok:false`, `total_eventos_crudos:null`, `errores_redis_total:1`, `errores_postgres_total:2` (las 2 llamadas a `_con_fallback_postgres` dentro de `health()`: una para `postgres_ok`, otra para `total_eventos_crudos`).
   - 2ª llamada: `errores_redis_total:2`, `errores_postgres_total:4` — confirma que el contador acumula entre requests (in-memory, no se resetea por llamada) y que la degradación de `total_eventos_crudos` a `null` funciona bajo falla real de Postgres.
   - La instancia forzada se apagó al terminar la prueba; la instancia principal (con Redis/Postgres reales, sin fallas) no se vio afectada.
3. **`/health/metrics` con 0-1 muestras → "datos insuficientes"**: `GET /health/metrics` recién levantado devolvió `{"muestras":0,"promedio_ms":null,"p95_ms":null}`.
4. **`/health/metrics` coherente tras tráfico real**: se enviaron 8 eventos reales vía `POST /eventos` (uid sintético, no colisiona con los uids curados del dataset de regresión) contra la instancia principal. Resultado: `{"muestras":8,"promedio_ms":681.32,"p95_ms":1031.9}` — `p95 ≥ promedio`, coherente. Los ~680ms de promedio reflejan latencia real de red hacia Redis (Upstash, TLS) y Postgres (Supabase pooler) remotos en este entorno de desarrollo, no un artefacto de la instrumentación.
5. **Poleo de `/health` cada 2s sin degradación perceptible**: los campos nuevos son una query `COUNT(*)` (ya existente, sin cambios) + 2 lecturas de variables in-memory — mismo orden de costo que el resto del handler, que ya hacía I/O real (PING + query) en cada llamada. No se corrió un benchmark formal de latencia del propio `/health` (fuera del alcance de esta iteración — la métrica de latencia que sí se instrumentó es la de `process_event()`, no la de `/health` en sí), pero el análisis de costo por campo no introduce ninguna operación cara nueva.

## 5. Hallazgos no previstos

- El diagnóstico previo (`relevamiento_observabilidad_health.md`) asumía que `_con_fallback_postgres` vivía en `history_store.py`; en realidad vive en `routes.py`. No cambia el diseño final, pero sí la ubicación exacta de uno de los puntos de incremento del contador (documentado en la sección 2).
- La latencia real medida en este entorno de desarrollo (~680ms promedio, ~1032ms p95 sobre 8 muestras) es considerablemente más alta de lo que uno esperaría de un cálculo de score puro — consistente con el diagnóstico de que la métrica mide end-to-end (incluye 2 round-trips remotos: Upstash Redis vía TLS y Supabase Postgres vía pooler). Dato relevante para cuando el autor decida el umbral numérico de RNF-01: si la intención es medir solo el cálculo de score (CPU, sin red), este endpoint no es la métrica correcta tal como está diseñado — esa es una decisión de alcance que quedó fuera de esta entrega (ver sección "Punto de medición elegido" arriba, documentada explícitamente en el código y en este archivo).
- `python-dotenv` emite warnings de parseo (`could not parse statement...`) al cargar el `.env` raíz porque tiene líneas de sección tipo `========== Supabase Configuration ==========` sin formato `KEY=VALUE`. Preexistente, no introducido por este cambio — se menciona solo porque apareció en los logs de arranque durante la validación.

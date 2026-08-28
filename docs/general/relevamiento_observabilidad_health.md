# Relevamiento: observabilidad operativa de `/health` (RF 2.5)

Fecha: 2026-08-28. Rama: `analysis/observabilidad-health`. Documento de solo lectura — insumo para diseñar la extensión de `/health` con métricas propias. Ninguna métrica implementada todavía.

## 1. Payload actual de `/health`

Endpoint: `api/app/scoring/routes.py:501-542` (`HealthStatus`, `schemas.py:318-325`). Handler `def health()` — **sync, no async**.

| Campo | Tipo | I/O real por llamada | Fuente |
|---|---|---|---|
| `status` | str (`healthy`/`degraded`) | derivado, sin I/O propio | `artefactos_cargados and redis_ok` |
| `artefactos_cargados` | bool | no — in-memory + `Path.exists()` | `get_artifacts()` (`artifacts.py:138`) |
| `redis_ok` | bool | **sí — PING real** | `get_redis_client().ping()` (`redis_state.py:108`) |
| `redis_modo` | str (`fake`/`real`) | no — lee env var | `fake_redis_activo()` (`redis_state.py:102`) |
| `postgres_configurado` | bool | no — lee env var | `bool(SUPABASE_DB_URL)` (`history_store.py:25`) |
| `postgres_ok` | bool | **sí — query real** `SELECT DISTINCT uid ... LIMIT 1` | `list_historial_uids(limit=1)` vía `_con_fallback_postgres` (`routes.py:102`, `history_store.py:83`) |
| `detalle` | dict[str,bool], 8 keys (`isolation_forest`, `scaler_isoforest`, `lstm_autoencoder`, `scaler_lstm`, `type_encoding`, `lstm_threshold`, `config_score_hibrido`, `train_references`) | no — in-memory + filesystem | `get_artifacts()` + `ARTIFACT_PATHS[...].exists()` |

Conclusión: `/health` ya hace I/O real (Redis PING + Postgres query) en cada llamada — no está cacheado. Esto importa porque el dashboard lo polea cada 2s (ver sección 5): cualquier métrica nueva que se agregue hereda esa cadencia.

## 2. Métricas/contadores ya presentes en el código, no expuestos

| Fuente | Qué trackea | Expuesto hoy |
|---|---|---|
| `agent/event_buffer.py:29-31` | Tamaño del buffer JSONL (recuento de líneas), recalculado en cada `append_event()` | No — solo `logger.warning` si supera `max_events`; side-effect de escritura, no queryable on-demand |
| `agent/event_buffer.py:87-93` | Eventos descartados por TTL vencido en `flush_pending()` | No — logueado uno por uno, sin total acumulado |
| `agent/collectors.py:91-101` (`Debouncer`) | Eventos en la última ventana de 60s (`self._recent`) | No — instance-privado, solo se loguea al superar el tope de eventos/minuto |
| `api/app/scoring/dedup_service.py` | — | No existe ningún conteo; duplicados ni se loguean |
| `api/app/scoring/hybrid_service.py` | — | Cero instrumentación de latencia (`time.time()`/`perf_counter()` ausentes). `state.total_events` es contador de negocio por-uid (Redis, ya expuesto en la respuesta de score), no una métrica operativa agregada |
| `api/app/scoring/history_store.py:355-367` | `contar_eventos_crudos()` — `SELECT COUNT(*) FROM eventos_crudos` | Parcialmente — hoy solo la usa internamente `reentrenamiento_scheduler.py:162` para poblar `cantidad_eventos` del log manual; no está en ningún endpoint público |
| `api/app/scoring/history_store.py` (todos los `write_*`) | Fallos de escritura a Postgres | No — cada fallo es un `logger.exception` aislado, sin contador acumulado |

Ninguna métrica de errores Redis/Postgres, throughput agregado, o latencia de scoring existe hoy en ninguna forma, ni siquiera informal.

## 3. RNF-01 — qué exige, qué falta

`docs/general/requerimientos_funcionales_50porciento.md:108`:

> RNF-01 | Rendimiento | "El cálculo del score de riesgo para un evento individual debe completarse en un tiempo que no introduzca demora perceptible en el flujo de trabajo del usuario monitoreado."

Puramente cualitativo — **sin umbral numérico en ningún lugar del repo** (ni ms, ni p95/p99, ni método de medición). Estado "No verificable sin benchmark" confirmado consistente en:
- `docs/general/checklist_cumplimiento_50.md:35`
- `docs/general/verificacion_requerimientos_50.md:85`
- `docs/general/diagnostico_estado_real_20260825.md:193`
- `docs/general/checklist_cumplimiento_actual_20260827.md:86,88`

Todas señalan la misma causa raíz: `process_event()` es sync, sin instrumentación de latencia. RNF-01 nunca tuvo definición operacional de "cumplido" — no es una pieza pendiente de completar con datos, es un vacío de definición. Instrumentar latencia de scoring (sección 4) es condición necesaria para volverlo verificable, pero fijar el umbral es decisión del autor, no de este diagnóstico.

## 4. Costo de instrumentación por métrica candidata

Proceso único confirmado: `Dockerfile.api`/`docker-compose.yml` corren `uvicorn app.scoring.main:app` sin `--workers` (ya confirmado en `docs/general/relevamiento_hash_chain.md:71`). Implica: un acumulador in-memory a nivel de módulo es válido sin coordinar entre procesos — pero se pierde en cada reinicio del proceso (deploy, crash, restart manual). Señalado por métrica abajo donde aplica.

| Métrica | Costo | Detalle |
|---|---|---|
| Tamaño tabla `eventos_crudos` | **Barata, on-the-fly** | `contar_eventos_crudos()` ya existe y es una query lista para reusar. Riesgo: `COUNT(*)` sobre tabla sin retención/TTL (deuda ya documentada en CLAUDE.md) — costo crece con el tiempo, sin límite hoy. |
| Eventos/seg (throughput agregado) | **Requiere acumulador nuevo** | No hay una sola query que dé una tasa; necesita contador in-memory + ventana de tiempo (mismo patrón que `Debouncer._recent`, pero global y expuesto). Se pierde en restart. |
| Errores Redis/Postgres (contador) | **Requiere acumulador nuevo** | Hoy cada fallo solo pasa por `logger.exception`/`except redis.exceptions.RedisError`, sin acumular. Necesita un contador in-memory incrementado en esos puntos de captura ya existentes (no hay que agregar try/except nuevos, solo sumar al contador donde ya se atrapa la excepción). Se pierde en restart. |
| Latencia de scoring | **Requiere instrumentación nueva** | `process_event()`/`hybrid_service.py` no tiene ningún `perf_counter()` hoy — hay que agregarlo desde cero, y decidir qué acumular (última muestra, promedio móvil, percentiles) porque una sola medición puntual no sirve para RNF-01. Es la única métrica candidata con relación directa a RNF-01. Se pierde en restart. |
| Tamaño buffer JSONL del agente | **Fuera de alcance de `/health` de la API** | Vive en el proceso del agente (PEP), no en la API — el agente no expone servidor HTTP propio (confirmado: cero referencias a `/health` dentro de `agent/`). Exponerlo requeriría que el agente lo reporte hacia la API (ej. campo nuevo en el payload de `/eventos`), lo cual es un cambio de contrato — fuera de alcance de esta iteración. |

## 5. Consumidores actuales de `/health`

- `frontend/src/hooks/useHealth.ts` — `useQuery` con `refetchInterval: POLL_INTERVAL_MS` (2000ms, `queryConfig.ts:1`). Consumido por `frontend/src/pages/SystemHealthPage.tsx`. **Poleo activo cada 2s.**
- `scripts/demo_narracion.py:194-202` (`verificar_health`) — un solo `GET /health` al cierre de una corrida de demo, timeout 5s, nunca lanza excepción (best-effort). No es poleo.
- Ningún consumidor en `agent/` (el agente no lo llama).
- Sin evidencia de monitoreo externo (no hay `.github/workflows`, ni configuración de Prometheus/health-check externo en el repo).

## 6. Recomendación de alcance para esta iteración

Dado que `/health` se polea cada 2s desde el dashboard, cualquier trabajo agregado a ese endpoint corre con esa cadencia — favorece mantener el handler liviano.

Priorizar, en orden:
1. **Tamaño de `eventos_crudos`** — ya es una query lista (`contar_eventos_crudos()`), cero desarrollo nuevo de acumulador. Único riesgo es el costo creciente de `COUNT(*)` sin retención, ya documentado como deuda conocida.
2. **Contador de errores Redis/Postgres** — acumulador simple, se apoya en puntos de captura de excepción que ya existen (`redis.exceptions.RedisError`, el `except` de `_con_fallback_postgres`). Bajo esfuerzo, alto valor operativo.
3. **Latencia de scoring** — mayor esfuerzo (instrumentación nueva en `hybrid_service.py`), pero es la única métrica con relación directa a RNF-01; sin ella, RNF-01 sigue "no verificable" indefinidamente.
4. **Eventos/seg** — dejar para una segunda iteración; ninguna de las auditorías ni RNF-01 lo exige directamente, y requiere la misma inversión (acumulador + ventana) que latencia sin estar atado a un requerimiento documentado.

Buffer del agente: fuera de alcance mientras `/health` sea un endpoint exclusivo del proceso API.

## 7. Recomendación de formato: extender `/health` vs. endpoint nuevo

Extender `/health` con más campos es viable para las métricas "baratas" (tamaño `eventos_crudos`, contador de errores) porque el poleo de 2s ya asume el mismo costo que el I/O actual de Redis/Postgres. Para latencia de scoring (que probablemente se quiera reportar como agregado — promedio móvil, percentiles, no solo la última muestra) conviene separar en un endpoint propio, `/health/metrics` o similar, poleado con menor frecuencia (o no poleado, solo consultado bajo demanda) — evita forzar cálculo de agregados estadísticos en cada refresco de 2s del dashboard cuando nadie los está mirando en tiempo real.

Recomendación: extender `/health` con lo barato (punto 6.1 y 6.2), agregar `/health/metrics` separado para latencia de scoring (punto 6.3) cuando se implemente. Mantiene `/health` liviano para su rol actual (indicador de salud poleado por el dashboard) y separa la responsabilidad de métricas de performance, que es un consumo distinto (probablemente puntual/diagnóstico, no parte del loop de 2s).

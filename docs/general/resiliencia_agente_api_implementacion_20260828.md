# Resiliencia agente↔API: implementación de buffer JSONL + dedup server-side

Fecha: 2026-08-28. Rama: `feature/resiliencia-agente-api` (creada desde `analysis/idempotencia-api-diagnostico`). Sesión de implementación a partir de dos diagnósticos read-only previos: `diagnostico_resiliencia_agente_conectividad.md` (lado agente) y `diagnostico_idempotencia_api.md` (lado API). No se reabre ninguna decisión de esos documentos.

## Parte 1 — Agente

### 1a. Retry ampliado en `ScoringClient._request()` — `agent/api_client.py:44-73`

Antes: solo reintentaba `requests.ConnectionError`. Ahora reintenta también `requests.Timeout` y respuestas 5xx (chequeadas por `status_code` después de la llamada, ya que un 5xx no es una excepción hasta que el llamador hace `raise_for_status()`). 4xx nunca reintenta — se devuelve tal cual, el `raise_for_status()` de `post_event`/`confirmar_accion`/`reset_uid` lo convierte en excepción para el llamador. Backoff exponencial + jitter sin cambios (`connect_retry_attempts`/`connect_retry_backoff_sec`, mismos defaults).

### 1b. Constantes y campos nuevos — `agent/config.py`

- `DEFAULT_EVENT_BUFFER_PATH = DEMO_ROOT / "event_buffer.jsonl"`
- `DEFAULT_BUFFER_TTL_HOURS = 3.0` — cubre una desconexión larga de demo sin, en la mayoría de los casos, cruzar una medianoche calendario (huecos de `is_backdated` en la API).
- `DEFAULT_BUFFER_MAX_EVENTS = 20000` — orden de magnitud "decenas de miles" que el diagnóstico de resiliencia estimó para una desconexión de horas al tope duro de `DEFAULT_MAX_EVENTS_PER_MINUTE=180`.
- Campos nuevos en `AgentConfig`: `event_buffer_path`, `buffer_ttl_hours`, `buffer_max_events`. Sin chequeo de containment en `validate()` — paridad intencional con `suspended_state_path`/`acl_backup_path`, que tampoco lo tienen.

### 1c. Nuevo módulo `agent/event_buffer.py`

- `append_event(path, event, max_events)`: descarta con log explícito si el buffer ya tiene `>= max_events` líneas; si no, append JSONL (`{"buffered_at": time.time(), "event": {...}}`).
- `flush_pending(path, client, ttl_hours)`: lee y ordena oldest-first, descarta por TTL vencido (log explícito), intenta reenviar, corta al primer fallo (deja ese registro y los siguientes pendientes), reescribe el archivo completo solo si algo cambió.

**Hallazgo no previsto en los diagnósticos**: `buffered_at` usa `time.time()` real, nunca `event["time"]`, porque `AgentConfig.hora_simulada` puede sellar los eventos con una hora simulada de demo — usar ese campo para decidir el TTL habría roto el TTL bajo esa simulación. Ninguno de los dos diagnósticos previos mencionó esta interacción.

### 1d. Wiring — `agent/main.py`

- `handle_signal()` gana un parámetro `cfg: AgentConfig`; en el `except requests.RequestException`, además de loguear, ahora llama `append_event(cfg.event_buffer_path, event, cfg.buffer_max_events)`.
- `flush_pending(...)` se llama una vez antes del primer `handle_signal` (arranque) y una vez por cada vuelta de `while True:`, antes de pollear los collectors — cumple "reintentar antes de procesar señales nuevas del ciclo".
- Todas las llamadas existentes a `handle_signal(...)` actualizadas para pasar `cfg`.

### 1e. `.gitignore`

Agregadas `suspended_procesos.json` y `event_buffer.jsonl` (bare filename) bajo una nueva sección "Agente PEP: estado local". No estrictamente necesario hoy (`DEMO_ROOT` por default vive fuera del repo), pero cubre el caso de `AGENT_DEMO_ROOT` apuntado dentro del repo.

## Parte 2 — API

### 2a. Nuevo módulo `api/app/scoring/dedup_service.py`

- `CAMPOS_HASH = ("uid", "time", "type", "params", "location", "role", "isLocalIP")` — exactamente los 7 campos de la Opción B del diagnóstico (excluye `id` y `uidType`).
- `compute_event_hash(event)`: SHA-256 sobre JSON canónico (`sort_keys=True, separators=(",", ":")`).
- `get_cached_response(hash_hex)` / `store_response(hash_hex, response)`: patrón "epoch-en-valor" (mismo que `notif_cooldown_activo`/`marcar_notif_cooldown` en `redis_state.py`), porque `_InMemoryRedis` no implementa `expire`/`ttl`/`setex`.
- `DEDUP_TTL_SECONDS = 6 * 3600` — 2x `DEFAULT_BUFFER_TTL_HOURS` del agente, margen de seguridad.

### 2b. Wiring — `api/app/scoring/routes.py:post_evento`

El hash se calcula y se chequea contra Redis **antes** de `get_artifacts()`/`process_event()`. Si hay respuesta cacheada, se devuelve tal cual sin invocar `process_event` — garantiza que un duplicado no llega a `update_state` ni a `write_evento_crudo`. Solo se cachea la respuesta de un evento procesado con éxito (un 400 no se cachea).

### 2c. Exclusión en `list_uids()` — `api/app/scoring/redis_state.py`

**Hallazgo no previsto en los diagnósticos**: sin este cambio, `scoring:dedup:{hash}` habría aparecido como uid fantasma en `list_uids()` y `load_state()` habría reventado con `WRONGTYPE` al hacer `GET` sobre una key que es un dedup blob, no un `UserScoringState`. Se agregó `DEDUP_KEY_PREFIX = "dedup:"` (definido en `redis_state.py`, no en `dedup_service.py`, para que `dedup_service` lo importe sin generar un import circular — `dedup_service` ya importa `get_redis_client` de `redis_state`) y la exclusión correspondiente en `list_uids()`.

### 2d. `RESERVED_UID_PREFIXES` — `api/app/scoring/schemas.py`

`("config:", "dedup:")` — paridad con el reservado ya existente para `"config:"`.

## Validación

| Ítem | Resultado |
|---|---|
| `py_compile` sobre todos los módulos tocados/nuevos | OK |
| Import real de `app.scoring.routes`/`dedup_service` (detecta ciclos que `py_compile` no vería) | OK, sin ciclo |
| Import real de `agent.main` | OK |
| `tsc`/build frontend | No aplica — sin cambios de contrato ni de campos expuestos, confirmado por inspección |
| `python scripts/run_regression_test.py` | **No se pudo ejecutar**: falla con `FileNotFoundError` sobre `reports/score_hibrido/ejemplos_decaimiento.csv`, un artefacto generado por notebook (`reports/` está en `.gitignore`, sin historial git para ese archivo) que no está presente en este checkout — gap de entorno preexistente, no causado por los cambios de esta sesión. No se pudo confirmar "el único mismatch conocido sigue siendo el único"; los cambios de esta sesión no tocan `_score_common.py` ni ningún módulo del core de scoring, así que el riesgo de regresión ahí es bajo, pero queda sin verificación directa. |
| Manual — corte de conectividad | OK: `ScoringClient` apuntado a un puerto cerrado agota reintentos (`ConnectTimeout` capturado como transitorio), el evento se bufferiza en JSONL; `flush_pending` contra la API real (levantada localmente con `SCORING_FAKE_REDIS=1`) lo reenvía y vacía el archivo. |
| Manual — 5xx vs 4xx | OK: stub HTTP local devolviendo 503 dos veces y 200 a la tercera → `_request` reintenta y converge (confirmado por log y por conteo de llamadas al server). Stub devolviendo 400 → 1 sola llamada, sin reintento, `HTTPError` propagada. |
| Manual — duplicado (`curl` mismo body 2 veces contra `POST /eventos`) | OK: segunda respuesta byte-a-byte idéntica a la primera (`diff` sin salida), `total_events` no se incrementó dos veces (quedó en 1 tras ambos POSTs). Un tercer evento genuinamente distinto sí incrementó `total_events` a 2, confirmando que el hash no bloquea eventos reales. `GET /usuarios` no muestra ningún uid fantasma `dedup:...`. |
| Manual — TTL de buffer | OK: registro con `buffered_at` forzado a 4h de antigüedad contra `ttl_hours=3.0` → descartado con `logger.warning` explícito, archivo queda vacío, sin intento de reenvío. |
| Manual — tope de tamaño del buffer | OK: `append_event` con `max_events=2`, 3er evento descartado con log explícito, archivo con exactamente 2 líneas. |
| Manual — sobrevive "reinicio" | OK: archivo JSONL escrito por una invocación de `append_event`, leído y vaciado por una invocación posterior e independiente de `flush_pending` (simulando arranque en frío) — mismo patrón que ejercitaría un reinicio real del proceso. |

## Hallazgos no previstos en los diagnósticos previos

1. **`hora_simulada` vs. reloj real para el TTL del buffer** (ver 1c arriba) — ninguno de los dos diagnósticos consideró que el `time` del evento puede ser simulado para demo.
2. **`list_uids()` necesita una exclusión nueva para el prefijo `dedup:`** (ver 2c arriba) — el diagnóstico de idempotencia no llegó a especificar la implementación al nivel de tocar `list_uids()`, solo mencionó "dónde debe vivir el chequeo de ya visto" como pregunta abierta.
3. **`run_regression_test.py` no ejecutable en este checkout** por un artefacto CSV generado por notebook ausente — gap de entorno, no relacionado con los cambios de esta sesión, pero deja ese ítem de validación sin poder correrse tal como se pidió.

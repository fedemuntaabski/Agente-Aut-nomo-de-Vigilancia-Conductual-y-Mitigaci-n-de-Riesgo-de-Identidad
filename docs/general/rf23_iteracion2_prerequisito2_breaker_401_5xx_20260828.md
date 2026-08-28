# RF 2.3, iteración 2, prerequisito 2 — circuit breaker 401/403 vs. 5xx/timeout

**Fecha**: 2026-08-28. **Rama**: `feature/agent-401-vs-5xx`, base `feature/agent-id-contrato` (= `feature/auth-tier-agente` + commit de `agent_id`, prerequisito 1 — verificado por diff antes de ramificar, sin divergencia). Sin commit de mi parte — a cargo del autor, según instrucción del autor.

## Contexto

`docs/general/diagnostico_auth_por_agente_parte2_20260828.md` (sección 2) diagnosticó que un 401/403 (key revocada) y un 5xx/timeout (servidor caído) producían el mismo log genérico y el mismo bufferizado/reintento indefinido en `agent/api_client.py`/`agent/main.py` — una revocación no dejaba ninguna señal distinguible, el operador no podía confirmar a distancia que surtió efecto. Quedó documentado como prerequisito (b), diferido explícitamente de la iteración 1 (que sólo implementó el tier `require_agent_key`, ver `docs/general/rf23_iteracion1_tier_agente_20260828.md`). Diseño confirmado por el autor en la sesión: estado del breaker compartido en `ScoringClient`, abre a N 401/403 consecutivos, cierra al primer 2xx, modo abierto degrada la cadencia de `flush_pending` sin descartar el buffer.

## Cambios

- **`agent/api_client.py`**: `AUTH_STATUS_CODES`/`es_error_auth()` a nivel módulo (helper reusado por `main.py`/`event_buffer.py`). `ScoringClient` gana `breaker_threshold` (configurable, default 3), `_consecutive_auth_failures` y `breaker_open` (estado, no configurables). Nuevo `_actualizar_breaker()`, invocado desde el único punto de paso de las 3 llamadas HTTP (`_request`, antes del `return resp` final) — cubre `post_event`/`confirmar_accion`/`reset_uid` sin tocar cada método. 2xx cierra (resetea contador, log `INFO` sólo si había estado que resetear); 401/403 incrementa y abre al llegar al umbral (log `ERROR` una sola vez, en la transición); cualquier otro status (4xx no-auth, 5xx tras agotar reintentos) no toca el estado. La rama `>=500` existente y `_esperar_reintento` quedan sin tocar.
- **`agent/config.py`** (no estaba en el pedido explícito, agregado porque es donde vive el patrón `DEFAULT_*`/`AgentConfig` que hace "fácil" la configurabilidad pedida): `DEFAULT_BREAKER_THRESHOLD=3` y `DEFAULT_BREAKER_POLL_INTERVAL_SEC=300.0`, con el razonamiento documentado inline (mismo criterio de transparencia que el resto de constantes de negocio del archivo). Campos nuevos en `AgentConfig`.
- **`agent/main.py`**: CLI `--breaker-threshold`/`--breaker-poll-interval` (mismo patrón que `--poll-interval`). `run()` construye `ScoringClient(..., breaker_threshold=cfg.breaker_threshold)`. El loop principal reemplaza la llamada incondicional a `flush_pending` por un gate: si el breaker está cerrado, corre cada ciclo (~1s) como siempre; si está abierto, sólo cuando pasaron `breaker_poll_interval_sec` (300s default) desde el último intento. Detección de filesystem/procesos y el `time.sleep(cfg.poll_interval_sec)` no se tocaron — el agente sigue vigilando localmente aunque la API esté inalcanzable, y el loop nunca termina por este camino (no se agregó ningún `raise`/`return`/`sys.exit`). `handle_signal` y `_confirmar_accion`: el `except requests.RequestException` ahora bifurca con `es_error_auth(exc)` — mensaje `ERROR` distinto para auth (menciona credencial revocada/inválida y `breaker_open`), mensaje genérico sin cambios para el resto. `confirmar_accion`/`reset_uid` no ganaron retry, siguen en "un solo intento".
- **`agent/event_buffer.py`** (toque mínimo, justificado — no estaba en el pedido y la instrucción era no tocarlo salvo necesidad real): `flush_pending` es uno de los 3 puntos reales que hoy caen en `except requests.RequestException` genérico (los otros 2 están en `main.py`), así que su log también se bifurca con `es_error_auth()`. TTL, tope de 20000 y la lógica de `stop_sending`/oldest-first quedan exactamente como estaban.
- **`CLAUDE.md`**: bullet de RF 2.3 (línea ~78) suma "Prerequisito 2 de iteración 2 ... implementado", apuntando al bullet de Resiliencia agente↔API (línea ~84), que ahora documenta la mecánica completa del breaker (umbral, intervalo de sondeo, razones de ambos valores, y el caveat sin resolver de que `post_event`/`confirmar_accion` autentican contra tiers de API key distintos del lado servidor aunque el agente sólo tenga una key configurada).

## Punto de diseño verificado por lectura de código, no asumido

`reset_uid()` es dead code confirmado (`docs/agente/arquitectura_agent.md:629`) — no tiene ningún caller real en el agente hoy. Por eso el diagnóstico original habla de 3 métodos pero sólo hay 3 puntos reales de `except` genérico a corregir (`handle_signal`, `_confirmar_accion`, `flush_pending`), no 4. Esto no es un hueco: como el hook del breaker vive en `_request` (compartido por los 3 métodos), `reset_uid` ya queda cubierto automáticamente si algún día se lo invoca, sin necesitar un 4º punto de logging que hoy no existe.

## Validación

### Tests existentes (regresión)

```
python -m pytest agent/tests/ -v
```
**37 passed** (31 preexistentes + 6 nuevos de `test_circuit_breaker.py`), 0 failures. Ninguno de los 31 tocaba `api_client.py`/`event_buffer.py`/las líneas modificadas de `main.py`, así que no había superficie de regresión esperada — confirmado sin roces.

### Test nuevo — `agent/tests/test_circuit_breaker.py` (mock de `session.request`, sin dependencias nuevas)

| Caso | Resultado |
|---|---|
| 3×401 consecutivos | `breaker_open is True` |
| 2×401 + 200 | nunca abre, contador vuelve a 0 |
| 3×401 (abre) + 200 | cierra, contador en 0 |
| 401 en `post_event`, `confirmar_accion` y `reset_uid` (1 cada uno) | mismo contador compartido, abre igual — confirma estado compartido entre los 3 métodos |
| 500 solo | no mueve el contador de auth, no abre |
| `es_error_auth()` sobre `HTTPError(401/403/500)`, `ConnectionError`, `Timeout` | distingue correctamente 401/403 del resto |

Los 6 pasaron.

### Smoke test con servidor real (no mock) — `http.server` local devolviendo 401×3 + 200×2

Script ad-hoc (no forma parte del repo, corrido desde el scratchpad de la sesión): servidor HTTP real en `127.0.0.1`, `ScoringClient` real contra él (sockets TCP reales, no mocks). Log observado:

```
ERROR - Circuit breaker ABIERTO: 3 respuestas 401 consecutivas (POST /eventos) - credencial revocada o invalida, no una caida transitoria de servidor
INFO - Circuit breaker cerrado (POST /eventos respondio 2xx): credencial valida de nuevo
llamada 1: fallo (401 ...), breaker_open=False
llamada 2: fallo (401 ...), breaker_open=False
llamada 3: fallo (401 ...), breaker_open=True
llamada 4: 200 OK, breaker_open=False, verdict={'nivel_sugerido': 'bajo', 'accion_id': 'alertar'}
llamada 5: 200 OK, breaker_open=False, verdict={...}
```
Abre exactamente en la 3ª llamada (umbral=3), log `ERROR` distinguido de auth, cierra en la 1ª respuesta 2xx posterior con log `INFO`, sin excepciones no manejadas. **Nota de harness**: la primera corrida (sin `Connection: close`) mostró un `ConnectionAbortedError` intermitente entre llamadas — artefacto conocido de `http.server` de la stdlib con keep-alive en Windows, no relacionado al breaker (una falla de conexión no es 401/403 ni 2xx, así que correctamente no tocó el estado — visible en que `breaker_open` no cambió en esa llamada). Se resolvió agregando `Connection: close` al cliente de prueba; no requiere ningún cambio en `agent/api_client.py`.

No se ejercitó el modo de sondeo de baja frecuencia de `agent/main.py` (el gate de `flush_pending` en `run()`) contra un servidor real — verificado por lectura de código y cubierto indirectamente por el estado `breaker_open` que expone `ScoringClient`, mismo mecanismo que consume el gate. Levantar el loop completo de `main.py` (colectores de filesystem/procesos reales) para un smoke test de extremo a extremo se consideró fuera de proporción para este alcance.

## Fuera de alcance (sin cambios)

- Prerequisito (a) (identidad de agente) ya resuelto en el commit base; prerequisito (c) (storage por-agente) no se tocó.
- Sin retry nuevo en `confirmar_accion`/`reset_uid`.
- Sin cambios en la API (`regla_piso`, `nivel_sugerido`, tiers de auth) — todo el cambio es agente-side (PEP).
- El caveat de tiers de key distintos entre `post_event`/`confirmar_accion` (documentado en `CLAUDE.md`) no se resuelve, sólo se deja anotado.

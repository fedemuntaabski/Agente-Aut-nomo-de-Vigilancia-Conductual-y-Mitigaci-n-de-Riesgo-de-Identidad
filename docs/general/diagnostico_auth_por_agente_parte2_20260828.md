# Diagnóstico auth por agente — parte 2 (cierre de 3 puntos abiertos)

**Fecha**: 2026-08-28
**Rama**: `analysis/auth-por-agente`
**Complementa**: `docs/general/diagnostico_auth_por_agente_20260828.md` (esquema de auth actual, mapa de endpoints, opciones de storage — no repetido acá, referenciar ese documento).

Solo lectura. Sin cambios de código, sin commit, sin push.

## 1. Identificación del agente en el payload — uid vs. agente/host, HOY

Confirmado leyendo `EventoIn` completo (`api/app/scoring/schemas.py:20-29`, cruzado contra `docs/general/relevamiento_validacion_esquema.md`, sección 1): los únicos 9 campos del contrato son `id`, `time`, `uid`, `uidType`, `type`, `params`, `location`, `role`, `isLocalIP`. **No existe ningún campo `host`/`agent_id`/`hostname` separado.** `uid` es el único identificador que viaja en el evento.

Distinción conceptual real hoy (no la deseable):
- `uid` es, por diseño de negocio (CLAUDE.md, glosario), el **usuario monitoreado** — la entidad sobre la que se calcula el score.
- Por construcción del agente (`agent/config.py:118-119`, `default_uid() = f"{platform.node()}-{getpass.getuser()}"`), hoy `uid` **también** codifica hostname+usuario del proceso que reporta — pero es una convención de default, no una garantía del contrato.
- El default es overrideable: los scripts de demo (`ensayo_demo_pep.py`, `demo_exfil.py`, `catalogo_acciones.py`, etc.) pasan `--uid` arbitrario sin relación con el host real que ejecuta el script. El contrato Pydantic no exige ni verifica ninguna correspondencia entre `uid` y "quién físicamente mandó este HTTP POST".

**Conclusión**: el contrato de evento, tal cual existe hoy, no tiene ninguna noción de "identidad de agente/host" independiente de `uid`. Cualquier diseño de key-por-agente que asuma "1 key por uid" estaría pisando un campo que es conceptualmente el usuario monitoreado, no el proceso que reporta — son la misma string hoy por convención de default, pero nada en el schema ni en la validación los mantiene atados. Introducir key-por-agente de forma consistente requeriría decidir explícitamente si se reutiliza `uid` (asumiendo la convención de facto como regla) o se agrega un campo nuevo — lo cual toca el contrato del evento, invariante marcada como frágil en CLAUDE.md ("no se cambia aisladamente del lado del agente").

## 2. Impacto del buffer de resiliencia ante revocación en caliente (401/403)

Confirmado leyendo `agent/api_client.py` (`_request`, `post_event`), `agent/main.py` (`handle_signal`), `agent/event_buffer.py` (`flush_pending`) completos.

- **`_request()` (`api_client.py:44-61`) solo reintenta 5xx** (`if resp.status_code >= 500 and attempt < attempts`) y `ConnectionError`/`Timeout`. Docstring explícito: *"4xx nunca reintenta: es un error de cliente"*. Un 401/403 devuelve la respuesta en el primer intento, sin backoff.
- El raise ocurre un nivel arriba: `post_event()` llama `resp.raise_for_status()` (líneas 81/87/97), que para 401/403 lanza `requests.HTTPError` (subclase de `requests.RequestException`).
- **`handle_signal()` (`main.py:171-176`) atrapa con `except requests.RequestException` genérico** — mismo bloque para `HTTPError` (401/403), `Timeout` y `ConnectionError`. No distingue: loguea `"No se pudo enviar el evento..."` y llama `append_event(...)` — **el evento con 401/403 se bufferiza a `event_buffer.jsonl` exactamente igual que uno con 5xx o timeout.**
- **Replay (`event_buffer.py:65-106`, `flush_pending`)**: mismo `except requests.RequestException` genérico. Si el reenvío falla, corta el flush de esa corrida (`stop_sending = True`, docstring confirma *"corta al primer envío fallido"*) y re-persiste los pendientes. Pero `flush_pending` se invoca de nuevo en cada ciclo del loop principal (`main.py:227,231`) — con una key permanentemente inválida, **los mismos eventos se reintentan indefinidamente, ciclo tras ciclo**, hasta que el TTL (default 3h, `event_buffer.py:86-93`) los descarta por vencimiento. El único mecanismo de corte es el TTL, no el tipo de error.
- **No hay ninguna clasificación permanente-vs-transitorio en el código.** 401/403 (key muerta/revocada, no va a cambiar solo) y 5xx/timeout (servidor caído, transitorio) producen el mismo log, el mismo buffering, el mismo comportamiento de replay — la única diferencia estructural es que 401/403 falla en el primer intento (sin pasar por el backoff de `_esperar_reintento`), pero el desenlace final es idéntico.

**Implicación para RF 2.3**: si se implementa revocación de key sin tocar esto, revocar la key de un agente comprometido no produce ninguna señal distinguible en los logs del agente respecto de "la API está caída" — un operador no puede diagnosticar a distancia si una revocación funcionó mirando el comportamiento del agente. Tampoco hay circuito corto: el agente sigue golpeando la API con la misma key muerta durante horas (hasta el TTL), generando tráfico inútil.

## 3. Costo de migración para scripts de RF2.2/RF2.4

Grep completo de `SCORING_ADMIN_KEY`/`SCORING_API_KEY` en todo el repo. Clasificación:

- **Scripts DB-only, sin HTTP, sin auth**: `scripts/backfill_hash_chain.py`, `scripts/verify_hash_chain.py` (SQLAlchemy directo a Postgres), `scripts/smoketest_jsonb_determinism.py` (sin red). **Cero impacto** ante cualquier cambio de esquema de auth.
- **`scripts/run_regression_test.py`** y **`scripts/ensayo_demo_pep.py`**: usan `fastapi.testclient.TestClient` (ASGI in-process, no HTTP real). El primero corre con las keys sin setear (documentado); el segundo lee `os.getenv("SCORING_ADMIN_KEY")` dinámicamente y solo setea el header si está presente. **Se adaptan solos** a un esquema nuevo mientras se siga leyendo vía env var.
- **Resto de scripts con HTTP real** (`simulator.py`, `simulate_day_pass.py`, `demo_umbrales_config.py`, `demo_exfil.py`, `caso_*.py`, `catalogo_acciones.py`): todos leen la key vía `os.getenv(...)` dinámico o `argparse` con default a env var. **Se adaptan solos**, sin cambio de código, mientras el nuevo esquema siga exponiéndose como env var legible en tiempo de ejecución.
- **Único hallazgo de riesgo real**: `scripts/ensayo_concurrencia_redis.py:24` — `ADMIN_KEY = os.getenv("SCORING_ADMIN_KEY", "ASD")`, con fallback **literal hardcodeado `"ASD"`** enviado como `X-API-Key` real en `POST /eventos` si la env var no está seteada. Si el esquema de auth cambia de formato (ej. keys ya no son strings simples, o `SCORING_ADMIN_KEY` deja de existir como env var global), este script fallaría silenciosamente enviando un valor sin sentido en vez de fallar rápido por falta de configuración.
- **`api/tests/test_hybrid_service_backdated.py:18-19`**: hardcodea `SCORING_API_KEY=""`/`SCORING_ADMIN_KEY=""` deliberadamente, para forzar el modo fail-open y poder testear sin fricción de auth. Esto **no se rompe** por un cambio de formato de key — se rompería únicamente si la migración además elimina el fail-open (lo cual sería deseable de por sí, pero rompe la asunción de este test puntual, a corregir en la misma sesión que remueva el fail-open).

**Conclusión**: costo de migración para RF2.2/RF2.4 es bajo. Un solo script (`ensayo_concurrencia_redis.py`, herramienta de stress-test, no ruta de producción) tiene un hardcode real a corregir; un test (`test_hybrid_service_backdated.py`) depende del fail-open actual, no del formato de la key. Ninguno de los dos es bloqueante para decidir el alcance de la migración.

## 4. Recomendación de alcance para la primera iteración

**Recomendación: (b) incremental — separar `POST /eventos` a su propio tier de auth primero, dejar key-por-agente propiamente dicha para una segunda iteración.**

Justificación, apoyada en los 3 puntos de arriba más lo ya confirmado en el diagnóstico previo:

1. **El sobre-privilegio de `POST /eventos` es un problema hoy, con 1 solo agente, independiente de cuántos agentes lleguen a existir.** Corregirlo (nuevo tier, ej. `require_agent_key` respaldado — a diferencia de hoy — por una env var realmente implementada del lado API, cerrando el gap de `SCORING_AGENT_KEY` señalado en el diagnóstico previo) es valor inmediato, bajo esfuerzo, sin prerequisito arquitectónico. No hace falta que existan múltiples agentes para que valga la pena.

2. **Key-por-agente real es prematura sin antes decidir qué identifica a un agente.** El punto 1 de este documento confirma que `uid` no es una identidad de agente confiable en el contrato actual — es el usuario monitoreado, atado a la identidad de host solo por convención de default, no por garantía. Diseñar key-por-agente sin resolver esto primero arriesga construir el primitivo equivocado (¿la key se ata a `uid`? ¿a un campo nuevo que rompe el contrato de evento, invariante frágil marcada en CLAUDE.md?). Esa decisión merece su propia sesión de diseño consciente, no apurarse dentro de esta iteración.

3. **El buffer de resiliencia (punto 2) hace que revocar hoy sea operativamente ciego.** Si key-por-agente (con revocación real) se implementa antes de arreglar la clasificación 401/403-vs-5xx en `agent/api_client.py`/`event_buffer.py`, una revocación exitosa va a verse en los logs exactamente igual que una caída de servidor — nadie va a poder confirmar a distancia que la revocación surtió efecto. Conviene resolver esto junto con o antes de la iteración 2 (key-por-agente), no en la iteración 1.

4. **El costo de migración de scripts (punto 3) es bajo en cualquiera de las dos direcciones** — no inclina la decisión, solo confirma que no hay un costo oculto grande esperando en RF2.2/RF2.4 que cambie el cálculo.

**Iteración 1 (próxima, alcance acotado)**: nuevo tier de auth para `POST /eventos`, separado de `require_admin_key`, implementando de una vez el `SCORING_AGENT_KEY` que el agente ya intenta leer pero que la API nunca reconoció. Sigue siendo una key global (no por-agente todavía) — solo corrige el nivel de privilegio, no la granularidad.

**Iteración 2 (sesión aparte, con el autor)**: key-por-agente real. Prerequisitos a resolver ahí, no antes: (a) decisión consciente sobre identidad de agente en el contrato (reusar `uid` vs. campo nuevo), (b) fix de clasificación de errores 401/403 en el agente para que la revocación sea observable, (c) diseño de storage (ya evaluado en el diagnóstico previo, opción híbrida Redis+Postgres como más alineada a convenciones existentes).

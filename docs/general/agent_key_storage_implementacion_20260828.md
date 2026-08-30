# RF 2.3, Iteración 2, Prerequisito 3 — storage key-por-agente (implementación)

Sesión de implementación sobre el diagnóstico previo, read-only
(`docs/general/diagnostico_agent_key_storage_20260828.md`, rama
`analysis/agent-key-storage`, sin código tocado). Cierra la Iteración 2
completa de auth por agente: Prerequisito 1 (`feature/agent-id-contrato`,
`agent_id` en el contrato), Prerequisito 2 (`feature/agent-401-vs-5xx`,
circuit breaker 401-vs-5xx) y este, Prerequisito 3 (storage real).

Rama `feature/agent-key-storage`, base `feature/agent-401-vs-5xx`. **Sin
commits** — quedan para el autor.

## Decisiones ya cerradas antes de implementar

Confirmadas por el autor a partir del diagnóstico, no reabiertas en esta
sesión:

1. Redis como fuente de verdad para el lookup en caliente, sin TTL —
   revocación explícita (`enabled=false` o `DEL`), nunca por expiración.
2. `require_agent_key` cambia la fuente de verdad pero conserva forma,
   status codes y wiring como `dependencies=[Depends(...)]` antes del
   parseo del body.
3. `SCORING_ADMIN_KEY` se mantiene fuera de Redis, bypass directo tal cual
   funciona hoy.
4. Sin validación cruzada de `agent_id` (header/body) contra el `agent_id`
   resuelto de la key — diferido.
5. Sin fallback legacy a `SCORING_AGENT_KEY` — volumen real de 2 hosts de
   prueba local no justifica dos caminos de auth conviviendo.
6. Aprovisionamiento por script CLI, no endpoint admin.
7. Tabla dedicada `historial_agent_keys`, no reusar `historial_politicas`.

## Qué se implementó

- **`api/app/scoring/redis_state.py`**: constante `AGENT_KEY_PREFIX =
  "agent_key:"` junto a `DEDUP_KEY_PREFIX` (mismo comentario-patrón: evita
  import circular con `auth.py`). `list_uids()` suma la exclusión
  `suffix.startswith(AGENT_KEY_PREFIX)` — sin esto, las entradas
  `scoring:agent_key:{hash}` aparecían como uid fantasma y `load_state()`
  reventaba con `WRONGTYPE` al hacer `GET` sobre una key que es un
  STRING JSON con schema distinto al de `UserScoringState`.

- **`api/app/scoring/auth.py`**: `require_agent_key` reescrito. Ya no arma
  una lista fija de 1-2 keys desde env vars — resuelve
  `sha256_hex(x_api_key)` contra `scoring:agent_key:{hash}` en Redis.
  - `_agent_key_lookup(raw_key)`: hashea, hace `GET`, devuelve el dict
    parseado o `None`.
  - `agent_key_configurada()`: ya no lee `SCORING_AGENT_KEY` — hace `SCAN`
    con early-exit sobre `scoring:agent_key:*` (vuelve `True` en el primer
    hit). Sigue expuesta para que `main.py` anuncie el fail-open al
    arrancar, mismo criterio que antes.
  - Orden de evaluación en `require_agent_key`: primero el bypass de admin
    (compara contra `SCORING_ADMIN_KEY` por env, sin tocar Redis — mismo
    costo que hoy para requests admin); después el lookup Redis si vino
    `x_api_key`; el fail-open real solo dispara si **no** hay admin key
    configurada **y** `agent_key_configurada()` da `False` — evita que
    "admin sin configurar" abra la puerta cuando sí hay agentes reales
    provisionados (bug que hubiera introducido copiar el fail-open viejo
    tal cual, que solo miraba env vars). Con `SCORING_STRICT_AUTH=1` en ese
    caso, sigue devolviendo `503`. Cualquier otro caso sin match (key sin
    entrada en Redis, o entrada con `enabled=false`) cae al mismo
    `raise HTTPException(401, ...)` final — mismo status code/mecanismo de
    siempre, confirmado que `agent/api_client.py` no necesita cambios
    (`AUTH_STATUS_CODES`/`_actualizar_breaker()` solo miran el status code
    de la respuesta, nunca el body).
  - Docstring del módulo actualizado — ya no describe el tier agente como
    "key global, no por-agente".

- **`api/app/scoring/main.py`**: el mensaje de warning de arranque que usa
  `agent_key_configurada()` (`_avisar_modos_degradados()`) se actualizó de
  texto — seguía mencionando `SCORING_AGENT_KEY` explícitamente, ya no es
  precisa esa referencia dado el cambio de semántica de esa función.

- **`api/app/scoring/sql/008_create_historial_agent_keys.sql`** (nueva —
  007 ya existía, `007_add_hash_chain_eventos_crudos.sql`, así que 008 era
  el próximo número libre): `id BIGSERIAL, agent_id TEXT NOT NULL, key_hash
  TEXT NOT NULL, accion TEXT NOT NULL ('alta'|'revocacion'), actor TEXT,
  created_at TIMESTAMPTZ DEFAULT now()`. Índices en `created_at DESC` y
  `agent_id`. Mismo patrón append-only + RLS-sin-políticas que
  `002`/`003`/`004`/`006`. **No aplicada contra Postgres real en esta
  sesión** (ver sección de bloqueo de red más abajo) — queda pendiente que
  el autor la corra.

- **`scripts/manage_agent_key.py`** (nuevo): mismo patrón de aislamiento
  que `backfill_hash_chain.py`/`verify_hash_chain.py` — no importa `api/`,
  `get_engine()` y conexión Redis propios (mismo `REDIS_URL`/default que
  `redis_state.py`). A diferencia de esos dos scripts sí necesita
  argumentos reales, así que usa `argparse` con 2 subcomandos en vez del
  `def main()` sin flags de los otros:
  - `alta <agent_id> [--label L] [--actor A]`: genera `raw_key =
    secrets.token_urlsafe(32)`, la hashea (SHA-256), `SET` en Redis sin TTL
    con `{"agent_id", "enabled": true, "created_at": iso8601 UTC,
    "label"}`, inserta fila `accion='alta'` en `historial_agent_keys`, e
    imprime la key en claro **una sola vez** con aviso de que va en la env
    var `SCORING_AGENT_KEY` del host correspondiente.
  - `revocar <agent_id> [--actor A]`: `SCAN` sobre `scoring:agent_key:*`
    (volumen 2 hosts, trivial sin índice secundario), filtra por
    `agent_id` + `enabled=True`, pone `enabled=false` preservando el resto
    del JSON, inserta fila `accion='revocacion'` por cada match. Sin
    matches habilitados → mensaje explícito y `exit(1)`, no falla en
    silencio.
  - Un solo script, no dos separados — alta y revocación son las dos
    transiciones de vida de la misma entidad, mismo par de conexiones;
    separarlos hubiera duplicado boilerplate sin ganar nada (a diferencia
    de backfill/verify, que son conceptualmente distintos: escritura vs.
    verificación read-only).

- **`CLAUDE.md`**: bullet "`SCORING_AGENT_KEY` / tier agente" ampliado con
  el cierre de Iteración 2 completa (storage, naming Redis, rol de
  `SCORING_ADMIN_KEY`, decisión de no-fallback, aprovisionamiento,
  `historial_agent_keys`, fix de `list_uids()`, validación cruzada
  diferida). El caveat sin resolver del bullet de resiliencia
  agente↔API (que hasta esta sesión decía "si iteración 2 completa emite
  keys distintas por tier, este supuesto habría que revisarlo") se
  actualizó: ahora sí hay keys individuales por host, y queda documentado
  que `confirmar_accion`/`reset_uid` siguen exigiendo `SCORING_ADMIN_KEY`
  del lado API — una agent key individual no les sirve, caveat que sigue
  sin resolverse en esta entrega.

## Validación corrida en esta sesión

- `pytest agent/tests` (desde `agent/`): **37 passed**, sin regresiones —
  incluye `test_circuit_breaker.py`, que sigue pasando sin tocar código de
  ese lado.
- `pytest api/tests` (desde `api/`): **5 passed, 1 failed**. El fallo
  (`test_hybrid_service_backdated.py`) es
  `TypeError: Client.__init__() got an unexpected keyword argument 'app'`
  — incompatibilidad preexistente entre `starlette==0.27.0` (su
  `TestClient` llama a `httpx.Client(app=...)`) y `httpx==0.28.1`
  (removió ese kwarg). No tiene relación con este cambio — ningún test
  existente ejercita `require_agent_key` directamente, y el fallo ocurre
  al construir el `TestClient`, antes de llegar a auth.
- `python scripts/run_regression_test.py`: mismo fallo exacto de
  `TestClient`, mismo motivo preexistente — no llegó a ejercitar el score.

## Bloqueo: el E2E de punta a punta pedido no se pudo correr en esta sesión

El pedido incluía provisionar una key real, confirmar `200`/`401` reales
contra `POST /eventos`, y confirmar el circuit breaker abriendo contra el
flujo real (no el mock de `test_circuit_breaker.py`). Se intentó y **no
fue posible desde este entorno**:

- Redis real (Upstash, `rediss://...@caring-caiman-181890.upstash.io:6379`,
  confirmado por `.env`, `SCORING_FAKE_REDIS=0`): `ConnectionResetError`
  durante el handshake SSL.
- Postgres real (Supabase, `aws-1-sa-east-1.pooler.supabase.com:5432`):
  timeout de conexión.

Ambos fallan por separado con errores de red distintos (no de
credenciales ni de config) — indica que este sandbox no tiene salida de
red hacia esos hosts, no un problema del `.env` ni del código nuevo.

### Cómo correrlo (para el autor, con red real)

```
python scripts/manage_agent_key.py alta agente-prueba-e2e --label "verificacion prerequisito 3"
# copiar la key impresa (se muestra una sola vez)

# levantar la API (uvicorn app.scoring.main:app) y hacer:
# POST /eventos con header X-API-Key: <key impresa> -> esperar 200

python scripts/manage_agent_key.py revocar agente-prueba-e2e

# repetir el mismo POST /eventos con la misma key -> esperar 401

# apuntar un ScoringClient real (o el agente completo, agent/main.py)
# contra la API con esa key revocada, 3 llamadas consecutivas
# (DEFAULT_BREAKER_THRESHOLD=3) -> confirmar log "Circuit breaker ABIERTO"
# y que flush_pending pasa a cadencia de 300s.
```

También falta correr manualmente
`api/app/scoring/sql/008_create_historial_agent_keys.sql` contra Postgres
antes de todo esto (el script de aprovisionamiento asume que la tabla ya
existe, mismo criterio que el resto de migraciones del repo — sin
Alembic, ejecución manual una sola vez).

## Qué queda fuera de esta entrega (sin cambios respecto al diagnóstico)

- Validación cruzada `agent_id` (header/body) vs. `agent_id` resuelto de
  la key.
- `confirmar_accion`/`reset_uid` siguen en `require_admin_key` — una agent
  key individual no alcanza para esas dos llamadas (caveat documentado en
  `CLAUDE.md`, no resuelto).
- Incompatibilidad `starlette`/`httpx` que rompe `api/tests` y
  `run_regression_test.py` enteros — preexistente, no generada por esta
  sesión, no arreglada (fuera del alcance pedido).

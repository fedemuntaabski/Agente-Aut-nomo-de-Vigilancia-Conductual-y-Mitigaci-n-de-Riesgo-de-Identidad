# Diagnóstico: storage de key-por-agente (RF 2.3, Iteración 2, Prerequisito 3)

Rama: `analysis/agent-key-storage`, base `feature/agent-401-vs-5xx`. Diagnóstico read-only, sin cambios de código.

## Contexto

Último prerequisito antes de implementar key-por-agente de punta a punta (RF 2.3, Iteración 2). Prerequisitos previos:

- **Prerequisito 1** (`feature/agent-id-contrato`): `agent_id` existe como campo separado de `uid`, viaja dentro de `params` del evento (`EventFactory.build()` en `agent/collectors.py:401-425`), sin tocar `EventoIn` (`schemas.py`).
- **Prerequisito 2** (`feature/agent-401-vs-5xx`): circuit breaker en `agent/api_client.py` que distingue 401/403 (credencial muerta, abre breaker) de 5xx/timeout (transitorio, reintenta).

Diseño confirmado por el autor: **opción híbrida** — Redis para el lookup en caliente (revocación inmediata sin reiniciar la API) + Postgres solo para el log de alta/revocación (mismo rol que `historial_politicas` cumple hoy para cambios de config, pero como tabla dedicada — ver punto 4).

## 1. Qué cambia en `auth.py` / qué se conserva

`require_agent_key` hoy (`api/app/scoring/auth.py:71-87`):

```python
def require_agent_key(x_api_key: str | None = Header(default=None)) -> None:
    valid = [key for key in (_configured("SCORING_AGENT_KEY"), _configured("SCORING_ADMIN_KEY")) if key]
    if not valid:
        if strict_auth_enabled():
            raise HTTPException(status_code=503, detail=(
                "Autenticacion estricta activa: definir SCORING_AGENT_KEY o SCORING_ADMIN_KEY"
            ))
        return
    if x_api_key and any(hmac.compare_digest(x_api_key, key) for key in valid):
        return
    raise HTTPException(status_code=401, detail="API key de agente inválida o ausente")
```

Arma lista de keys configuradas y compara con `hmac.compare_digest`. Fail-open si ninguna key está seteada (salvo `SCORING_STRICT_AUTH=1` → `503`); `401` si no matchea.

- **Cambia**: la comparación deja de ser "¿matchea contra 1-2 valores fijos en memoria?" y pasa a ser un lookup — "¿existe una entrada habilitada en Redis cuyo hash coincida con esta key?". La función deja de ser puramente sincrónica-sin-IO; necesita `redis_state`/cliente Redis dentro de la dependency.
- **Se conserva tal cual**: patrón fail-open/`SCORING_STRICT_AUTH`, status codes (`401` sin key válida, `503` si `SCORING_STRICT_AUTH=1` sin nada configurado), uso de `Header(default=None)` para `X-API-Key`, y enganche como `dependencies=[Depends(require_agent_key)]` a nivel de ruta en `POST /eventos` (`routes.py:125`) — no requiere convertirse en parámetro de función ni moverse después del parseo del body.
- `SCORING_ADMIN_KEY` como superset: puede conservarse como bypass total (sigue funcionando igual, sin pasar por Redis) o migrarse también a una entrada Redis — a decidir en implementación real.

## 2. Transmisión de identidad — recomendación

**Recomendación: opción (a) — la key en sí es el identificador único.** Redis: `hash(key) → agent metadata`, sin header nuevo.

Justificación:

- `require_agent_key` está declarado en `dependencies=[...]` del decorador, resuelto por FastAPI vía `Header(...)` puro, **antes** de que `EventoIn` (el body) se parsee — confirmado en el flujo real de `POST /eventos` (`routes.py:125-143`). Si la identificación dependiera de `agent_id` (header nuevo o body), la autenticación dejaría de ser un dependency puro basado en headers y tendría que moverse dentro del endpoint, después del parseo — cambio de arquitectura innecesario.
- `agent_id` hoy es dato **no autenticado**: viaja en `params` sin validación cruzada contra la key (confirmado — ningún punto en `routes.py`/`schemas.py` extrae o valida `params.agent_id`). Usarlo para decidir contra qué entrada Redis resolver sería confiar en una claim del cliente para seleccionar la credencial contra la que se lo va a autenticar — orden lógico invertido. La key autentica por sí sola; qué agente es, se **deriva** de la key, no se declara aparte.
- Menos superficie de cambio: el agente ya manda `X-API-Key` en cada request (`agent/api_client.py:49-52`, header fijo de `Session`); no hace falta segundo header ni mantenerlo sincronizado.
- No impide validación cruzada **opcional y no bloqueante**: una vez autenticada la key y resuelto su `agent_id` real desde Redis, el endpoint puede comparar ese valor contra `params.agent_id` (después de parsear el body) y solo loguear/flaggear mismatch como señal de auditoría — sin bloquear el request. Evaluar en implementación real si vale la pena; no es necesario para que el mecanismo de auth funcione.

## 3. Naming Redis propuesto

Patrones existentes (namespace `scoring:`), relevados en `redis_state.py`, `config_store.py`, `dedup_service.py`:

| Key / patrón | TTL | Mecanismo |
|---|---|---|
| `scoring:{uid}` | sin TTL | — |
| `scoring:{uid}:eventos` | sin TTL, acotada por tamaño | `LTRIM` |
| `scoring:{uid}:notif_cooldown` | lógico | epoch-en-valor |
| `scoring:dedup:{hash_sha256}` | 6h | epoch-en-valor |
| `scoring:config:*` | sin TTL | — |

El wrapper `_InMemoryRedis` (activado con `SCORING_FAKE_REDIS=1`) **no soporta `expire` nativo** — ningún método `expire()` implementado. Todo TTL real en el proyecto usa epoch-en-valor (timestamp de expiración guardado dentro del valor, comparado en lectura), patrón a replicar si hiciera falta expiración (no debería aplicar acá: revocación de agente es explícita, no por tiempo).

Propuesta: **`scoring:agent_key:{sha256_hex(key)}`** → STRING JSON `{"agent_id": str, "enabled": bool, "created_at": iso8601, "label": str|None}`. Sin TTL (persiste hasta revocación explícita — `enabled=false` o `DEL`). Nunca se guarda la key en claro, solo su hash.

**Ojo con `list_uids()`** (`redis_state.py:254-300`): hace `SCAN scoring:*` y excluye por prefijo/sufijo conocido (`CONFIG_KEY_PREFIX="config:"`, `EVENTOS_KEY_SUFFIX`, `NOTIF_COOLDOWN_KEY_SUFFIX`, `DEDUP_KEY_PREFIX="dedup:"`). Hace falta sumar `AGENT_KEY_PREFIX="agent_key:"` a esa lista de exclusión o las entradas de key-por-agente contaminarían el listado de uids.

## 4. Tabla de log — dedicada, no reusar `historial_politicas`

`historial_politicas` (`002_create_historial_politicas.sql`):

```sql
CREATE TABLE IF NOT EXISTS historial_politicas (
    id          BIGSERIAL PRIMARY KEY,
    form        TEXT NOT NULL,
    actor       TEXT,
    before_json JSONB,
    after_json  JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

`form` es texto libre — mecánicamente genérica — pero conceptualmente es el log de **cambios de política/config** (`umbrales`/`acciones`/`reentrenamiento`/`aprendizaje`), escrita desde `POST /config/auditoria` (`write_audit_entry`, `history_store.py:166-195`), disparada por el frontend tras cualquier `PUT /config/*`.

Precedente directo ya documentado en `CLAUDE.md`: `historial_reentrenamientos` se creó como **tabla dedicada nueva**, no como fila de `historial_politicas`, justificación explícita: "mismo patrón que `historial_politicas` pero concepto separado — esa es auditoría de cambios de config, esta es el registro de que un reentrenamiento real ocurrió". Alta/revocación de key de agente es la misma clase de decisión: no es cambio de config vía dashboard, es evento de ciclo de vida de credencial, con actor propio (probablemente CLI/script de aprovisionamiento, no el dashboard) y trigger propio.

Propuesta — tabla nueva `historial_agent_keys`, mismo patrón append-only + RLS-sin-políticas que `002`/`003`/`004`/`006`:

```sql
CREATE TABLE IF NOT EXISTS historial_agent_keys (
    id          BIGSERIAL PRIMARY KEY,
    agent_id    TEXT NOT NULL,
    key_hash    TEXT NOT NULL,      -- hash, nunca la key en claro
    accion      TEXT NOT NULL,      -- 'alta' | 'revocacion'
    actor       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_historial_agent_keys_created_at ON historial_agent_keys (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_historial_agent_keys_agent_id ON historial_agent_keys (agent_id);
ALTER TABLE historial_agent_keys ENABLE ROW LEVEL SECURITY;
```

A definir en implementación real, no en este diagnóstico.

## 5. Enganche con el breaker — confirmado

Con el cambio de lookup, si la key no resuelve (hash sin entrada, o entrada con `enabled=false`), `require_agent_key` sigue el mismo camino que hoy toma "no matchea ninguna key configurada" → `raise HTTPException(status_code=401, ...)`. Mismo status code, mismo mecanismo (`HTTPException` de FastAPI, no excepción no manejada).

Del lado agente, `AUTH_STATUS_CODES = frozenset({401, 403})` (`agent/api_client.py:22`) y `_actualizar_breaker()` (líneas 98-119) ya tratan cualquier 401 igual, sin importar si vino de "key nunca configurada" o "key revocada en Redis" — el circuit breaker del prerequisito 2 detecta la revocación correctamente **sin cambios de su lado**.

## 6. Retrocompatibilidad / migración

`SCORING_AGENT_KEY` puede conservarse como fallback "legacy" durante la transición: si el hash de la key entrante no resuelve en Redis, caer al chequeo actual contra `SCORING_AGENT_KEY`/`SCORING_ADMIN_KEY` (comportamiento de hoy, sin romper nada existente) antes de devolver 401. Permite migrar agentes uno por uno a key individual sin ventana de corte total.

**Costo real (cuántos hosts dependen de la key compartida hoy)**: no es dato derivable del código. **Pregunta abierta para el autor** antes de decidir si conviene migración gradual con fallback, o si el volumen es tan bajo (ej. único host de demo) que conviene migrar todo de una vez y retirar `SCORING_AGENT_KEY` directamente. Confirmar antes de implementación real.

## 7. Lado agente — qué cambia si cada uno tiene su propia key

- `agent/config.py:52` (`DEFAULT_API_KEY_ENV = "SCORING_AGENT_KEY"`) y líneas 158-160 (`default_factory` de `api_key` en `AgentConfig`, hoy `os.getenv(DEFAULT_API_KEY_ENV) or os.getenv("SCORING_ADMIN_KEY")` — una única env var global, sin relación a `uid`/`agent_id`) — punto central si la key pasa a ser individual por host.
- `agent/api_client.py:37` (`api_key` como campo único del dataclass `ScoringClient`) y `__post_init__` (líneas 49-52, la key se fija una única vez como header de `Session`) — el diseño ya asume "una key por proceso/instancia", coherente con que cada agente (un proceso, un host) tenga la suya sin cambiar esta estructura.
- Circuit breaker (comentario explícito en líneas 41-43 de `api_client.py`: *"una sola key por proceso, un 401/403 en cualquiera de los 3 es la misma señal de credencial muerta"*) ya diseñado sobre esa premisa — no requiere cambios si la granularidad sigue siendo un cliente = una key.
- Los 3 métodos públicos (`post_event`, `reset_uid`, `confirmar_accion`) comparten `self._session` y por lo tanto la misma key — confirmado que no hay forma de variar la key por request sin tocar código.
- Sigue siendo viable como **env var por host** (`SCORING_AGENT_KEY` distinta en cada máquina) sin aprovisionamiento automático — mecanismo de override ya existe (`--api-key` en `agent/main.py:87-88`). Aprovisionamiento/rotación automatizados no están cubiertos hoy y quedarían fuera de este prerequisito salvo que el autor los pida explícitamente.

## Resumen — qué falta decidir antes de implementar

1. Confirmar con el autor el volumen real de hosts/agentes activos (punto 6) — determina si el fallback legacy vale la pena o es sobre-ingeniería para un solo host de demo.
2. Confirmar si `SCORING_ADMIN_KEY` como superset se mantiene fuera de Redis (bypass directo) o se migra también a una entrada Redis.
3. Decidir si la validación cruzada opcional `agent_id` (header/body) vs. `agent_id` resuelto de la key (punto 2) se implementa en esta entrega o queda documentada como mejora futura.
4. Definir el mecanismo de aprovisionamiento real de las entradas `scoring:agent_key:{hash}` (script CLI vs. endpoint admin nuevo) — no cubierto en este diagnóstico.

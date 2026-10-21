# 03 · API: endpoints y seguridad

> Generado el 2026-10-21, solo lectura (rama `estudio/defensa-27-10`, base `8e70724`). Todo `ruta:línea` apunta al código local actual, **no necesariamente a lo desplegado en la EC2** (`b499fa3`; ver `01_mapa_del_repo.md` §6).
> «NO ENCONTRADO» = lo busqué y no está. «Por lectura de código» = no medido.
> Ruta base de la API: `api/app/scoring/`. Todos los endpoints viven en `routes.py` (un único `APIRouter`, incluido en `main.py:149`).

---

## 1. Todos los endpoints

### 1.1 Conteo

| Nivel | Cantidad | Dependencia FastAPI | Credencial (header `X-API-Key`) |
|---|---|---|---|
| Público | **4** | ninguna | ninguna |
| Consulta | **16** | `require_api_key` (`auth.py:145`) | `SCORING_API_KEY`, `SCORING_ADMIN_KEY` o token de sesión de cualquier rol |
| Administración | **12** | `require_admin_key` (`auth.py:239`) | `SCORING_ADMIN_KEY` o token de sesión con rol `admin` |
| Agente | **2** | `require_agent_key` (`auth.py:166`) | key individual de agente (hash en Redis); `SCORING_ADMIN_KEY` solo si **no** hay modo estricto |
| **Total** | **34** | | |

Además FastAPI publica `/docs`, `/redoc` y `/openapi.json` salvo que `SCORING_DISABLE_DOCS=1` (`main.py:120-128`); no se cuentan como endpoints de negocio.

### 1.2 Tabla completa

La columna «Línea» es la del decorador `@router.…` en `routes.py`. «Entrada» = body (B), query (Q) o path (P). Los esquemas están en `schemas.py` (línea de la clase entre paréntesis cuando es útil).

| # | Método y ruta | Nivel | Entrada | Salida (`response_model`) | Función · línea |
|---|---|---|---|---|---|
| 1 | `POST /eventos` | agente | B `EventoIn` (`schemas.py:21`) | `EventoScoreOut` (`:79`) | `post_evento` · `routes.py:207` |
| 2 | `POST /usuarios/{uid}/confirmar-accion` | agente | P `uid`; B `ConfirmarAccionIn` (`:407`) | `ConfirmarAccionOut` (`:421`) | `confirmar_accion` · `:296` |
| 3 | `GET /usuarios/{uid}/score` | consulta | P `uid` | `EventoScoreOut` | `get_score` · `:231` |
| 4 | `GET /usuarios/{uid}/eventos-recientes` | consulta | P `uid` | `EventosRecientesOut` (`:190`) | `get_eventos_recientes` · `:372` |
| 5 | `GET /usuarios/{uid}/historial` | consulta | P `uid`; Q `desde`, `hasta`, `limit` (1–365, def. 90) | `HistorialScoresOut` (`:166`) | `get_historial_usuario` · `:381` |
| 6 | `GET /usuarios/historial` | consulta | Q `limit` (1–1000, def. 500) | `UsuariosHistorialOut` (`:147`) | `list_usuarios_historial` · `:402` |
| 7 | `GET /usuarios` | consulta | Q `limit` (1–200, def. 50), `offset` | `UsuariosListOut` (`:136`) | `list_usuarios` · `:410` |
| 8 | `GET /config/umbrales` | consulta | — | `UmbralesConfig` (`:195`) | `get_config_umbrales` · `:440` |
| 9 | `GET /config/acciones` | consulta | — | `AccionesConfig` (`:235`) | `get_config_acciones` · `:472` |
| 10 | `GET /config/reentrenamiento` | consulta | — | `ReentrenamientoConfig` (`:250`) | `get_config_reentrenamiento` · `:488` |
| 11 | `GET /config/reentrenamiento-log` | consulta | Q `limit` (1–200, def. 50) | `ReentrenamientoLogListOut` (`:332`) | `get_reentrenamiento_log` · `:534` |
| 12 | `GET /config/drift-alerts` | consulta | Q `limit` (1–200, def. 50) | `DriftAlertListOut` (`:354`) | `get_drift_alerts` · `:555` |
| 13 | `GET /config/eventos` | consulta | — | `EventosConfig` (`:271`) | `get_config_eventos` · `:581` |
| 14 | `GET /config/aprendizaje` | consulta | — | `AprendizajeConfig` (`:278`) | `get_config_aprendizaje` · `:598` |
| 15 | `GET /config/iam` | consulta | — | `IAMConfig` (`:452`) | `get_config_iam` · `:634` |
| 16 | `GET /config/notificaciones` | consulta | — | `NotificacionesConfig` (`:287`) | `get_config_notificaciones` · `:663` |
| 17 | `GET /config/auditoria` | consulta | Q `limit` (1–200, def. 50) | `AuditoriaListOut` (`:309`) | `get_config_auditoria` · `:681` |
| 18 | `GET /health/metrics` | consulta | — | `HealthMetrics` (`:385`) | `health_metrics` · `:782` |
| 19 | `POST /usuarios/{uid}/reset` | admin | P `uid` | `ResetOut` (`:397`) | `reset_usuario` · `:324` |
| 20 | `DELETE /usuarios/{uid}` | admin | P `uid` | 204 sin cuerpo (404 si no hay estado ni historial) | `delete_usuario` · `:331` |
| 21 | `POST /admin/reload-artifacts` | admin | — | `ReloadArtifactsOut` (`:402`) | `post_reload_artifacts` · `:353` |
| 22 | `PUT /config/umbrales` | admin | B `UmbralesPutIn` (`:217`, acepta `acciones`/`notif_niveles`) | `UmbralesConfig` | `put_config_umbrales` · `:446` |
| 23 | `PUT /config/acciones` | admin | B `AccionesConfig` | `AccionesConfig` | `put_config_acciones` · `:477` |
| 24 | `PUT /config/reentrenamiento` | admin | B `ReentrenamientoConfig` | `ReentrenamientoConfig` | `put_config_reentrenamiento` · `:497` |
| 25 | `POST /config/reentrenamiento-log` | admin | B `ReentrenamientoLogEntryIn` (`:314`) | `ReentrenamientoLogEntryIn` (eco) | `post_reentrenamiento_log` · `:521` |
| 26 | `PUT /config/eventos` | admin | B `EventosConfig` | `EventosConfig` | `put_config_eventos` · `:586` |
| 27 | `PUT /config/aprendizaje` | admin | B `AprendizajeConfig` | `AprendizajeConfig` | `put_config_aprendizaje` · `:603` |
| 28 | `PUT /config/iam` | admin | B `IAMConfig` | `IAMConfig` | `put_config_iam` · `:639` |
| 29 | `POST /config/iam/probar` | admin | — | `IAMProbarOut` (`:467`) | `post_config_iam_probar` · `:655` |
| 30 | `PUT /config/notificaciones` | admin | B `NotificacionesConfig` | `NotificacionesConfig` | `put_config_notificaciones` · `:668` |
| 31 | `GET /health` | público | — | `HealthStatus` (`:359`) | `health` · `:737` |
| 32 | `GET /health/ready` | público | — | `ReadinessStatus` (`:377`); **503** si artefactos o Redis fallan | `health_ready` · `:761` |
| 33 | `POST /auth/login` | público | B `LoginIn` (`:428`) | `LoginOut` (`:433`: `role`, `api_key` = token) | `login` · `:796` |
| 34 | `POST /auth/logout` | público | header `X-API-Key` | 204 siempre | `logout` · `:810` |

**Cuentas** (verificadas con `grep` de `@router.*` sobre `api/app`): consulta = filas 3–18 (16), admin = 19–30 (12), agente = 1–2, público = 31–34. Total 34.

### 1.3 Observaciones sobre los endpoints

- `GET /health` es público y devuelve el detalle de artefactos, `redis_modo` y contadores de error (`routes.py:747-758`). Lo consumen dashboard y scripts; no se cambió a propósito (`routes.py:763-769`).
- `POST /auth/logout` es público y responde 204 aunque el token no exista (`routes.py:810-817`): no revela si el token era válido.
- `POST /usuarios/{uid}/reset` y `DELETE` **no borran** las claves de dedup del uid (`routes.py:324-350` solo llama `reset_state`, `delete_recent_events`, `delete_notif_cooldown`, `delete_historial`). Un evento idéntico (mismo `time`) reenviado dentro de las 6 h después de un reset devuelve la respuesta cacheada. Por lectura de código; los eventos reales del agente llevan hora distinta, así que es un detalle de scripts de demo.
- Ningún endpoint tiene límite de tasa ni bloqueo por intentos fallidos: `grep -iE "slowapi|rate.?limit|throttl|lockout"` sobre `api/app` → **NO ENCONTRADO**. `POST /auth/login` admite fuerza bruta sin freno (con las contraseñas largas que exige el despliegue, el riesgo es bajo, pero no hay defensa).
- CORS: métodos `GET/POST/PUT/DELETE`, headers `*`, orígenes de `SCORING_CORS_ORIGINS` (default `http://localhost:5173`) (`main.py:130-136`).

---

## 2. Autenticación

Archivo: `api/app/scoring/auth.py`. Header único `X-API-Key` para los tres tiers; el token de sesión del dashboard viaja por el mismo header (`auth.py:3-17`).

### 2.1 Claves de agente (key por agente)

**Dónde se guardan** (`auth.py:97-103`): Redis, clave `scoring:agent_key:{sha256_hex(key)}`, valor JSON:

```json
{"agent_id": "...", "uids": ["..."], "enabled": true, "created_at": "ISO8601", "label": null}
```

Sin TTL: la revocación es explícita. La key en claro **nunca** se guarda, solo su hash (`scripts/manage_agent_key.py:83`).

**Cómo se generan** (`scripts/manage_agent_key.py:81-103`):

```python
raw_key = secrets.token_urlsafe(32)                       # 256 bits de entropía
key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
r.set(f"{AGENT_KEY_REDIS_PREFIX}{key_hash}", json.dumps(entry))
_log_historial(agent_id, key_hash, "alta", actor or getpass.getuser())
```

La key en claro se imprime una sola vez (`:100-101`). El alta exige `--uid` (repetible) (`:137`). El script abre su **propia** conexión a Redis y Postgres: no importa `api/` (`:61-65`, `:55-58`) — es la excepción documentada a «solo la API escribe en Redis/Postgres».

**Cómo se revocan** (`manage_agent_key.py:106-128`): `SCAN` de `scoring:agent_key:*`, y para cada entrada habilitada del `agent_id` pone `enabled=false` y registra `"revocacion"` en `historial_agent_keys`. Es inmediata: `require_agent_key` consulta Redis en cada request, sin cache (`auth.py:188-191`).

**Cómo se ligan a `agent_id` y `uids`** (`auth.py:209-236`, `autorizar_agente`), llamada en `routes.py:215` (antes del dedup) y `routes.py:309`:

| Condición | Respuesta |
|---|---|
| La entrada no tiene lista `uids` (key vieja) | **403** «volver a dar de alta con --uid» (`:220-228`) |
| `params.agent_id` del evento ≠ `agent_id` de la key (incluye evento sin `agent_id`) | **403** «agent_id del evento no corresponde a la key» (`:229-233`) |
| `uid` del evento no está en `uids` | **403** «uid no autorizado para esta key de agente» (`:234-236`) |
| Entrada `None` (pasó por admin key o fail-open) | no se restringe (`:216-217`) |

`confirmar-accion` solo valida `uid` (no tiene `agent_id`) (`routes.py:309`).

### 2.2 Cuándo 401, 403, 503

| Tier | Sin key / key inválida | Otro caso | Fuente |
|---|---|---|---|
| Consulta | **401** «API key inválida o ausente» | **503** en modo estricto si no hay `SCORING_API_KEY` ni `SCORING_ADMIN_KEY` | `auth.py:145-163` |
| Agente | **401** «API key de agente inválida o ausente» (también si `enabled=false`) | **403** de `autorizar_agente` (tabla de arriba); **403** si es la admin key y hay modo estricto; **503** estricto sin admin key ni agent keys | `auth.py:166-203` |
| Administración | **403** «Se requiere key de administrador» (sin key, key inválida **o token de operador**) | **503** estricto sin `SCORING_ADMIN_KEY` | `auth.py:239-254` |
| Login | **401** genérico «Usuario o contraseña inválidos» (no distingue usuario inexistente de contraseña mala) | — | `routes.py:804-806` |

Nota importante para el jurado: en el tier admin el rechazo es **403, no 401**; solo los tiers consulta y agente devuelven 401. CLAUDE.md dice «token vencido o cerrado → 401» sin distinguir tiers: eso vale para endpoints de consulta; en uno de administración un token vencido da 403 (`auth.py:252-254`). El dashboard vuelve a `/login` ante 401 (`e989cd4`, `frontend/src/api/client.ts`), por lo que un token vencido en un `PUT /config/*` se ve como 403.

Comparaciones de keys en tiempo constante, sobre bytes para tolerar no-ASCII sin devolver 500 (`auth.py:59-62`).

### 2.3 Claves fijas y modo estricto

- `SCORING_API_KEY` (dashboard/lectura), `SCORING_ADMIN_KEY` (admin, superset de las otras) vienen de variables de entorno (`auth.py:65-67`, `:74-82`).
- **Fail-open**: si no hay ninguna key configurada del tier, el tier pasa sin validar (`auth.py:149-158` consulta; `:243-249` admin; `:192-202` agente: solo si no hay `SCORING_ADMIN_KEY` **y** ninguna agent key en Redis, `agent_key_configurada()` `:85-94`). `main.py:60-68` lo anuncia con WARNING al arrancar.
- **Modo estricto** `SCORING_STRICT_AUTH=1` (`auth.py:70-71`): cambia el fail-open por **503**, y además:

| Pregunta | Respuesta |
|---|---|
| ¿El modo estricto rechaza la clave de admin en los endpoints del agente? | **Sí.** `require_agent_key` devuelve **403** «Modo estricto: los endpoints del agente no aceptan la clave de administración» (`auth.py:179-186`). Aplica a `POST /eventos` y `confirmar-accion`. Sin estricto (local) la admin key pasa y devuelve `None`, saltando `autorizar_agente` (`:187`). |
| ¿Y para los demás endpoints? | La admin key sigue aceptada en consulta (`:159-160`) y admin (`:250-251`). |
| ¿Qué pasa con el login en estricto? | `authenticate` rechaza `admin` si no hay `SCORING_ADMIN_KEY`, y `operador` si no hay `SCORING_API_KEY` (`:289-290`, `:301-302`). |

Este rechazo vino en `f9f5632`, **posterior a `b499fa3`**: no está en lo desplegado en la EC2.

### 2.4 Login del dashboard

`POST /auth/login` → `authenticate()` (`auth.py:276-306`) → `crear_sesion()` (`:113-124`).

1. **Tabla de usuarios**: solo `admin` y `operador`, hardcodeada en el código (`:285`, `:297`). Sin alta/baja, sin hashing de contraseña (comparación en claro contra la env var, `_eq`). Es una simplificación de PFI declarada (`:277-284`).
2. **Rechazo de contraseñas por defecto** (`:259-273`): `ADMIN_PASSWORD`/`OPERADOR_PASSWORD` obligatorias; si faltan, valen el ejemplo (`admin`/`operador`) o están en `PASSWORDS_PLACEHOLDER = ("TU_PASSWORD_ACA", "PLACEHOLDER_CARGAR_MANUALMENTE")`, ese usuario no puede entrar nunca (con o sin estricto). El motivo va al log del servidor, la respuesta HTTP es el 401 genérico.
3. **Token opaco**: `secrets.token_urlsafe(32)` (`:119`). En Redis solo queda `scoring:session:{sha256(token)}` → `{"role", "expira_epoch"}` (`:109-123`).
4. **Rol**: lo decide `authenticate` (`"admin"` / `"operador"`); `require_api_key` acepta ambos (`:161`), `require_admin_key` solo `admin` (`:252`).
5. **Vencimiento**: `SESION_TTL_SECONDS = 8 * 3600` (`:106`) → **8 h**. Es «epoch-en-valor»: se compara `time.time() >= expira_epoch` al leer y el vencido se borra en ese momento (`:127-138`). La clave se escribe **sin TTL nativo** (`:120-123`), así que un token nunca más usado queda en Redis (comentario `ponytail` `:117-118`). No hay renovación deslizante: a las 8 h hay que volver a loguearse.
6. **Logout**: `cerrar_sesion` borra la clave (`:141-142`); `routes.py:810-817`.
7. **Auditoría**: un token se registra como `sesion-<rol>-<hash>` (ver §4).

---

## 3. Validación de ingesta de `POST /eventos`

Orden real de las barreras (cada una corta antes de la siguiente):

| Orden | Barrera | Resultado | Fuente |
|---|---|---|---|
| 1 | Tamaño de body > 256 KB (`MAX_EVENTO_BODY_BYTES = 262144`) | **413** | `main.py:114,138-147` |
| 2 | Auth de agente | 401 / 403 / 503 | `routes.py:208` → `auth.py:166` |
| 3 | Esquema Pydantic `EventoIn` | **422** (error de validación estándar de FastAPI) | `schemas.py:21-69` |
| 4 | `autorizar_agente` (`agent_id`/`uid` contra la key) | 403 | `routes.py:215` |
| 5 | Dedup por hash | respuesta cacheada, no reprocesa | `routes.py:217-220` |
| 6 | `process_event` levanta `ValueError`/`KeyError` | **400** «Evento invalido» | `routes.py:223-226` |

### 3.1 Esquema `EventoIn` (`schemas.py:21-30`)

| Campo | Tipo | Restricción |
|---|---|---|
| `id` | `int` | `>= 0` |
| `time` | `str` | ISO 8601; ver ventana |
| `uid` | `str` | `min_length=1` + validador |
| `uidType` | `str` | no vacío tras `strip` |
| `type` | `str` | no vacío tras `strip` |
| `params` | `dict` | default `{}`, sin schema interno |
| `location` | `dict \| None` | opcional |
| `role` | `str \| None` | opcional |
| `isLocalIP` | `bool \| None` | opcional |

### 3.2 Ventana temporal (`schemas.py:15-18, 32-48`)

```python
TIME_MAX_FUTURE = timedelta(minutes=5)
TIME_MAX_PAST = timedelta(days=90)
...
if dt > now + TIME_MAX_FUTURE: raise ValueError("time no puede estar mas de 5 minutos en el futuro")
if dt < now - TIME_MAX_PAST:   raise ValueError("time no puede tener mas de 90 dias de antiguedad")
```

Un `time` sin zona se toma como UTC (`:40-41`). Se desactiva con `SCORING_DISABLE_TIME_WINDOW=1` (`:42`), que usan los scripts que reproducen CLUE-LDS (2017–2022) y la regresión. Se guarda el string original (`return parsed`, `:48`), no el datetime normalizado.

### 3.3 Identificadores reservados (`schemas.py:12-13, 50-61`)

Un `uid` se rechaza si, ya en minúsculas: empieza con `config:` o `dedup:`, o termina en `:eventos` o `:notif_cooldown`; o contiene `\n`, `\r`, `\t`; o es vacío tras `strip`. El motivo es que esas formas colisionarían con claves internas de Redis (`redis_state.py:285-313`). No se reservan los prefijos `agent_key:`, `session:` ni `iam_cache:` en el validador; `list_uids()` los excluye por su cuenta (`redis_state.py:344-360`), así que un uid llamado `session:abc` **sí** pasaría el validador pero no aparecería en `GET /usuarios`. Por lectura de código, no probado.

### 3.4 Deduplicación (`dedup_service.py`)

```python
CAMPOS_HASH = ("uid", "time", "type", "params", "location", "role", "isLocalIP")      # :28
canonical = json.dumps({k: event.get(k) for k in CAMPOS_HASH}, sort_keys=True, separators=(",", ":"))
return hashlib.sha256(canonical.encode("utf-8")).hexdigest()                          # :35-37
```

- **Excluye** `id` (contador en proceso del agente, se reinicia en cada arranque) y `uidType` (constante) (`:5-8`). `agent_id` viaja dentro de `params` (glosario de CLAUDE.md), y `params` completo entra al hash: «no entra a `CAMPOS_HASH`» es cierto como campo propio, pero el mismo evento con otro `agent_id` produce otro hash. Por lectura de código; matiza la nota del glosario.
- **Duración**: `DEDUP_TTL_SECONDS = 6 * 3600` (`:26`) = **6 h**, el doble del TTL del buffer del agente (3 h) como margen (`:23-25`). Valor en Redis `scoring:dedup:{hash}` con `{"expires_at", "response"}`; `SET … ex=TTL+60` (`:54`) más comparación de epoch al leer (`:45-46`, porque `_InMemoryRedis` no soporta `expire`).
- **Lo que guarda**: la respuesta completa de `process_event` (`routes.py:227`). Un duplicado devuelve exactamente esa respuesta sin mutar Redis ni Postgres.
- **No es atómico**: `get_cached_response` (`routes.py:218`) y `store_response` (`:227`) están separados por todo el procesamiento; dos copias simultáneas del mismo evento podrían procesarse ambas. Por lectura de código; el agente envía de a uno.

---

## 4. Auditoría de cambios de política

**Qué se registra.** Cada `PUT` de configuración exitoso escribe una fila en la tabla Postgres `historial_politicas` (`history_store.py:177-206`): `form`, `actor`, `before_json`, `after_json` y `created_at` (la lee `list_audit_entries`, `:209-219`). Lectura por `GET /config/auditoria` (`routes.py:681`).

**Qué formularios.** Los que llaman a `_auditar(...)`:

| `form` | Endpoint | Línea |
|---|---|---|
| `umbrales` | `PUT /config/umbrales` | `routes.py:464` |
| `acciones` | `PUT /config/acciones`, y también `PUT /config/umbrales` si trae `acciones` | `:484`, `:465-466` |
| `notificaciones` | `PUT /config/notificaciones`, y `PUT /config/umbrales` si trae `notif_niveles` | `:677`, `:467-468` |
| `reentrenamiento` | `PUT /config/reentrenamiento` | `:513` |
| `aprendizaje` | `PUT /config/aprendizaje` | `:615` |
| `iam` | `PUT /config/iam` | `:651` |

**No se auditan**: `PUT /config/eventos` (`routes.py:586-595`, no llama `_auditar`), `POST /config/reentrenamiento-log` (tiene su propia tabla, `historial_reentrenamientos`), `POST /usuarios/{uid}/reset`, `DELETE /usuarios/{uid}` ni `POST /admin/reload-artifacts` (solo log de la aplicación). Un reset de usuario o un borrado de historial no deja huella en la tabla de auditoría.

**Cómo se arma `before`/`after`** (`routes.py:168-204`): `before` se lee del store **antes** de escribir (`_snapshot_politica`, p. ej. `:449`); `after` se lee **después** de escribir (`:198`), no se copia del body. Así la fila refleja lo realmente persistido (por ejemplo, los valores resueltos con default).

**Cómo se deriva el actor** (`routes.py:151-165`, `_actor_desde_key`):

```python
h = 0x811C9DC5                                  # FNV-1a de 32 bits sobre code units UTF-16
for i in range(0, len(raw), 2):
    h = ((h ^ int.from_bytes(raw[i:i+2], "little")) * 0x01000193) & 0xFFFFFFFF
role = _rol_de_sesion(x_api_key)
return f"sesion-{role}-{h:08x}" if role else f"{h:08x}"
```

- Sin header → `"sin-key"` (fail-open).
- Key fija (admin) → 8 hex del FNV de la key, estable mientras no cambie la key.
- Token de sesión → `sesion-admin-<hash>` (el hash cambia en cada login porque el token es nuevo).
- Es el mismo algoritmo que antes calculaba el frontend (`lib/auditLog.ts`), movido a la API.
- **No es identidad de persona** (lo dice el docstring `:152-157`): distingue el tier o la sesión, no quién la usa. El nombre de usuario del login **no** se registra; solo el rol. FNV-1a de 32 bits no es criptográfico: sirve para correlacionar filas, no como evidencia.

**Garantías y huecos.**
- **Best-effort**: si Postgres falla, `write_audit_entry` traga la excepción y cuenta un error (`history_store.py:204-206`); el `PUT` ya aplicado **no** se revierte. Si `_snapshot_politica` devuelve `None`, no se audita (`routes.py:199-200`). Una política puede cambiar sin dejar fila.
- Append-only por uso: el código solo hace `INSERT`/`SELECT` sobre esta tabla (los `DELETE` del módulo son sobre `historial_scores`, `history_store.py:136`).

---

## 5. Verificación contra el E90 (alcance de esta tarea)

| Afirmación del E90 | Veredicto | Valor real y fuente |
|---|---|---|
| 34 endpoints: 4 públicos, 16 consulta, 12 administración, 2 agente | **Coincide** | 34 = 4 + 16 + 12 + 2, tabla §1.2 (`routes.py`, 34 decoradores `@router.*`) |
| Token de sesión vence a las 8 h | **Coincide** | `SESION_TTL_SECONDS = 8 * 3600`, `auth.py:106` |
| Ventana temporal: hasta 90 días atrás y 5 minutos en el futuro | **Coincide** | `TIME_MAX_PAST = 90 d`, `TIME_MAX_FUTURE = 5 min`, `schemas.py:17-18`; desactivable con `SCORING_DISABLE_TIME_WINDOW=1` (`:42`) |
| Deduplicación 6 h | **Coincide** | `DEDUP_TTL_SECONDS = 6 * 3600`, `dedup_service.py:26` |
| Modo estricto rechaza la admin key en endpoints del agente | **Coincide** (con matiz) | 403 en `POST /eventos` y `confirmar-accion`, `auth.py:179-186`; no está en la EC2 desplegada (`f9f5632` es posterior a `b499fa3`) |

## 6. Resumen y discrepancias

**Resumen.** La API expone 34 endpoints en un solo router: 4 públicos, 16 de consulta, 12 de administración y 2 del agente. Hay tres tiers de key más un token de sesión opaco de 8 h para el dashboard; el agente usa una key propia (hash en Redis) ligada a un `agent_id` y a una lista de `uids`, revocable al instante. La ingesta aplica, en orden, límite de 256 KB, auth, esquema Pydantic con ventana de −90 d/+5 min, autorización cruzada key↔uid/agent_id y dedup SHA-256 de 6 h. Los cambios de política quedan en `historial_politicas` con un actor derivado por FNV-1a.

**Discrepancias y observaciones para defender.**
1. **401 vs 403**: el tier admin devuelve 403 siempre (incluso con token vencido); CLAUDE.md dice 401 sin matizar (`auth.py:252-254`).
2. **Límite de 256 KB solo por `Content-Length`** (`main.py:141-142`): una petición sin ese header (transferencia chunked) no se corta ahí. Por lectura de código, no probado.
3. **`reset`/`DELETE` no limpian el dedup** (`routes.py:324-350`).
4. **Auditoría incompleta**: `PUT /config/eventos`, `reset`, `DELETE` y `reload-artifacts` no se registran; el nombre de usuario del login no se guarda.
5. **Sin límite de tasa ni bloqueo de login** (grep vacío).
6. **Fail-open** por diseño, anunciado en el log de arranque (`main.py:60-68`); la plantilla de la EC2 fija `SCORING_STRICT_AUTH=1` (`infra/user_data.sh.tftpl:105`; no se leyó el `/etc/scoring/config.env` real).
7. **Código local ≠ EC2**: el rechazo de la admin key en estricto (`f9f5632`) no está en `b499fa3` (`git diff --stat b499fa3 HEAD`: `auth.py` +7, `routes.py` +8 solo IAM, `schemas.py` +1 solo `tenant`, `main.py` solo un mensaje). Ingesta, dedup, sesiones y los 34 endpoints son los mismos.
8. `GET /health` público expone el estado interno (artefactos, modo Redis, contadores).
9. Dedup no atómico entre `get_cached_response` y `store_response`.
10. El validador de `uid` no reserva `session:`/`agent_key:`/`iam_cache:` (§3.3).

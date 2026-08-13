# Modelo de datos — PFI UEBA

Relevamiento read-only del modelo de datos persistente del sistema: Postgres/Supabase (historial) + Redis (estado vivo). No hay ORM ni migrations/Alembic — todo el SQL es crudo, ejecutado vía SQLAlchemy `text()` (no psycopg2 directo pese a que `psycopg2-binary` figura como dependencia — es solo el driver debajo de SQLAlchemy). No hay `import psycopg2` / `psycopg2.connect` / `cursor.execute` en ningún archivo del repo.

## 1. Postgres / Supabase

### 1.1 Setup del esquema

**No existe un init.sql/schema.sql único.** Hay dos archivos de migration numerados, manuales, sin runner ni ejecución automática al arrancar la API:

- [`api/app/scoring/sql/001_create_historial_scores.sql`](api/app/scoring/sql/001_create_historial_scores.sql#L11-L25)
- [`api/app/scoring/sql/002_create_historial_politicas.sql`](api/app/scoring/sql/002_create_historial_politicas.sql#L11-L29)

Ambos con `CREATE TABLE IF NOT EXISTS` y pensados para correrse a mano (Supabase SQL editor o `psql "$SUPABASE_DB_URL" -f <archivo>`). Ningún archivo Python ejecuta `CREATE TABLE` al startup.

Conexión: `SUPABASE_DB_URL` (env var) leída en [`api/app/scoring/history_store.py:17`](api/app/scoring/history_store.py#L17); engine SQLAlchemy singleton lazy en [`history_store.py:27-39`](api/app/scoring/history_store.py#L27-L39) (`pool_size=2, max_overflow=3, pool_pre_ping=True, connect_timeout=3`). Módulo docstring ([`history_store.py:1-5`](api/app/scoring/history_store.py#L1-L5)): fallas de Postgres se loguean y se tragan — nunca deben tumbar `POST /eventos`.

### 1.2 Confirmación: solo dos tablas

Búsqueda exhaustiva (`CREATE TABLE`, `INSERT INTO`, `UPDATE ... SET`, `cursor.execute`, `psycopg2`, `CREATE INDEX`, `ALTER TABLE`, `REFERENCES`, `UNIQUE`, `PRIMARY KEY`) en todo el repo: **solo 2 tablas existen**, `historial_scores` y `historial_politicas`. No hay tabla de usuarios/config/audit adicional ni tabla de migration-tracking. `uid` no es una entidad persistida — es un string libre que aparece como columna dentro de `historial_scores` ([`api/app/scoring/routes.py:147-149`](api/app/scoring/routes.py#L147-L149)).

### 1.3 Tabla `historial_scores`

Fuente: [`001_create_historial_scores.sql:11-25`](api/app/scoring/sql/001_create_historial_scores.sql#L11-L25)

| Columna | Tipo | Nullable | Default | Constraints |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NOT NULL | secuencia auto-increment | **PRIMARY KEY** |
| `uid` | `TEXT` | NOT NULL | — | parte de `UNIQUE(uid, fecha)` |
| `fecha` | `DATE` | NOT NULL | — | parte de `UNIQUE(uid, fecha)` — día calendario cerrado (UTC) |
| `risk_score_hibrido` | `DOUBLE PRECISION` | nullable | — | — |
| `nivel_sugerido` | `TEXT` | nullable | — | — |
| `cobertura` | `TEXT` | NOT NULL | — | — |
| `accion_sugerida` | `TEXT` | NOT NULL | — | — |
| `cierre_de_dia` | `BOOLEAN` | NOT NULL | `TRUE` | — |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | `now()` | — |

- **Constraint de tabla**: `UNIQUE (uid, fecha)` — una fila por usuario por día cerrado.
- **Índice**: `idx_historial_scores_uid_timestamp` on `(uid, fecha DESC)` — [línea 24-25](api/app/scoring/sql/001_create_historial_scores.sql#L24-L25).
- Sin FK, sin CHECK.

SQL runtime (todo en `history_store.py`, vía SQLAlchemy `text()`):
- `INSERT ... ON CONFLICT (uid, fecha) DO UPDATE SET ...` — [`history_store.py:56-64`](api/app/scoring/history_store.py#L56-L64), función `write_closed_day()`.
- `SELECT DISTINCT uid FROM historial_scores ORDER BY uid LIMIT :limit` — [`history_store.py:85-87`](api/app/scoring/history_store.py#L85-L87), `list_historial_uids()`.
- `DELETE FROM historial_scores WHERE uid = :uid` — [`history_store.py:105`](api/app/scoring/history_store.py#L105), `delete_historial(uid)`.
- `SELECT fecha, risk_score_hibrido, nivel_sugerido, cobertura, accion_sugerida FROM historial_scores WHERE ... ORDER BY fecha DESC LIMIT :limit` — [`history_store.py:130-136`](api/app/scoring/history_store.py#L130-L136), `get_historial()`.

### 1.4 Tabla `historial_politicas`

Fuente: [`002_create_historial_politicas.sql:11-29`](api/app/scoring/sql/002_create_historial_politicas.sql#L11-L29)

| Columna | Tipo | Nullable | Default | Constraints |
|---|---|---|---|---|
| `id` | `BIGSERIAL` | NOT NULL | secuencia auto-increment | **PRIMARY KEY** |
| `form` | `TEXT` | NOT NULL | — | valores esperados `'umbrales'\|'acciones'\|'reentrenamiento'` (solo comentario SQL, no CHECK) |
| `actor` | `TEXT` | nullable | — | etiqueta no verificada, sin identidad real de usuario |
| `before_json` | `JSONB` | nullable | — | — |
| `after_json` | `JSONB` | NOT NULL | — | — |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | `now()` | — |

- Sin UNIQUE, sin FK, sin CHECK.
- **Índice**: `idx_historial_politicas_created_at` on `(created_at DESC)` — [línea 20-21](api/app/scoring/sql/002_create_historial_politicas.sql#L20-L21).
- **RLS habilitado sin políticas** ([línea 29](api/app/scoring/sql/002_create_historial_politicas.sql#L29)) — deniega roles `anon`/`authenticated`; la API entra como rol `postgres` vía Session Pooler, owner de la tabla, no forzado (`relforcerowsecurity=false`) → acceso completo preservado.

SQL runtime:
- `INSERT INTO historial_politicas (form, actor, before_json, after_json) VALUES (...)` — [`history_store.py:161-169`](api/app/scoring/history_store.py#L161-L169), `write_audit_entry()`.
- `SELECT form, actor, before_json, after_json, created_at FROM historial_politicas ORDER BY created_at DESC LIMIT :limit` — [`history_store.py:182-186`](api/app/scoring/history_store.py#L182-L186), `list_audit_entries()`.
- Sin UPDATE/DELETE — `delete_usuario` explícitamente no la toca ([`routes.py:146`](api/app/scoring/routes.py#L146)).

### 1.5 Relaciones

**Ninguna foreign key existe entre las dos tablas** — son independientes. `historial_politicas` es un log de auditoría global (cambios de configuración: umbrales/acciones/reentrenamiento), no por usuario. La única relación es conceptual: `historial_scores.uid` referencia el mismo espacio de identificadores (`uid`) usado como key-prefix en Redis (`scoring:{uid}`), pero sin constraint de integridad referencial — `uid` es un string libre validado solo por convención de la API.

---

## 2. Redis — modelo de datos no relacional

Cliente: [`redis_state.py:19,21,97-115`](api/app/scoring/redis_state.py#L97-L115) — `redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=5)`. Si `SCORING_FAKE_REDIS=1`, swap a `_InMemoryRedis` in-process ([`redis_state.py:24-65`](api/app/scoring/redis_state.py#L24-L65), sin TTL real).

### 2.1 Keys activas (`api/app/scoring/`, fuente de verdad operativa)

| Key pattern | Tipo Redis | Campos / contenido | TTL |
|---|---|---|---|
| `scoring:{uid}` | STRING (JSON) | `UserScoringState`: `continuity` (last_time/last_country/last_type), `lstm` (buffer, chunks_completed, error_sum), `iso_day` (agregado diario), `hybrid_anchor` (date, score), `total_events`, `last_day_score`, `last_risk_score_hibrido`, `last_nivel_sugerido`, `last_cobertura`, `last_accion_sugerida`, `last_accion_id`, `last_confirmacion_*` (RF-11) | ninguno — persiste hasta delete explícito |
| `scoring:{uid}:eventos` | LIST (JSON por elemento, más reciente primero) | por evento: `{timestamp, tipo, risk_score_hibrido, nivel_sugerido, accion_id, detalle}` | ninguno — acotado por tamaño (LTRIM), no por tiempo |
| `scoring:{uid}:notif_cooldown` | STRING (epoch float como texto) | timestamp de expiración del cooldown de notificación | expiry **app-level** (comparado contra `time.time()`), no `EXPIRE` nativo — default 600s |
| `scoring:config:umbrales` | STRING (JSON) | `{nivel: [low, high]}` por los 4 niveles | ninguno |
| `scoring:config:acciones` | STRING (JSON) | `{nivel: accion_id}` | ninguno |
| `scoring:config:reentrenamiento` | STRING (JSON) | `{"periodo_dias": int}` | ninguno |
| `scoring:config:emails_admin` | STRING (JSON) | `{"emails_admin": [str,...]}` | ninguno |
| `scoring:config:notif_niveles` | STRING (JSON) | `{nivel: bool}` | ninguno |
| `scoring:config:eventos_recientes` | STRING (JSON) | `{"limite": int}` — bound de LTRIM sobre `scoring:{uid}:eventos` | ninguno |

Fuentes: `scoring:{uid}` — [`redis_state.py:180-181,242-251,311-346`](api/app/scoring/redis_state.py#L180-L346); `scoring:{uid}:eventos` — [`redis_state.py:254-288`](api/app/scoring/redis_state.py#L254-L288); `scoring:{uid}:notif_cooldown` — [`redis_state.py:291-308`](api/app/scoring/redis_state.py#L291-L308); resto (`scoring:config:*`) — [`api/app/scoring/config_store.py`](api/app/scoring/config_store.py) (umbrales L37-54, acciones L74-98, reentrenamiento L40/111-120, emails_admin L131-143, notif_niveles L152-163, eventos_recientes L174-189).

Sin HSET/ZADD/native EXPIRE en el módulo activo — todo STRING o LIST, sin uso de hash/sorted-set/set.

### 2.2 Keys legacy (`legacy/app/services/redis_service.py`) — código muerto, NO wireado a `api/app/scoring/`

Documentadas por completitud (relevamiento del repo completo), pero **no vigentes** — `legacy/` es código muerto per CLAUDE.md, no usar como referencia de comportamiento actual.

| Key pattern | Tipo Redis | Campos / contenido | TTL |
|---|---|---|---|
| `user:metadata:{user_id}` | STRING (JSON) | metadata de usuario arbitraria | 3600s |
| `user:score:{user_id}` | STRING (float texto) | risk score | 300s — sin call sites activos fuera del propio módulo |
| `user:sessions:{window}:{user_id}` | STRING (counter, INCR) | conteo de sesiones/eventos por ventana (`hourly`/`daily`) | 3600s (hourly) / 86400s (daily) |
| `user:unique_ips:{window}:{user_id}` | SET | IPs únicas | 3600s como codeado para `"daily"` (posible bug: no aplica ×24 como el patrón de sessions) |

Fuente: [`legacy/app/services/redis_service.py`](legacy/app/services/redis_service.py), TTLs en [`legacy/app/config.py:55-57`](legacy/app/config.py#L55-L57). Wireado solo en `legacy/app/dependencies.py` y `legacy/app/routes/ingest.py` — nunca importado por `api/app/scoring/`.

---

## 3. Resumen

- Postgres: 2 tablas (`historial_scores`, `historial_politicas`), sin FK entre sí, sin CHECK, un UNIQUE compuesto (`historial_scores`), 2 índices, RLS solo en `historial_politicas`. Sin init.sql único — 2 migrations manuales bajo `api/app/scoring/sql/`.
- Redis: 9 key patterns activos (todos STRING o LIST, prefijo `scoring:`), 4 patterns legacy no vigentes (prefijo `user:`, código muerto).
- Ningún componente además de la API escribe directo en Redis/Postgres (confirmado por grep — invariante del proyecto se sostiene).

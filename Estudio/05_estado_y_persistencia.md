# 05 · Estado y persistencia (Redis, Postgres, hash chain, DELETE)

Generado 2026-10-21, solo lectura. Rutas relativas a la raíz del repo; `scoring/` = `api/app/scoring/`; `SQL/` = `api/app/scoring/sql/`. Lo que no está: «NO ENCONTRADO». El documento E90 no está en el repo (ya señalado en `Estudio/02_agente_pep.md:365`): los claims se contrastan con el código.

---

## 1. Redis

Cliente con `decode_responses=True` (`scoring/redis_state.py:140`). Todas las claves llevan prefijo `scoring:`. Solo se usan tipos **STRING** (JSON) y **LIST**; no hay HASH/SET/ZSET (NO ENCONTRADO). Stand-in en memoria con `SCORING_FAKE_REDIS=1`: `_InMemoryRedis` (`redis_state.py:29-77`) soporta `get/set/mset/delete/ping/lpush/ltrim/lrange/scan_iter/pipeline`.

### 1.1 Claves agrupadas por función

| Función | Patrón | Tipo | Contenido | Vigencia / expiración | Ruta:línea |
|---|---|---|---|---|---|
| **Estado por usuario** | `scoring:{uid}` | STRING JSON | `asdict(UserScoringState)` | Sin TTL | `redis_state.py:285-286, 425-426, 517` |
| **Eventos recientes** | `scoring:{uid}:eventos` | LIST | Últimos eventos evaluados (más reciente primero) | Sin TTL; acotada con `LPUSH`+`LTRIM 0 max_len-1` | `redis_state.py:433-463` |
| **Debounce de mail** | `scoring:{uid}:notif_cooldown` | STRING | Epoch de vencimiento | Epoch-en-valor, sin `ex` | `redis_state.py:470-487` |
| **Dedup de eventos** | `scoring:dedup:{sha256}` | STRING JSON | `{expires_at, response}` | Epoch-en-valor **y** `ex` nativo = TTL+60 s | `scoring/dedup_service.py:26,31-32,40-54` |
| **Auth agente** | `scoring:agent_key:{sha256(key)}` | STRING JSON | `{agent_id, uids, enabled, created_at, label}` | Sin TTL; revocación explícita (`enabled=false`) | lee `scoring/auth.py:102`; escribe `scripts/manage_agent_key.py:93` |
| **Sesión dashboard** | `scoring:session:{sha256(token)}` | STRING JSON | `{role, expira_epoch}` | Epoch-en-valor; el vencido se borra al leerlo | `scoring/auth.py:106,109-142` |
| **IAM: caché rol/depto** | `scoring:iam_cache:{uid}` | STRING JSON | `{expires_at, role, department}` | Epoch-en-valor | `scoring/iam_service.py:41,45-61` |
| **IAM: falla de sync** | `scoring:iam_cache:sync_fail:{uid}` | STRING JSON | `{expires_at}` | Epoch-en-valor | `iam_service.py:42,89-90,108-115` |
| **IAM: token Keycloak** | `scoring:iam_keycloak_token:{client_id}:{sha256(base_url\|realm)[:8]}` | STRING JSON | `{expires_at, access_token}` | Epoch-en-valor (`expires_in` − 30 s) | `scoring/iam_providers.py:110,126-147` |
| **IAM: token Entra** | `scoring:iam_keycloak_token:entra:{tenant}:{client_id}` | STRING JSON | ídem | ídem | `iam_providers.py:262-292` |
| **Config** | `scoring:config:umbrales` | STRING JSON | `{nivel: [low, high]}` | Sin TTL | `scoring/config_store.py:56,65,89-96` |
| | `scoring:config:reentrenamiento` | STRING JSON | `periodo_dias`, `ventana_horaria`, `reentrenamiento_automatico` | Sin TTL | `config_store.py:58,196,212` |
| | `scoring:config:acciones` | STRING JSON | nivel → `accion_id` | Sin TTL | `config_store.py:137,165` |
| | `scoring:config:emails_admin` | STRING JSON | `{"emails_admin": [...]}` | Sin TTL | `config_store.py:239,243,270-273` |
| | `scoring:config:notif_niveles` | STRING JSON | nivel → bool | Sin TTL | `config_store.py:255,270-273` |
| | `scoring:config:eventos_recientes` | STRING JSON | `{"limite": n}`, default 30, rango 1–200 | Sin TTL | `config_store.py:288-291,303` |
| | `scoring:config:umbral_aprendizaje` | STRING JSON | `{"umbral": n}`, default 20, rango 1–1000 | Sin TTL | `config_store.py:314-317,329` |
| | `scoring:config:iam` | STRING JSON | `{"proveedores": [...]}` (máx. 5) | Sin TTL | `config_store.py:345,365` |

Total: **18 patrones literales** (8 de config + 10 del resto).

### 1.2 Constantes de vigencia

| Constante | Valor | Ruta:línea |
|---|---|---|
| `DEDUP_TTL_SECONDS` | `6*3600` (ex nativo +60 s) | `dedup_service.py:26,54` |
| `SESION_TTL_SECONDS` | `8*3600` | `auth.py:106` |
| `IAM_CACHE_TTL_SECONDS` | `1800` (30 min) | `iam_service.py:41` |
| `IAM_FAIL_CACHE_TTL_SECONDS` | `int(os.getenv("IAM_FAIL_CACHE_TTL","60"))` | `iam_service.py:42` |
| `NOTIF_COOLDOWN_SEC` | `int(os.getenv("NOTIF_COOLDOWN_SEC","600"))` | `notifications.py:58` |
| `KEYCLOAK_TOKEN_REFRESH_MARGIN_SEC` | `30` | `iam_providers.py:110` |

El cooldown se marca solo tras un envío exitoso (`notifications.py:457`; lectura `:386`).

### 1.3 Cómo se gestiona la expiración (tres regímenes)

1. **Epoch en valor, sin `ex`** (cooldown, sesión, caché IAM, `sync_fail`, tokens IAM): se compara al leer. Motivo: `_InMemoryRedis.set` ignora `ex` (`redis_state.py:41-43`). Solo la sesión se borra al leerla vencida (`auth.py:135-137`).
2. **Epoch en valor + `ex` nativo**: solo dedup (comentario `dedup_service.py:52-53`: sin `ex` las claves nunca se borraban).
3. **Sin expiración**: estado, lista de eventos (acotada por `LTRIM`), `agent_key` y las 8 de config.

Residuos conocidos: tokens de sesión nunca reutilizados y claves IAM quedan en Redis (`auth.py:117-118`).

### 1.4 `list_uids()` — por qué importa

`SCAN scoring:*` y descarta por prefijo/sufijo: `config:`, `:eventos`, `:notif_cooldown`, `dedup:`, `agent_key:`, `iam_cache:`, `iam_keycloak_token:`, `session:` (`redis_state.py:347-370`; constantes `:292-344`). Una clave nueva fuera de esa lista aparece como uid fantasma y `load_state` falla con `WRONGTYPE` si es LIST (`redis_state.py:294-297`).

### 1.5 `UserScoringState` y sub-estados (`scoring/redis_state.py`)

| Dataclass (línea) | Campos (tipo = default) |
|---|---|
| `ContinuityState` (`:147-151`) | `last_time`, `last_country`, `last_type`: `str\|None=None` |
| `LstmState` (`:155-158`) | `buffer: list[list[float]]=[]` (vectores de 8 features pendientes), `chunks_completed: int=0`, `error_sum: float=0.0` |
| `IsoDayState` (`:162-172`) | `date: str\|None`, `n_events: int`, `distinct_types`/`distinct_countries: list[str]`, `n_file_events`, `n_login_events`, `sum_hours: float`, `n_off_hours`, `type_counts: dict[str,int]`, `n_share_events` (solo feature set v2) |
| `HybridAnchorState` (`:176-180`) | `date: str\|None`, `score: float\|None` (último día cerrado con score decaído) |
| `WelfordStat` (`:184-192`) | `n: int=0`, `mean`, `m2: float=0.0` |
| `PersonalBaselineState` (`:196-223`) | `iso`, `lstm`: `dict[str,WelfordStat]` (8 features c/u); `anchor_iso`, `anchor_lstm` (copia congelada para drift); `anchor_date: str\|None` |

Campos de `UserScoringState` (`:227-272`):

| Campo | Tipo / default | Nota |
|---|---|---|
| `continuity`, `lstm`, `iso_day`, `hybrid_anchor`, `personal_baseline` | sub-estados, `default_factory` | |
| `total_events` | `int=0` | base de `en_aprendizaje` |
| `last_day_score` | `float\|None` | score pre-decay del día en curso |
| `last_risk_score_hibrido` | `float\|None` | lo lee `GET /usuarios/{uid}/score` |
| `last_nivel_sugerido`, `last_cobertura`, `last_accion_sugerida`, `last_accion_id`, `last_motivo` | `str\|None` | |
| `last_explicacion` | `list[dict]\|None` | HU-15 |
| `last_role`, `last_department` | `str\|None` | vía IAM |
| `last_iam_nivel` | `str\|None` | último nivel escrito en el IAM |
| `last_event_epoch` | `float\|None` | reloj de la API; base de «sin reportar» |
| `last_confirmacion_accion_id/_estado/_timestamp` | `str\|None` | RF-11 |
| `last_confirmacion_detalle` | `list[str]=[]` | |

`en_aprendizaje(umbral)` es método (`total_events < umbral`), no campo: `asdict` lo ignora (`:274-282`).

**Serialización**: `json.dumps(asdict(state))` (`:426, :517`); `_deserialize` (`:391-418`) exige `continuity/lstm/iso_day/hybrid_anchor/total_events` y usa `.get` para el resto (tolera blobs viejos); `_deserialize_baseline` (`:373-388`).

**`update_state` (`:490-525`)**: `WATCH`/`MULTI`/`EXEC` con hasta 20 reintentos y backoff con jitter ante `WatchError`; `RuntimeError` si se agotan (`:525`).

```python
pipe = client.pipeline(transaction=True)
pipe.watch(key); state = _deserialize(pipe.get(key))
new_state = mutate_fn(state)
pipe.multi(); pipe.set(key, json.dumps(asdict(new_state))); pipe.execute()
```

`mutate_fn` puede correr varias veces → sin I/O externo adentro. Por eso `process_event` usa dos transacciones: `_mutate` (`hybrid_service.py:440`) y `_mutate_iam` (`:496`, la llamada HTTP al IAM va fuera).

### 1.6 Verificación E90 — Redis

| Claim | Veredicto | Evidencia |
|---|---|---|
| Dedup 6 h | Coincide | `dedup_service.py:26` |
| Sesión 8 h | Coincide | `auth.py:106` |
| Caché IAM 30 min | Coincide | `iam_service.py:41` |
| Caché IAM 1 min si falla | Coincide (default; configurable por env) | `iam_service.py:42` |
| Intervalo de notificación 10 min | Coincide (default; configurable por env) | `notifications.py:58` |
| **16 tipos de clave** | **Difiere / depende de cómo se cuente**: hay 18 patrones literales. 16 sale de 8 familias excluidas en `list_uids()` + 8 de config (`sync_fail` y `entra:` plegadas dentro de `iam_cache:`/`iam_keycloak_token:`) | `redis_state.py:353-367`, tabla 1.1 |
| **8 funciones** | **NO ENCONTRADO** como lista explícita en el código. Plausible: estado, eventos, cooldown, dedup, agent keys, sesión, IAM, config (= 8). Módulos que tocan Redis: `redis_state`, `config_store`, `dedup_service`, `auth`, `iam_service`, `iam_providers`, `routes` (solo `ping`, `routes.py:722`), `scripts/manage_agent_key.py` | — |

Recomendación para la defensa: decir «18 patrones de clave, que agrupo en 8 funciones», o «16 familias» solo si se explica el conteo.

---

## 2. PostgreSQL

7 tablas. Las migraciones 007, 009 y 010 son `ALTER` sobre tablas existentes. **Ninguna `FOREIGN KEY`/`REFERENCES`** en `*.sql`, `*.py` ni `*.tf` del repo (las coincidencias del grep son de `.venv/`). Tampoco hay `CHECK`; el único `UNIQUE` es el de `historial_scores`.

| Tabla (migración) | Columnas y tipos | PK | UNIQUE | Índices | RLS |
|---|---|---|---|---|---|
| `historial_scores` (`SQL/001:11-22`) | `id` BIGSERIAL, `uid` TEXT NN, `fecha` DATE NN, `risk_score_hibrido` DOUBLE, `nivel_sugerido` TEXT, `cobertura` TEXT NN, `accion_sugerida` TEXT NN, `cierre_de_dia` BOOL NN DEFAULT TRUE, `created_at` TIMESTAMPTZ NN DEFAULT now(); 009 suma `explicacion` JSONB, `motivo` TEXT (`SQL/009:12-13`) | `id` | `UNIQUE (uid, fecha)` `SQL/001:21` | `(uid, fecha DESC)` `SQL/001:24-25` | **NO** |
| `historial_politicas` (`002:11-18`) | `id`, `form` TEXT NN, `actor` TEXT, `before_json` JSONB, `after_json` JSONB NN, `created_at` | `id` | — | `created_at` (`:20`) | Sí `:29` |
| `historial_reentrenamientos` (`003:15-22`) | `id`, `fecha` DATE NN, `cantidad_eventos` INT NN, `variacion_metrica` TEXT NN, `actor`, `created_at` | `id` | — | `created_at DESC` `:24` | Sí `:32` |
| `drift_alerts` (`004:15-23`) | `id`, `uid` NN, `fecha` DATE NN, `lado` TEXT NN, `features` JSONB NN, `corrimiento_max` DOUBLE NN, `created_at` | `id` | — | `created_at` `:25`, `uid` `:28` | Sí `:36` |
| `eventos_crudos` (`005:30-37`) | `id`, `uid` NN, `ts` TIMESTAMPTZ NN, `tipo_evento` TEXT NN, `payload` JSONB NN, `created_at`; 007 suma `row_hash`, `prev_hash` TEXT nullable (`007:72-74`) | `id` | — | `uid` `:39`, `created_at DESC` `:40`, `(uid,id)` `007:78` | Sí `:46` |
| `metricas_modelo` (`006:21-28`) | `id`, `modelo` TEXT NN, `metrica_valor` DOUBLE NN, `cantidad_muestras` INT NN, `es_vigente` BOOL NN DEFAULT false, `created_at`; 010: ambas métricas pasan a nullable, suma `rol` TEXT, `metricas` JSONB, `motivo` TEXT (`010:22-27`) | `id` | no (la app mantiene «una vigente por modelo», `006:8-11`) | `created_at DESC` `:30`, `(modelo, es_vigente)` `:33` | Sí `:41` |
| `historial_agent_keys` (`008:15-22`) | `id`, `agent_id` TEXT NN, `key_hash` TEXT NN, `accion` TEXT NN ('alta'/'revocacion', sin CHECK), `actor`, `created_at` | `id` | — | `created_at DESC` `:24`, `agent_id` `:27` | Sí `:35` |

### 2.1 RLS

- `historial_scores` es la única sin `ENABLE ROW LEVEL SECURITY` (001 termina en la línea 25; 009/010 no lo agregan; no existe migración 011). Ya figura como hallazgo en `docs/api/hallazgos_api_7.md:154` y se propone arreglarla en `docs/general/post_75.md:58` y `docs/verificacion/e75_matriz_trazabilidad.md:61,277`.
- Las 6 restantes usan «RLS sin políticas»: no hay `CREATE POLICY` ni `FORCE ROW LEVEL SECURITY` en ninguna. `anon`/`authenticated` quedan sin acceso; la API entra como `postgres` (owner, no forzado). Explicación: `SQL/002:23-28`.
- El estado real en Supabase no se puede verificar desde el repo (`e75_matriz_trazabilidad.md:61`).

### 2.2 Quién escribe cada tabla (todo en `scoring/history_store.py`, tragando excepciones salvo `delete_historial`)

| Tabla | Función:línea | Llamador |
|---|---|---|
| `historial_scores` | `write_closed_day` `:61` (upsert `ON CONFLICT (uid,fecha) DO UPDATE` `:77-88`); `delete_historial` `:128` | `hybrid_service.py:456`; `routes.py:347` |
| `historial_politicas` | `write_audit_entry` `:177` | `routes.py:202` |
| `historial_reentrenamientos` | `write_reentrenamiento_log` `:230`; `update_variacion_metrica` `:277` | `routes.py:530`, `reentrenamiento_scheduler.py:134,146`, `metricas_service.py:147` |
| `drift_alerts` | `write_drift_alerts` `:300` | `hybrid_service.py:458` |
| `eventos_crudos` | `write_evento_crudo` `:403` (INSERT `:417`), en cada `POST /eventos` | `hybrid_service.py:454` |
| `metricas_modelo` | `write_metrica_modelo` `:428`; `marcar_metrica_no_vigente` `:472` | `metricas_service.py:138-144` |
| `historial_agent_keys` | **no está en `history_store.py`**: `_log_historial` en `scripts/manage_agent_key.py:68` (INSERT `:73`; alta `:95`, revocación `:125`), sin try/except | script CLI |

«Append-only» es el diseño, no una garantía: hay `UPDATE` (upsert en `historial_scores`, `update_variacion_metrica`, `marcar_metrica_no_vigente`) y `DELETE` (`historial_scores`).

**Creación**: manual (`psql "$SUPABASE_DB_URL" -f ...` o SQL editor de Supabase), «sin Alembic» (`SQL/001:5-9`). Ningún código ejecuta DDL al arrancar; `get_engine()` es lazy, `pool_size=2`, `max_overflow=3` (`history_store.py:46-58`). Docs desactualizados: `modelo_datos_pfi.md:20,115` (dice 2 tablas) y `docs/general/diagnostico_auth_por_agente_20260828.md:93` («7 tablas (001-007)»).

### 2.3 Verificación E90 — Postgres

| Claim | Veredicto |
|---|---|
| 7 tablas con esos nombres | Coincide (tabla 2) |
| RLS en 6, falta en `historial_scores` | Coincide (§2.1) |
| Sin claves foráneas | Coincide |
| SHA-256 con el hash anterior del mismo usuario | Coincide (§3), cadena **por uid** |

---

## 3. Cadena de hashes (`eventos_crudos`, `SQL/007_add_hash_chain_eventos_crudos.sql`, 123 líneas)

Columnas reales: `row_hash` y `prev_hash` (no `hash_actual`/`hash_anterior`).

**Línea por línea**

1. Extensión y columnas (`007:70-78`): `pgcrypto` aporta `digest()`; columnas nullable (filas viejas quedan NULL hasta el backfill); índice `(uid, id)` para el `SELECT` del trigger.
```sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;
ALTER TABLE eventos_crudos
    ADD COLUMN IF NOT EXISTS row_hash  TEXT,
    ADD COLUMN IF NOT EXISTS prev_hash TEXT;
CREATE INDEX IF NOT EXISTS idx_eventos_crudos_uid_id ON eventos_crudos (uid, id);
```
2. Cabecera y lock (`007:80-88`): función plpgsql `RETURNS TRIGGER`; `pg_advisory_xact_lock(hashtext(NEW.uid))` serializa los inserts **del mismo uid** hasta el fin de la transacción. `hashtext` es de 32 bits: dos uids pueden compartir lock (cuesta serialización, no corrompe).
```sql
BEGIN
    PERFORM pg_advisory_xact_lock(hashtext(NEW.uid));
```
3. Hash previo y génesis (`007:90-100`): toma el `row_hash` de la última fila del mismo uid por `id DESC`; si no hay (o es NULL), usa 64 ceros.
```sql
SELECT row_hash INTO v_prev_hash FROM eventos_crudos
WHERE uid = NEW.uid ORDER BY id DESC LIMIT 1;
IF v_prev_hash IS NULL THEN v_prev_hash := repeat('0', 64); END IF;
NEW.prev_hash := v_prev_hash;
```
4. Fórmula (`007:105-114`): `sha256(id|created_at|uid|ts|tipo_evento|payload::text|prev_hash)` en hex. `id` y `created_at` ya existen en un `BEFORE INSERT`. `concat_ws` omite NULL, pero esos campos son NOT NULL.
```sql
NEW.row_hash := encode(digest(concat_ws('|', NEW.id::text, NEW.created_at::text,
    NEW.uid, NEW.ts::text, NEW.tipo_evento, NEW.payload::text, v_prev_hash),
    'sha256'), 'hex');
RETURN NEW;
```
5. Trigger (`007:118-123`): `BEFORE INSERT ... FOR EACH ROW`; `DROP TRIGGER IF EXISTS` lo hace idempotente. Es el único trigger del repo.

**Protección contra UPDATE/DELETE: NO ENCONTRADO.** No hay trigger `BEFORE UPDATE/DELETE`, `REVOKE` ni regla. La cadena **detecta**, no **previene** (`docs/general/relevamiento_hash_chain.md:5`).

### 3.1 Verificación (scripts)

- `scripts/verify_hash_chain.py` (103 líneas): importa `GENESIS_HASH`/`compute_row_hash` del backfill (`:29`, una sola implementación Python); lee por uid `ORDER BY id ASC` con `ts/payload/created_at` casteados a texto en SQL (`:46-50`); recalcula y compara `prev_hash`/`row_hash` (`:69`); en la primera discrepancia imprime «RUPTURA» y marca el resto «no verificable» (`:60-61,75`); `[OK]`/`[FALLO]` por uid (`:88-89`); `sys.exit(1)` si hay fallos (`:98`).
- `scripts/backfill_hash_chain.py` (111 líneas): `GENESIS_HASH = "0"*64` (`:39`); `compute_row_hash` con `"|".join` + `hashlib.sha256` (`:50-65`); `UPDATE` fila por fila en una sola transacción (`:88-99`). Idempotente (recalcula desde el génesis). **Puede «sanar» una cadena adulterada**: si alguien edita datos y corre el backfill, verify da OK.
- `scripts/smoketest_jsonb_determinism.py`: mismo contenido con distinto orden de keys → `payload::text` idéntico (`:64-77`), con rollback.
- `scripts/ensayo_trigger_hash_chain.py`: microbenchmark con `DISABLE/ENABLE TRIGGER` (`:94,100`), aborta si la URL contiene `supabase.co` (`:38`); overhead +0,042 ms medio / +0,058 ms p95 (`docs/general/ensayo_pool_hash_chain_20260909.md:56-60`).
- `scripts/ensayo_carga_pool_hash_chain.py`: carga concurrente de `POST /eventos`, mide pool y latencia, **no verifica la cadena**.

### 3.2 Qué rompe la cadena

| Causa | ¿Rompe? | Evidencia |
|---|---|---|
| `UPDATE` de `uid/ts/tipo_evento/payload/created_at/id` | Sí | `verify_hash_chain.py:65-75` |
| `DELETE` de fila intermedia | Sí (el `prev_hash` siguiente no coincide) | `verify_hash_chain.py:69` |
| `DELETE` de la **última** fila del uid | **No se detecta** (truncado de cola sin ancla externa); deducido, no documentado | `verify_hash_chain.py:57-78` |
| Reordenar `id` | Sí | idem |
| Insertar con trigger apagado | Sí (`row_hash` NULL; el siguiente insert lo toma como génesis) | `ensayo_trigger_hash_chain.py:94` |
| Ventana trigger instalado / backfill sin correr | Sí | `docs/general/hash_chain_eventos_crudos_implementacion.md` («Riesgo operativo») |
| Reordenar entre uids distintos | No se detecta (cadena por uid, decisión consciente) | `relevamiento_hash_chain.md:89` |
| Orden de keys del JSON | No (JSONB normaliza) | `smoketest_jsonb_determinism.py:77` |
| Concurrencia mismo uid | No (advisory lock) | `007:88` |
| Backfill sobre filas ya encadenadas | No, pero puede enmascarar adulteración | `backfill_hash_chain.py:11-16` |
| Cambio de formato `::text` de timestamps (`DateStyle`) | Posible falso positivo; riesgo teórico, no documentado ni probado | deducido |

Orden de commit vs `id`: `relevamiento_hash_chain.md:36` advierte que no siempre coinciden; el lock por uid no lo cubre del todo (teórico, no medido).

---

## 4. `DELETE /usuarios/{uid}` (`scoring/routes.py:331-350`, `require_admin_key`)

```python
state = load_state(uid); existed_redis = state.total_events > 0
reset_state(uid); delete_recent_events(uid); delete_notif_cooldown(uid)
deleted_rows = delete_historial(uid)
if not existed_redis and deleted_rows == 0: raise HTTPException(404)
return Response(status_code=204)
```

| Dato | ¿Lo borra? | Evidencia |
|---|---|---|
| `scoring:{uid}` | Sí | `redis_state.py:429-430` |
| `scoring:{uid}:eventos` | Sí | `redis_state.py:466-467` |
| `scoring:{uid}:notif_cooldown` | Sí | `redis_state.py:486-487` |
| `historial_scores` del uid | Sí | `history_store.py:128-140` (re-lanza si falla, a diferencia del resto) |
| `eventos_crudos` | **No** (solo `INSERT`/`COUNT`; ningún `DELETE` en `history_store.py`) | `history_store.py:403-427` |
| `historial_politicas`, `drift_alerts`, `historial_agent_keys` | **No** | `routes.py:338-339`; `history_store.py:300` |
| `scoring:agent_key:*` | No (los `uids` autorizados quedan) | — |
| `scoring:dedup:*` | No: un evento idéntico reenviado dentro de 6 h devuelve la respuesta cacheada | `Estudio/03_api_endpoints_y_seguridad.md:70` |
| `scoring:iam_cache:{uid}` / `sync_fail` | No (hasta 30 min / 1 min) | — |
| `session:*`, `iam_keycloak_token:*`, `config:*` | No | — |
| Atributo `ueba_risk_level` en el IAM externo | No | NO ENCONTRADO código que lo limpie |

Responde 404 solo si no había estado Redis ni filas. El docstring dice que no «crea ni borra ninguna entidad usuario» (`routes.py:339-341`).

**Contraste con `POST /usuarios/{uid}/reset`** (`routes.py:324-328`): borra `scoring:{uid}` y el cooldown; **no** borra `:eventos` ni `historial_scores`; devuelve 200 `ResetOut`. El docstring de DELETE dice que reset «solo borra `scoring:{uid}`» (`routes.py:334`): desactualizado, el código también borra el cooldown.

---

## 5. Diagrama

```mermaid
flowchart LR
  A[POST /eventos] --> D{dedup Redis 6h}
  D -- dup --> R[respuesta cacheada]
  D -- nuevo --> M["_mutate: WATCH/MULTI/EXEC<br/>scoring:uid"]
  M --> L["LPUSH+LTRIM<br/>scoring:uid:eventos"]
  M --> P1[(eventos_crudos<br/>trigger hash chain)]
  M -- cierra dia --> P2[(historial_scores upsert)]
  M -- drift --> P3[(drift_alerts)]
  M --> I["_mutate_iam + cache iam_cache"]
  DEL[DELETE /usuarios/uid] --> X1[borra scoring:uid, eventos, cooldown]
  DEL --> X2[borra historial_scores]
  DEL -.no toca.-> P1
```

---

## 6. Discrepancias de este documento

1. «16 tipos de clave»: el código tiene 18 patrones; 16 es un conteo posible (§1.6).
2. «8 funciones»: no hay lista en el código.
3. Comentario de `routes.py:334` desactualizado sobre `reset`.
4. `modelo_datos_pfi.md` y `diagnostico_auth_por_agente_20260828.md` desactualizados en cantidad de tablas.
5. `historial_scores` sin RLS (conocido, sin migración 011).

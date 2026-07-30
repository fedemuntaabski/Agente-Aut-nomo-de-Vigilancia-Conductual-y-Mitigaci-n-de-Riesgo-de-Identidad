# Arquitectura actual — API de scoring / PDP (`api/app/scoring/`)

Relevamiento del código tal como está hoy. Documento de análisis, no documentación
oficial del proyecto.

**Path real confirmado.** El módulo activo es `app.scoring.main:app`, servido en el
puerto **8001**:

- `docker_config/Dockerfile.api:10` → `CMD ["uvicorn", "app.scoring.main:app", "--host", "0.0.0.0", "--port", "8001"]`
- `README.md:32` y `README.md:59` → `uvicorn app.scoring.main:app --reload --port 8001`, corriendo desde `api/`
- `docker_config/docker-compose.yml:4-17` no define `command:`, así que el servicio `api` hereda ese CMD.

La app se construye en `create_scoring_app()` (`api/app/scoring/main.py:56`) y la instancia
de módulo está en `api/app/scoring/main.py:74`.

`api/app/` ya **no** contiene la app anterior: fue movida a `legacy/app/` (rename staged en
git). Ver §2.2.

---

## 1. Propósito y responsabilidad

Es el **Policy Decision Point (PDP)**: recibe eventos crudos en formato CLUE-LDS, calcula
un score de riesgo híbrido (IsolationForest sobre agregado diario + LSTM Autoencoder sobre
secuencias de 50 eventos), lo pliega con decaimiento temporal, lo traduce a un
`nivel_sugerido` según umbrales configurables en caliente, y devuelve el veredicto. Además
mantiene el estado por usuario en Redis y espeja el historial de días cerrados en Postgres.

**Qué NO hace (límites explícitos frente a las otras carpetas):**

- **No ejecuta ninguna acción sobre ninguna máquina.** Devuelve `nivel_sugerido` y un texto
  `accion_sugerida`; nunca nombra un proceso, una ruta ni un comando. Quien actúa es `agent/`.
- **No entrena ni refitea modelos.** `artifacts.py:1-7` solo hace `joblib.load` /
  `load_model` / `pickle.load` sobre artefactos ya existentes en el repo.
- **No lee Postgres para calcular scoring.** `history_store.py:1-5` lo declara: Redis es la
  única fuente de verdad operacional; Postgres es un espejo de solo-agregado para graficar.
- **No genera eventos.** Los produce `agent/` (señales reales) o `scripts/` (replay).
- **No sirve el frontend.** El dashboard es una app Vite separada que consume estos endpoints
  por HTTP cross-origin.
- **No tiene job programado ni scheduler.** El cierre de día calendario ocurre por reacción,
  cuando llega el primer evento de un día distinto (`hybrid_service.py:81`); si no llega
  ningún evento nuevo, el día nunca cierra.

---

## 2. Inventario de archivos

### 2.1 `api/app/scoring/` — código activo

| Archivo | Qué hace |
|---|---|
| `__init__.py` | Marcador de paquete, vacío. |
| `main.py` | Factory FastAPI, `load_dotenv()` **antes** de importar módulos que leen env en import-time, `lifespan` que carga artefactos, CORS, y los WARNINGs de modo degradado. |
| `routes.py` | Los 9 endpoints HTTP. `APIRouter` sin prefijo. |
| `schemas.py` | Modelos Pydantic de request/response (`EventoIn`, `EventoScoreOut`, `UmbralesConfig`, `HealthStatus`, ...). |
| `auth.py` | Dependencias de auth por `X-API-Key` en dos tiers, con fail-open deliberado. |
| `artifacts.py` | Carga read-only y única de los artefactos de Fase 3-6; inyecta `scripts/` en `sys.path` para reusar `_score_common` y `_audit_common`. |
| `features.py` | Feature engineering evento a evento: 8 features de secuencia LSTM + acumulador diario incremental de 8 features IsoForest (con entropía de Shannon). |
| `coverage.py` | `determine_coverage()` → `completa` / `parcial` / `sin_score`. |
| `isoforest_service.py` | Agregado diario incremental + `score_isoforest()` (decision_function → percentil empírico contra la referencia de train). |
| `lstm_service.py` | Buffer de chunks no solapados de 50 eventos, error de reconstrucción, `lstm_risk_user` como percentil. |
| `hybrid_service.py` | Orquestador `process_event()`: combina IF+LSTM, regla de piso, decaimiento exponencial, cierre de día, escritura a Postgres. |
| `config_store.py` | Umbrales editables en caliente, persistidos en Redis con fallback al JSON de artefactos + validación. |
| `redis_state.py` | Estado JSON por uid en Redis, dataclasses del estado, `update_state()` optimista (WATCH/MULTI/EXEC), stand-in de Redis en memoria. |
| `history_store.py` | Acceso SQLAlchemy a Postgres/Supabase: upsert de día cerrado + lecturas de historial. |
| `sql/001_create_historial_scores.sql` | DDL manual de `historial_scores`. Se ejecuta una sola vez a mano; sin Alembic (razón en `sql/001_create_historial_scores.sql:5-9`). |

### 2.2 `legacy/app/` — código muerto confirmado

Movido desde `api/app/` (renames staged, sin commitear). **Nada fuera de `legacy/` lo
importa**: un grep de `legacy` en el repo devuelve solo los propios archivos de la carpeta y
`README.md:34-35`. Además es estructuralmente inimportable:

| Archivo | Estado |
|---|---|
| `legacy/app/main.py` | Factory FastAPI anterior (`app.main:app`, puerto 8000), health/ready contra Supabase+Redis, registra `ingest_router`. |
| `legacy/app/config.py:21-24` | **Lanza `ValueError` en tiempo de import** si faltan `SUPABASE_URL`/`SUPABASE_SERVICE_KEY`. Basta esto para que todo el árbol legacy sea inimportable en un entorno de dev normal. |
| `legacy/app/routes/ingest.py:19` | `from ueba.scoring import ueba_scorer` — **ese módulo no existe en ningún lugar del repo**. ImportError duro. |
| `legacy/app/routes/ingestion.py` | Stub `POST /ingestion/logs` con respuesta enlatada y un `TODO`. Nunca registrado en `legacy/app/main.py`. |
| `legacy/app/routes/dashboard.py` | Stub `GET /dashboard/metrics` con números falsos hardcodeados. Nunca registrado. |
| `legacy/app/services/impossible_travel.py` | Haversine + `ImpossibleTravelCalculator(max_speed_kmh=900)`. Sin referencias. |
| `legacy/app/services/risk_scoring.py` | Scorer de juguete con `base_scores` fijos, comentado como "Dummy logic". Sin relación con el score híbrido real. |
| `legacy/app/services/{redis_service,supabase_service}.py`, `legacy/app/dependencies.py`, `legacy/app/models/schemas.py` | Andamiaje JWT/Supabase de la etapa anterior. |
| `legacy/README.md` | Lo declara explícitamente: fuera de alcance, roto, nunca importado. |

---

## 3. Flujo de ejecución principal

### 3.0 Arranque

`uvicorn app.scoring.main:app` → import de `main.py` → `load_dotenv()` en `main.py:17`
**antes** de importar `redis_state` e `history_store`, que leen `REDIS_URL` y
`SUPABASE_DB_URL` a nivel de módulo (razón comentada en `main.py:15-16`) →
`create_scoring_app()` (`main.py:56-71`) arma CORS (`GET`, `POST`, `PUT`) y monta el router →
en el `lifespan` (`main.py:47-53`): `_avisar_modos_degradados()` y luego `load_artifacts()`.

Si `load_artifacts()` falla, **la app no arranca**.

### 3.1 Flujo de escritura — `POST /eventos`

Es el único endpoint que muta el estado de scoring. `routes.py:31-35`:

```
post_evento(evento: EventoIn)
  → get_artifacts()
  → process_event(evento.uid, evento.model_dump(), artifacts)
  → EventoScoreOut(**result)
```

`process_event()` (`hybrid_service.py:58-152`) prepara valores puros fuera de la transacción
(`parse_event_time`, `event_date`, `uid_type`, `country` — `hybrid_service.py:64-67`) y luego
delega todo a `update_state(uid, _mutate)`. `_mutate` debe ser puro respecto a I/O porque se
reejecuta en cada reintento; por eso la escritura a Postgres queda **fuera**, en
`hybrid_service.py:149-151`.

Dentro de `_mutate` (`hybrid_service.py:72-147`), en orden:

1. `closed_day.clear()` y `state.total_events += 1` — `hybrid_service.py:73-74`.
2. **Corte temprano** (`hybrid_service.py:76-79`): si `uidType == "ipaddress"` **o**
   `total_events > SERVICE_ACCOUNT_VOLUME_THRESHOLD` (500 000) → respuesta `sin_score` con
   `accion_sugerida = "Fuera de alcance del scoring."` y retorno inmediato. No se calcula nada.
3. **Cierre de día calendario** (`hybrid_service.py:81-93`): si el `iso_day.date` guardado
   difiere del `event_date` y existe `last_day_score`, se pliega el día anterior dentro del
   ancla con `_fold_in_closed_day()` (`hybrid_service.py:37-45`) y se arma el dict
   `closed_day` para Postgres. **El ancla solo avanza acá.**
4. **Camino LSTM**: `compute_lstm_event_features()` (`features.py:59-98`) produce
   `type_encoded, hour_sin, hour_cos, dow_sin, dow_cos, time_delta_sec, country_changed, type_changed`
   (`features.py:19-22`). `update_lstm_buffer()` (`lstm_service.py:29-48`) descarta el evento
   del buffer si su `type` no estaba en el vocabulario de train (`lstm_service.py:33-34`); al
   llegar a `SEQUENCE_LENGTH = 50` (`lstm_service.py:19`) corre inferencia sobre el chunk,
   acumula el error y **reinicia el buffer** (ventanas no solapadas).
5. Se actualiza `state.continuity` con `(time, country, type)` de este evento
   (`hybrid_service.py:103`).
6. **Camino IsoForest**: `update_daily_aggregate()` (`isoforest_service.py:48-59`) acumula el
   evento en el día; si el día cambió, arranca un acumulador limpio. `score_isoforest()`
   (`isoforest_service.py:69-82`) escala las 8 features (`features.py:25-28`), corre
   `decision_function` y `predict`, y convierte a percentil con
   `to_risk_percentile(..., higher_is_riskier=False)`.
   Off-hours definido como `hour < 7 or hour > 20` (`features.py:129`).
7. **Cobertura**: `determine_coverage(uid_type, total_events, chunks_completed)`
   (`coverage.py:26-33`).
8. **Combinación** (`hybrid_service.py:110-118`):
   - `cobertura == "completa"` → `combine_weighted_average(risk_iso, lstm_risk_user, w_iso=0.5)`
   - si no → solo IsoForest, y `is_anomaly_lstm_user = False`
9. `state.last_day_score` se guarda como el score del día **pre-decaimiento**
   (`hybrid_service.py:120`).
10. **Decaimiento provisional** (`hybrid_service.py:122-125`): se pliega el score de hoy
    sobre el ancla del último día cerrado, con `vida_media_dias = 3.0`. El resultado es el
    `risk_score_hibrido` devuelto, **pero el ancla no se persiste** — el modelo de
    decaimiento fue validado con una observación por día (`hybrid_service.py:4-11`).
11. **Nivel con regla de piso** (`hybrid_service.py:127-132`): `get_umbrales(artifacts)` lee
    Redis en **cada evento**; `assign_nivel_con_piso` eleva el nivel a `alto` si
    `is_anomaly_iso OR is_anomaly_lstm_user`, sin degradar un nivel ya superior.
12. Se guarda el snapshot `last_risk_score_hibrido` / `last_nivel_sugerido` /
    `last_cobertura` / `last_accion_sugerida` (`hybrid_service.py:134-137`) para que
    `GET /usuarios/{uid}/score` no recalcule.

Fuera de `_mutate`: si `closed_day` quedó poblado, `write_closed_day(**closed_day)`
(`hybrid_service.py:150-151`).

### 3.2 Flujos de lectura

**Contra Redis (estado vivo):**

- `GET /usuarios/{uid}/score` (`routes.py:38-49`): `load_state(uid)` y devuelve los campos
  `last_*`. **No recalcula nada.** 404 si `state.last_cobertura is None`.
- `GET /usuarios` (`routes.py:94-112`): `list_uids()` (SCAN sobre `scoring:*`), ordena en
  Python, corta la página, y hace un `GET` por uid de la página. `total` es la cantidad
  total de uids, no la de la página.
- `GET /config/umbrales` (`routes.py:115-118`): override de Redis, o el JSON de artefactos.

**Contra Postgres (historial de días cerrados):**

- `GET /usuarios/historial` (`routes.py:77-91`): `SELECT DISTINCT uid`, con degradación
  explícita a `postgres_ok=false`.
- `GET /usuarios/{uid}/historial` (`routes.py:58-74`): filas del uid, `ORDER BY fecha DESC`.

**Sin dependencia de estado:**

- `GET /health` (`routes.py:130-156`): booleanos por artefacto + `redis.ping()`.

### 3.3 Flujo de escritura de configuración — `PUT /config/umbrales`

`routes.py:121-127` → `set_umbrales(config.as_dict())` → `_validate_umbrales()`
(`config_store.py:30-44`) → `SET scoring:config:umbrales`. Un `ValueError` de validación se
traduce a **400**. Como `get_umbrales` se llama dentro de `_mutate` en cada evento
(`hybrid_service.py:127`), el cambio tiene efecto en el evento siguiente, sin reinicio.

### 3.4 Flujo de reset — `POST /usuarios/{uid}/reset`

`routes.py:52-55` → `reset_state(uid)` → `DEL scoring:{uid}`. **No toca Postgres ni
`scoring:config:umbrales`**: el historial de ese uid y los umbrales modificados sobreviven al
reset. Consecuencia documentada en [DEMO.md](../../DEMO.md).

---

## 4. Dependencias externas

### Librerías

`fastapi`, `uvicorn`, `pydantic`, `python-dotenv`, `redis`, `sqlalchemy`, `psycopg2-binary`,
`joblib`, `numpy`, `tensorflow`/`keras` (vía `_audit_common`), `scikit-learn` (los modelos
serializados). `api/requirements.txt` además arrastra dependencias del app legacy (§8).

### Servicios externos

| Servicio | Uso | Config |
|---|---|---|
| **Redis** | Estado por uid + override de umbrales | `REDIS_URL` (`redis_state.py:19`), default `redis://localhost:6379/0`, `socket_connect_timeout=5` (`redis_state.py:97-99`) |
| **Postgres / Supabase** | Tabla `historial_scores` (espejo de días cerrados) | `SUPABASE_DB_URL` (`history_store.py:16`), Direct Connect + `psycopg2`, `pool_size=2, max_overflow=3, pool_pre_ping=True, connect_timeout=3` (`history_store.py:26-32`) |
| **Filesystem** | Artefactos de modelo, en `load_artifacts()` (`artifacts.py:57-75`): `scripts/models/isolation_forest.joblib`, `scripts/models/lstm_threshold.pkl`, `data/feature/{scaler_isoforest,scaler_lstm,type_encoding}.pkl`, `models/score_hibrido/{config_score_hibrido.json,iso_train_reference.pkl,lstm_user_mean_error_train_reference.pkl}` | Rutas derivadas de `REPO_ROOT = Path(__file__).resolve().parents[3]` (`artifacts.py:20`) |

### Comunicación con las otras carpetas

| Contraparte | Medio | Detalle |
|---|---|---|
| `agent/` | HTTP entrante | Solo `POST /eventos`, con `X-API-Key` = `SCORING_ADMIN_KEY`. La API no inicia ninguna conexión hacia el agente. |
| `frontend/` | HTTP entrante cross-origin | 6 endpoints de lectura + `PUT /config/umbrales`. CORS controlado por `SCORING_CORS_ORIGINS` (`main.py:63`), default `http://localhost:5173`. |
| `scripts/` | HTTP entrante **y** import in-process | `simulator.py` habla por HTTP; `run_regression_test.py` y `ensayo_demo_pep.py` importan `app.scoring.main` directamente con `SCORING_FAKE_REDIS=1`. |
| `scripts/` | Import de módulo | `artifacts.py:22-26` inserta `scripts/` en `sys.path` para importar `_score_common` y `_audit_common`. **La API depende de `scripts/` en runtime**, no solo en desarrollo. |

---

## 5. Estado y persistencia

### Redis

Cliente singleton de módulo (`get_redis_client`, `redis_state.py:91-100`).

| Clave | Tipo | Escrita por | Contenido |
|---|---|---|---|
| `scoring:{uid}` | string con un blob JSON | `save_state` (`redis_state.py:199-200`), `update_state` (`redis_state.py:226`) | El `UserScoringState` completo |
| `scoring:config:umbrales` | string JSON | `set_umbrales` (`config_store.py:25-27`) | Override global de umbrales |

**No hay TTL en ninguna clave.** No existe ninguna llamada a `expire`, `setex` ni `ttl` en el
código. Cada `scoring:{uid}` vive indefinidamente hasta un `POST /reset` explícito.

Contenido de `UserScoringState` (`redis_state.py:103-155`):

- `continuity`: `last_time`, `last_country`, `last_type` — alimenta `time_delta_sec`,
  `country_changed`, `type_changed`.
- `lstm`: `buffer` (hasta 49 vectores crudos de 8 floats), `chunks_completed`, `error_sum`.
- `iso_day`: acumulador del día calendario UTC en curso — `date`, `n_events`,
  `distinct_types[]`, `distinct_countries[]`, `n_file_events`, `n_login_events`, `sum_hours`,
  `n_off_hours`, `type_counts{}`.
- `hybrid_anchor`: `date` + `score` del último día **cerrado** (ancla de la recursión de
  decaimiento).
- `total_events`, `last_day_score`, y el snapshot de respuesta `last_risk_score_hibrido` /
  `last_nivel_sugerido` / `last_cobertura` / `last_accion_sugerida`.

**Concurrencia**: `update_state()` (`redis_state.py:207-233`) hace
`WATCH key → GET → mutate → MULTI → SET → EXEC`, reintentando hasta 5 veces ante
`WatchError` y lanzando `RuntimeError` al agotarlas.

**Enumeración**: `list_uids()` (`redis_state.py:165-174`) usa `scan_iter(match="scoring:*")`,
nunca `KEYS`, y filtra la clave de config vía `CONFIG_KEY_SUFFIX` (`redis_state.py:162`).

**Stand-in en memoria**: con `SCORING_FAKE_REDIS=1`, `get_redis_client()` devuelve
`_InMemoryRedis` (`redis_state.py:22-49`) con su `_InMemoryPipeline`
(`redis_state.py:52-79`). El estado vive solo en el proceso y no se comparte entre workers.

### Postgres

Tabla `historial_scores` (`sql/001_create_historial_scores.sql:11-25`):

`id BIGSERIAL PK`, `uid TEXT NOT NULL`, `fecha DATE NOT NULL`,
`risk_score_hibrido DOUBLE PRECISION`, `nivel_sugerido TEXT`, `cobertura TEXT NOT NULL`,
`accion_sugerida TEXT NOT NULL`, `cierre_de_dia BOOLEAN NOT NULL DEFAULT TRUE`,
`created_at TIMESTAMPTZ DEFAULT now()`, `UNIQUE (uid, fecha)`, índice `(uid, fecha DESC)`.

Escritura única: `write_closed_day()` (`history_store.py:36-71`), un
`INSERT ... ON CONFLICT (uid, fecha) DO UPDATE`. Se dispara solo cuando un día calendario
cierra. **Vida: permanente**, no hay purga ni retención en el código.

### En memoria del proceso

- `_artifacts: Artifacts | None` (`artifacts.py:47`) — cargado una vez en el lifespan, vive
  toda la corrida del proceso.
- `_redis_client` (`redis_state.py:82`) y `_engine` (`history_store.py:18`) — singletons
  perezosos.
- El store de `_InMemoryRedis` cuando el fake está activo.

---

## 6. Puntos de configuración

### Variables de entorno leídas por la API activa

| Variable | Dónde | Default | Efecto |
|---|---|---|---|
| `REDIS_URL` | `redis_state.py:19` (import-time) | `redis://localhost:6379/0` | Conexión a Redis |
| `SCORING_FAKE_REDIS` | `redis_state.py:88` | sin setear | `== "1"` → stand-in en memoria. **Uso de demo/test.** |
| `SUPABASE_DB_URL` | `history_store.py:16` (import-time) | ninguno → `RuntimeError` en `get_engine` | Historial en Postgres |
| `SCORING_API_KEY` | `auth.py:23`, `auth.py:31` | sin setear | Tier dashboard. Sin setear → tier deshabilitado |
| `SCORING_ADMIN_KEY` | `auth.py:23`, `auth.py:35`, `auth.py:50` | sin setear | Tier admin. Sin setear → escrituras sin auth |
| `SCORING_CORS_ORIGINS` | `main.py:63` | `http://localhost:5173` | Orígenes permitidos, separados por coma |

Las cinco primeras se cargan vía `load_dotenv()` (`main.py:17`).

### Configuración en caliente

**Solo `umbrales`.** `PUT /config/umbrales` persiste en Redis y `get_umbrales()`
(`config_store.py:19-22`) lo lee en cada evento con fallback al JSON. Reglas de validación
(`config_store.py:30-44`): exactamente los 4 niveles, `bajo.low == 0.0`, `low < high` en cada
rango, contigüidad sin huecos ni solapes, y `critico.high >= 100.0`.

El paso de demo que baja el umbral `alto`, y el hecho de que el reset **no** lo revierte,
están documentados en [DEMO.md](../../DEMO.md); no se reproducen acá.

### Configuración fija (no editable en runtime)

De `models/score_hibrido/config_score_hibrido.json`:

```json
"w_iso": 0.5,
"vida_media_dias": 3.0,
"umbrales": { "bajo": [0,40], "medio": [40,70], "alto": [70,90], "critico": [90,100.0001] },
"regla_piso": { "nivel_minimo": "alto" }
```

`w_iso`, `vida_media_dias` y `regla_piso` son deliberadamente fijos
(`config_store.py:3-6`).

Constantes hardcodeadas en código: `SEQUENCE_LENGTH = 50` (`lstm_service.py:19`),
`LSTM_USER_PERCENTIL_PISO = 95.0` (`lstm_service.py:20`),
`SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000` (`hybrid_service.py:26` **y**
`coverage.py:19`), off-hours `hour < 7 or hour > 20` (`features.py:129`),
`max_retries = 5` de `update_state` (`redis_state.py:210`).

### Sin flags de CLI

La API no tiene argparse propio; lo configurable por línea de comandos es lo que expone
`uvicorn` (`--host`, `--port`, `--reload`, workers).

---

## 7. Manejo de errores y modos degradados

### Anunciado al arrancar

`_avisar_modos_degradados()` (`main.py:31-44`), tres WARNINGs posibles:

1. `SCORING_FAKE_REDIS=1` → el estado no persiste ni se comparte entre workers.
2. Sin ninguna key → **toda la API queda abierta**.
3. Con `SCORING_API_KEY` pero sin `SCORING_ADMIN_KEY` → `POST /eventos` y
   `POST /usuarios/{uid}/reset` quedan sin auth.

### Autenticación

Header `X-API-Key`, comparado con `hmac.compare_digest` (`auth.py:43`, `auth.py:53`).

- `require_api_key` (`auth.py:38-45`) acepta cualquiera de las dos keys (admin es superset) →
  **401** si falla.
- `require_admin_key` (`auth.py:48-55`) exige exactamente `SCORING_ADMIN_KEY` → **403** si falla.
- **Fail-open en dos niveles**: sin ninguna key, ambas dependencias retornan sin validar
  (`auth.py:41-42`, `auth.py:51-52`); con solo `SCORING_API_KEY`, las lecturas quedan
  protegidas pero las escrituras no. Es deliberado y está declarado en `auth.py:8-12`.
- `GET /health` **no tiene ninguna dependencia de auth** (`routes.py:130`).

### Redis caído

| Endpoint | Comportamiento |
|---|---|
| `GET /health` | Captura `redis.exceptions.RedisError` (`routes.py:152-153`) → `redis_ok=false`, `status="degraded"`. |
| Todos los demás | **Sin protección.** `POST /eventos`, `GET /usuarios`, `GET /usuarios/{uid}/score`, `GET`/`PUT /config/umbrales` llaman a Redis sin `try/except`: un `ConnectionError` se propaga como **500 no manejado**. No existe exception handler global en `create_scoring_app()` (`main.py:56-71`). |
| `update_state` con 5 reintentos agotados | `RuntimeError` (`redis_state.py:233`) → también 500. |

### Postgres caído o `SUPABASE_DB_URL` ausente

| Camino | Comportamiento |
|---|---|
| Escritura (`write_closed_day`) | `except Exception: logger.exception(...)` (`history_store.py:70-71`). **Se traga todo, por diseño**: `POST /eventos` nunca falla por Postgres. El costo es la pérdida silenciosa de historial. |
| `GET /usuarios/historial` | `list_historial_uids` loguea y **re-lanza** (`history_store.py:86-88`); la ruta captura estrictamente `SQLAlchemyError` y `RuntimeError` (`routes.py:83-89`) y devuelve `postgres_ok=false`. El comentario explica por qué otras excepciones sí se propagan. |
| `GET /usuarios/{uid}/historial` | `get_historial` captura todo y devuelve `[]` (`history_store.py:119-121`). El cliente **no puede distinguir "sin historial" de "Postgres caído"** — `HistorialScoresOut` no tiene campo `postgres_ok`. |

### Artefactos ausentes o ilegibles

`load_artifacts()` (`main.py:51`) lanza `FileNotFoundError` dentro del lifespan y **la app no
arranca**. Si por algún motivo se llega a `get_artifacts()` sin haberlos cargado, lanza
`RuntimeError` (`artifacts.py:94`), que `GET /health` captura (`routes.py:146-147`) pero
`POST /eventos` no.

### Validación de entrada

- `EventoIn` (`schemas.py:8-17`) valida tipos; un payload mal formado da 422 de FastAPI.
- `PUT /config/umbrales` mapea `ValueError` → **400** (`routes.py:125-126`).
- Los límites de paginación se **recortan en vez de rechazarse**: `routes.py:62` (1..365),
  `routes.py:79` (1..1000), `routes.py:96-97` (limit 1..200, offset ≥ 0).
- `parse_event_time` (`features.py:37-38`) no está protegido: un `time` no ISO produce
  `ValueError` → 500.

---

## 8. Observaciones e inconsistencias detectadas

Sin corregir. Ordenadas por relevancia.

1. **Docker publica el puerto equivocado.** `docker_config/docker-compose.yml:8-9` mapea
   `"8000:8000"` mientras el contenedor escucha en **8001** (`docker_config/Dockerfile.api:10`).
   La API containerizada no es alcanzable por ningún puerto. Solo funciona la ruta manual de
   `README.md:32`.

2. **El servicio `api` de Docker no puede cargar artefactos.** `artifacts.py:20` calcula
   `REPO_ROOT = Path(__file__).resolve().parents[3]`. Dentro del contenedor el archivo es
   `/app/app/scoring/artifacts.py`, así que `parents[3]` es `/`, y las rutas quedan en
   `/data/feature`, `/scripts`, `/models/score_hibrido`. El compose solo monta `../api:/app`
   (`docker-compose.yml:17`), por lo que `load_artifacts()` fallaría en el lifespan.

3. **El compose pasa variables que la API no usa y omite las que sí.**
   `docker-compose.yml:10-13` inyecta `HMAC_SECRET_KEY` y `ANONYMIZATION_SALT` (que ningún
   módulo del path activo lee) y **no** define `SUPABASE_DB_URL`, `SCORING_API_KEY`,
   `SCORING_ADMIN_KEY` ni `SCORING_CORS_ORIGINS`. La API containerizada correría sin auth y
   sin historial.

4. **El README anuncia "Impossible Travel" que el path activo no implementa.**
   `README.md:4` lo lista como detección. En el PDP vivo lo único relacionado es un proxy: la
   feature `country_changed` (`features.py:88`) y el agregado `n_distinct_countries`
   (`features.py:150`). La lógica real de haversine/velocidad existe en dos archivos sin
   ningún import: `legacy/app/services/impossible_travel.py` y `ml_core/travel_logic.py` —
   que además son duplicados entre sí. Es la mayor divergencia documentación↔código.

5. **`README.md:21` indica `docker-compose up -d db redis`, pero no existe un servicio `db`**
   en `docker_config/docker-compose.yml`. El comando falla. Además, el compose vive en
   `docker_config/`, así que un `docker-compose up` desde la raíz tampoco lo encuentra.

6. **Referencias a un archivo que ya no está en esa ruta.** `README.md:55` y el docstring
   `api/app/scoring/main.py:3` mencionan `api/app/main.py`; ese archivo fue movido a
   `legacy/app/main.py`.

7. **`PUT /config/umbrales` es una escritura de política protegida solo por el tier de
   dashboard** (`routes.py:121`, `require_api_key`). Esa key la hornea Vite en el bundle del
   frontend, y `.env.example:40-42` lo admite explícitamente ("no es secreto real"). Como los
   umbrales determinan cuándo el agente PEP mata procesos (`alto`) y deniega la carpeta
   (`critico`), cualquiera con acceso a devtools puede cambiar el comportamiento de
   enforcement del endpoint. Es la superficie de escalación de privilegios más directa del
   sistema.

8. **El fail-open parcial es más peligroso que el total.** Con `SCORING_API_KEY` seteada y
   `SCORING_ADMIN_KEY` sin setear, la API *parece* protegida (las lecturas piden key) pero
   `POST /eventos` y `POST /usuarios/{uid}/reset` quedan completamente abiertos
   (`auth.py:51-52`). Se avisa, pero solo en una línea de log al arrancar.

9. **`GET /health` es público y expone internals.** `routes.py:130` no tiene dependencia de
   auth y devuelve el detalle de qué artefactos cargaron más `redis_ok`.

10. **Ninguna clave de Redis tiene TTL.** `scoring:{uid}` crece con una clave por uid, sin
    expiración ni purga; solo un `POST /reset` explícito borra una.

11. **`GET /health` no distingue el Redis real del fake.** `_InMemoryRedis.ping()` siempre
    devuelve `True` (`redis_state.py:39-40`), así que con `SCORING_FAKE_REDIS=1` el health
    reporta `healthy`. Reconocido en [DEMO.md](../../DEMO.md).

12. **Degradación de Postgres inconsistente entre endpoints hermanos.**
    `list_historial_uids` re-lanza para que la ruta reporte `postgres_ok=false`
    (`history_store.py:86-88`), mientras `get_historial` devuelve `[]` y enmascara la caída
    (`history_store.py:119-121`). `HistorialScoresOut` (`schemas.py:61-63`) no tiene campo
    equivalente a `postgres_ok`.

13. **No hay exception handler global.** `create_scoring_app()` (`main.py:56-71`) no registra
    ninguno, así que cualquier problema de Redis sale como 500 con traceback en vez de un 503
    limpio. La app legacy sí tenía uno (`legacy/app/main.py:84-105`).

14. **Constante duplicada: `SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000`** está definida dos
    veces, en `hybrid_service.py:26` y en `coverage.py:19`. Deben mantenerse sincronizadas y
    nada lo verifica. Lo mismo aplica a `NIVEL_ORDEN`, presente en `config_store.py:16`, en
    `scripts/_score_common.py` y en `agent/enforcement.py:42`; y al literal de la clave de
    umbrales, en `config_store.py:15` (`"scoring:config:umbrales"`) versus el sufijo
    `CONFIG_KEY_SUFFIX = "config:umbrales"` de `redis_state.py:162`.

15. **La columna `cierre_de_dia` nunca se escribe.** Está en el DDL
    (`sql/001_create_historial_scores.sql:19`) pero `write_closed_day`
    (`history_store.py:50-58`) no la incluye en el INSERT: siempre toma el default. Columna
    vestigial.

16. **Módulos de seguridad sin ningún import.** `api/app/security/hmac_integrity.py`,
    `api/app/security/anonymization.py` y `api/security/crypto.py` no son importados por
    nadie (`agent`, `api`, `scripts`, `frontend`, `ml_core`). `README.md:232-237` documenta
    firma HMAC y uids hasheados como protecciones activas, pero la API de scoring almacena
    **uids en crudo** en Redis y Postgres y no firma nada. Además `api/security/crypto.py:20-24`
    **genera y escribe material de clave a disco en el primer import**, con un comentario que
    reconoce que no debería hacerlo.

17. **Dependencias sin uso en `api/requirements.txt`**: `aioredis`, `python-jose`,
    `cryptography`, `pydantic-settings` — remanentes del app legacy JWT/Supabase.

18. **La mayor parte de `.env.example` documenta configuración muerta.** `SUPABASE_URL`,
    `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_KEY`, `API_HOST`, `API_PORT`, `API_URL`,
    `ENVIRONMENT`, `ISOLATION_FOREST_CONTAMINATION`, `SCORE_THRESHOLD_ALERT`,
    `TIME_WINDOW_SECONDS`, `LANL_DATA_PATH`, `INJECTOR_RATE`, `LOG_LEVEL`,
    `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN` no son leídas por el path activo;
    la mayoría solo por `legacy/app/config.py:43-65`. A la inversa, **`SCORING_CORS_ORIGINS`
    es la única variable viva que falta en `.env.example`.**

19. **La API depende de `scripts/` en runtime.** `artifacts.py:22-26` inserta `scripts/` en
    `sys.path` para importar `_score_common` y `_audit_common`. Es una decisión declarada
    (evitar duplicar las fórmulas), pero significa que `scripts/` no es una carpeta auxiliar:
    es una dependencia de producción de la API.

20. **Fragilidad de orden de rutas.** `/usuarios/historial` (`routes.py:77`) se declara
    *después* de `/usuarios/{uid}/score` (`routes.py:38`) y `/usuarios/{uid}/historial`
    (`routes.py:58`). Hoy resuelve bien porque tiene un segmento menos, pero agregar una ruta
    `/usuarios/{uid}` la sombrearía.

21. **`EventoScoreOut(**result)` sin garantía de forma.** `routes.py:35` desempaqueta el dict
    que devuelve `process_event`; una discrepancia de claves sería un 500, no un error de
    validación legible.

22. **Working tree grande y sin commitear.** Los renames `api/app/* → legacy/app/*`, el
    borrado de `Dockerfile.agent` y la reescritura del compose están *staged pero no
    commiteados*. Los últimos commits (`inicio DB`, `Comienzo Dashboard`) son anteriores a
    toda esta reestructuración, así que el HEAD commiteado todavía apunta al `app.main:app`
    roto.

**No son inconsistencias — son decisiones deliberadas y documentadas:** la separación
día-cerrado / score provisional en `hybrid_service.py:4-11`; el fail-open de auth
(`auth.py:8-12`, anunciado al arrancar); el stand-in de Redis; la regla de "el historial
nunca se lee de vuelta" (`history_store.py:1-5`); la migración SQL manual con su deuda
técnica declarada (`sql/001_create_historial_scores.sql:5-9`); y `type_changed = 1` en el
primer evento de cada uid (`features.py:84-89`), réplica intencional de un comportamiento de
NaN de pandas del notebook de entrenamiento.

# Arquitectura actual — API de scoring / PDP (`api/app/scoring/`)

Relevamiento del código tal como está hoy. Documento de análisis, no documentación
oficial del proyecto. Para el historial de cambios por ronda de trabajo, ver
[ronda2_agente_cambios.md](../agente/ronda2_agente_cambios.md).

**Path real confirmado.** El módulo activo es `app.scoring.main:app`, servido en el
puerto **8001**:

- `docker_config/Dockerfile.api:10` → `CMD ["uvicorn", "app.scoring.main:app", "--host", "0.0.0.0", "--port", "8001"]`
- `README.md:32` y `README.md:59` → `uvicorn app.scoring.main:app --reload --port 8001`, corriendo desde `api/`
- `docker_config/docker-compose.yml:4-17` no define `command:`, así que el servicio `api` hereda ese CMD.

La app se construye en `create_scoring_app()` (`api/app/scoring/main.py:56`) y la instancia
de módulo está en `api/app/scoring/main.py:74`.

`api/app/` ya **no** contiene la app anterior: fue movida a `legacy/app/`. El rename está
**commiteado** (working tree limpio, HEAD `c2d3ed3`). Ver §2.2.

**Precondición (parcialmente mitigada):** `scripts/models/`, `data/feature/` y
`models/score_hibrido/` estaban gitignoreados y ausentes en un clon limpio. De los tres,
`data/feature/*.pkl` ya se genera en este entorno vía el pipeline de notebooks, y los tres
archivos de `models/score_hibrido/` (`iso_train_reference.pkl`,
`lstm_user_mean_error_train_reference.pkl`, `config_score_hibrido.json`) ahora se generan
corriendo `python scripts/export_train_references.py` (no requieren reentrenar). Los cuatro
binarios de `scripts/models/` (`isolation_forest.joblib`, `lstm_threshold.pkl`,
`lstm_autoencoder.keras`, `lstm_split_users.pkl`) siguen sin existir — solo se generan
corriendo manualmente `Fase4_forest.ipynb`/`Fase5_autoencoders.ipynb` — así que
`load_artifacts()` (`artifacts.py:57`) sigue fallando sin ellos, pero ahora con un mensaje de
log explícito en el `lifespan` (`main.py`) en vez de un `FileNotFoundError` crudo. Ver §7 y el
detalle en [arquitectura_scripts.md](../scripts/arquitectura_scripts.md).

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
| `routes.py` | Los **17** endpoints HTTP (recontado 2026-08-04; incluye `confirmar-accion` RF-11 y `/config/auditoria` RF-17, ausentes cuando se contaron 11). `APIRouter` sin prefijo. |
| `schemas.py` | Modelos Pydantic de request/response (`EventoIn`, `FeatureContribucion`, `EventoScoreOut`, `UmbralesConfig`, `AccionesConfig` (nuevo), `ReentrenamientoConfig`, `HealthStatus`, ...). |
| `auth.py` | Dependencias de auth por `X-API-Key` en dos tiers, con fail-open deliberado. |
| `artifacts.py` | Carga read-only y única de los artefactos de Fase 3-6; inyecta `scripts/` en `sys.path` para reusar `_score_common` y `_audit_common`. |
| `features.py` | Feature engineering evento a evento: 8 features de secuencia LSTM + acumulador diario incremental de 8 features IsoForest (con entropía de Shannon). |
| `coverage.py` | `determine_coverage()` → `completa` / `parcial` / `sin_score`. |
| `explainability.py` | **Nuevo.** `explicar_features()`: interpreta el vector ya escalado por IsoForest como z-scores y devuelve hasta 3 features que más se desvían de train (`TOP_N_FEATURES = 3`, `Z_SCORE_MINIMO = 1.0`). Explicabilidad, no altera el scoring. |
| `isoforest_service.py` | Agregado diario incremental + `score_isoforest()` (decision_function → percentil empírico contra la referencia de train) + `feature_dict_desde()` para reconstruir features sin nuevo evento. |
| `lstm_service.py` | Buffer de chunks no solapados de 50 eventos, error de reconstrucción, `lstm_risk_user` como percentil. |
| `hybrid_service.py` | Orquestador `process_event()`: combina IF+LSTM, regla de piso, decaimiento exponencial, cierre de día, explicabilidad, escritura a Postgres. |
| `config_store.py` | Umbrales **y** periodicidad de reentrenamiento editables en caliente, persistidos en Redis con fallback/default + validación. |
| `redis_state.py` | Estado JSON por uid en Redis, dataclasses del estado, `update_state()` optimista (WATCH/MULTI/EXEC), stand-in de Redis en memoria. |
| `history_store.py` | Acceso SQLAlchemy a Postgres/Supabase: upsert de día cerrado + lecturas de historial. |
| `sql/001_create_historial_scores.sql` | DDL manual de `historial_scores`. Se ejecuta una sola vez a mano; sin Alembic (razón en `sql/001_create_historial_scores.sql:5-9`). |

### 2.2 `legacy/app/` — código muerto confirmado

Movido desde `api/app/` (rename commiteado). **Nada fuera de `legacy/` lo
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

Es el único endpoint que muta el estado de scoring. `routes.py:42-46`:

```
post_evento(evento: EventoIn)
  → get_artifacts()
  → process_event(evento.uid, evento.model_dump(), artifacts)
  → EventoScoreOut(**result)
```

`process_event()` (`hybrid_service.py:60-156`) prepara valores puros fuera de la transacción
(`parse_event_time`, `event_date`, `uid_type`, `country` — `hybrid_service.py:66-70`) y luego
delega todo a `update_state(uid, _mutate)`. `_mutate` debe ser puro respecto a I/O porque se
reejecuta en cada reintento; por eso la escritura a Postgres queda **fuera**, en
`hybrid_service.py:154-155`.

Dentro de `_mutate` (`hybrid_service.py:74-151`), en orden:

1. `closed_day.clear()` y `state.total_events += 1` — `hybrid_service.py:75-76`.
2. **Corte temprano** (`hybrid_service.py:78-81`): si `uidType == "ipaddress"` **o**
   `total_events > SERVICE_ACCOUNT_VOLUME_THRESHOLD` (500 000) → respuesta `sin_score` con
   `accion_sugerida = "Fuera de alcance del scoring."` y retorno inmediato. No se calcula nada.
3. **Cierre de día calendario** (`hybrid_service.py:83-95`): si el `iso_day.date` guardado
   difiere del `event_date` y existe `last_day_score`, se pliega el día anterior dentro del
   ancla con `_fold_in_closed_day()` (`hybrid_service.py:39-47`) y se arma el dict
   `closed_day` para Postgres. **El ancla solo avanza acá.**
4. **Camino LSTM**: `compute_lstm_event_features()` (`features.py:59-98`) produce
   `type_encoded, hour_sin, hour_cos, dow_sin, dow_cos, time_delta_sec, country_changed, type_changed`
   (`features.py:19-22`). `update_lstm_buffer()` (`lstm_service.py:29-48`) descarta el evento
   del buffer si su `type` no estaba en el vocabulario de train (`lstm_service.py:33-34`); al
   llegar a `SEQUENCE_LENGTH = 50` (`lstm_service.py:19`) corre inferencia sobre el chunk,
   acumula el error y **reinicia el buffer** (ventanas no solapadas). El `LstmChunkResult`
   devuelto se asigna a `_chunk_result` (`hybrid_service.py:104`) y **nunca se usa** — ver §8.
5. Se actualiza `state.continuity` con `(time, country, type)` de este evento
   (`hybrid_service.py:105`).
6. **Camino IsoForest**: `update_daily_aggregate()` (`isoforest_service.py:48-59`) acumula el
   evento en el día; si el día cambió, arranca un acumulador limpio. `score_isoforest()`
   (`isoforest_service.py:76-89`) escala las 8 features (`features.py:25-28`), corre
   `decision_function` y `predict`, y convierte a percentil con
   `to_risk_percentile(..., higher_is_riskier=False)`.
   Off-hours definido como `hour < 7 or hour > 20` (`features.py:129`).
7. **Explicabilidad** (`hybrid_service.py:109`, nuevo): `explicar_features(feature_dict, artifacts)`
   (`explainability.py:35-52`) vuelve a transformar el **mismo** `feature_dict` con
   `scaler_isoforest.transform` — un segundo `transform` sobre el vector que
   `score_isoforest` ya había escalado en el paso anterior (ver §8, doble cómputo) — y
   devuelve hasta 3 features con `abs(z_score) >= 1.0`. Corre **dentro** de `_mutate`, o
   sea que se recalcula en cada reintento de la transacción.
8. **Cobertura**: `determine_coverage(uid_type, total_events, chunks_completed)`
   (`coverage.py:26-33`).
9. **Combinación** (`hybrid_service.py:113-121`):
   - `cobertura == "completa"` → `combine_weighted_average(risk_iso, lstm_risk_user, w_iso=0.5)`
   - si no → solo IsoForest, y `is_anomaly_lstm_user = False`
10. `state.last_day_score` se guarda como el score del día **pre-decaimiento**
    (`hybrid_service.py:123`).
11. **Decaimiento provisional** (`hybrid_service.py:125-128`): se pliega el score de hoy
    sobre el ancla del último día cerrado, con `vida_media_dias = 3.0`. El resultado es el
    `risk_score_hibrido` devuelto, **pero el ancla no se persiste** — el modelo de
    decaimiento fue validado con una observación por día (`hybrid_service.py:4-11`).
12. **Nivel con regla de piso** (`hybrid_service.py:130-134`): `get_umbrales(artifacts)` lee
    Redis en **cada evento**; `assign_nivel_con_piso` eleva el nivel a `alto` si
    `is_anomaly_iso OR is_anomaly_lstm_user`, sin degradar un nivel ya superior.
13. Se guarda el snapshot `last_risk_score_hibrido` / `last_nivel_sugerido` /
    `last_cobertura` / `last_accion_sugerida` (`hybrid_service.py:137-140`), más la clave
    nueva `explicacion` en el `response` (`hybrid_service.py:143-150`), para que
    `GET /usuarios/{uid}/score` **casi** no tenga que recalcular (ver §3.2: sí recalcula
    la explicación).

Fuera de `_mutate`: si `closed_day` quedó poblado, `write_closed_day(**closed_day)`
(`hybrid_service.py:154-155`). `_sin_score_response()` (`hybrid_service.py:50-57`, el
camino del corte temprano del paso 2) **no** incluye la clave `explicacion`; el default de
`schemas.py:33` la deja en `None`.

### 3.2 Flujos de lectura

**Contra Redis (estado vivo):**

- `GET /usuarios/{uid}/score` (`routes.py:49-67`): `load_state(uid)` y devuelve los campos
  `last_*`. **Ya no es un pass-through puro**: si `last_cobertura != "sin_score"` y
  `state.iso_day.date is not None` (`routes.py:56`), reconstruye el `feature_dict` del día
  con `feature_dict_desde()` (`isoforest_service.py:62-66`) y llama
  `explicar_features()` (`routes.py:57`) para devolver `explicacion`. Esto significa que
  el endpoint **ahora depende de `get_artifacts()`** — antes no tocaba artefactos — y que
  la explicación puede describir un día distinto al del score guardado (ver §8). 404 si
  `state.last_cobertura is None`.
- `GET /usuarios` (`routes.py:112-130`): `list_uids()` (SCAN sobre `scoring:*`), ordena en
  Python, corta la página, y hace un `GET` por uid de la página. `total` es la cantidad
  total de uids, no la de la página.
- `GET /config/umbrales` (`routes.py:133-136`): override de Redis, o el JSON de artefactos.
- `GET /config/acciones` (nuevo): `get_acciones()` lee Redis con fallback a
  `ACCIONES_DEFAULT` (`config_store.py`) — mismo patrón que `get_umbrales`.
- `GET /config/reentrenamiento` (`routes.py:148-150`, nuevo): `get_periodo_reentrenamiento()`
  lee Redis con fallback al default de 30 días (`config_store.py:60-64`).

**Contra Postgres (historial de días cerrados):**

- `GET /usuarios/historial` (`routes.py:95-109`): `SELECT DISTINCT uid`, con degradación
  explícita a `postgres_ok=false`.
- `GET /usuarios/{uid}/historial` (`routes.py:76-92`): filas del uid, `ORDER BY fecha DESC`.

**Sin dependencia de estado:**

- `GET /health` (`routes.py:164-190`): booleanos por artefacto + `redis.ping()`.

### 3.3 Flujo de escritura de configuración — `PUT /config/umbrales`

`routes.py:139-145` → `set_umbrales(config.as_dict())` → `_validate_umbrales()`
(`config_store.py:43-57`) → `SET scoring:config:umbrales`. Un `ValueError` de validación se
traduce a **400**. Como `get_umbrales` se llama dentro de `_mutate` en cada evento
(`hybrid_service.py:130`), el cambio tiene efecto en el evento siguiente, sin reinicio.

### 3.3b Flujo de escritura de configuración — `PUT /config/acciones`

Mismo patrón que 3.3: `routes.py` → `set_acciones(config.as_dict())` →
`_validate_acciones()` (`config_store.py`: exactamente los 4 niveles, cada `accion_id`
uno de `ACCIONES_VALIDAS = ("alertar", "terminar_procesos", "denegar_carpeta",
"terminar_y_denegar")`) → `SET scoring:config:acciones`. Un `ValueError` de validación se
traduce a **400**. `get_acciones()` se llama dentro de `_mutate` en cada evento
(`hybrid_service.py`), el cambio tiene efecto en el evento siguiente, sin reinicio ni
redeploy (ver [arquitectura_agent.md](../agente/arquitectura_agent.md) §8 punto 14).

### 3.4 Flujo de reset — `POST /usuarios/{uid}/reset`

`routes.py:70-73` → `reset_state(uid)` → `DEL scoring:{uid}`. **No toca Postgres ni
`scoring:config:umbrales`**: el historial de ese uid y los umbrales modificados sobreviven al
reset. Consecuencia documentada en [DEMO.md](../../DEMO.md).

### 3.4b Flujo de confirmación de mitigación — `POST /usuarios/{uid}/confirmar-accion` (RF-11, agregado 2026-08-04)

`routes.py:87-108`, gateado por `Depends(require_admin_key)`. El agente reporta que una
mitigación decidida por la API (`accion_id`) efectivamente se ejecutó (o falló) en el host —
la ruta **solo registra el reporte**, no valida contra el `accion_id` que la API había
devuelto originalmente (docstring `routes.py:93-97`). Escribe
`state.last_confirmacion_accion_id/estado/timestamp/detalle` (`routes.py:99-102`) — no
Postgres, no dispara reintento ni alerta si `estado` reporta fallo. Llamado por el agente
desde `agent/main.py:143-177` solo para acciones en `ACCIONES_CONFIRMABLES` (excluye
`alertar`) y solo fuera de `dry_run`; ver
[arquitectura_agent.md](../agente/arquitectura_agent.md) §"HTTP — comunicación con `api/`".

### 3.4c Flujo de auditoría de políticas — `POST`/`GET /config/auditoria` (RF-17, agregado 2026-08-04)

`routes.py:220-247`. `POST /config/auditoria` (`write_audit_entry`, `history_store.py:130-158`)
registra en Postgres (`historial_politicas`, `sql/002_create_historial_politicas.sql`) un
cambio de política ya aplicado en Redis vía §3.3/3.3b/3.5 — es un log de auditoría, no un
cuarto parámetro hot-config: no se lee en el pipeline de scoring por evento, a diferencia de
umbrales/acciones/reentrenamiento (§6). Best-effort: responde 200 aunque Postgres falle
(excepción tragada y logueada, `history_store.py:157-158`). `GET /config/auditoria`
(`list_audit_entries`) sí re-lanza sobre falla de Postgres, y la ruta traduce eso a
`postgres_ok=false` en la respuesta en vez de un 500. Consumido por
`frontend/src/pages/AuditoriaPage.tsx`. Verificación end-to-end contra Postgres real:
bloqueada, ver [dependencias_upstash_supabase.md](dependencias_upstash_supabase.md) §3.

### 3.5 Flujo de escritura de configuración — `PUT /config/reentrenamiento` (nuevo)

`routes.py:153-161` → `set_periodo_reentrenamiento(config.periodo_dias)` →
`_validate_periodo_reentrenamiento()` (`config_store.py:72-77`, rango 1..365) →
`SET scoring:config:reentrenamiento`. Un `ValueError` se traduce a **400**. El body puede
incluir `reentrenamiento_automatico` y `nota`; ambos se **ignoran silenciosamente** — solo
`periodo_dias` se persiste, y la respuesta se reconstruye con los defaults del schema
(`routes.py:161`, `schemas.py:87-91`). **No existe ningún endpoint, scheduler ni background
task que ejecute un reentrenamiento**; el docstring de la ruta lo declara explícitamente
(`routes.py:155-156`) y `config_store.py:9-14` explica por qué: no hay pipeline de
entrenamiento reutilizable en el repositorio, solo notebooks manuales
(`scripts/Fase4_forest.ipynb`, `scripts/Fase5_autoencoders.ipynb`). Detalle completo en
[docs/xai_y_reentrenamiento.md](xai_y_reentrenamiento.md).

---

## 4. Dependencias externas

### Librerías

`fastapi`, `uvicorn`, `pydantic`, `python-dotenv`, `redis`, `sqlalchemy`, `psycopg2-binary`,
`joblib`, `numpy`, `pandas`, `scipy`, `requests`, `tensorflow`/`keras` (vía `_audit_common`),
`scikit-learn` (los modelos serializados). `api/requirements.txt` además arrastra
dependencias del app legacy (§8). `pandas`/`scipy`/`requests` no se importan directamente
desde `api/app/scoring/` — llegan arrastradas por `scripts/_score_common.py` y
`scripts/_audit_common.py` (ver §8, dependencia inversa hacia `scripts/`).

### Servicios externos

| Servicio | Uso | Config |
|---|---|---|
| **Redis** | Estado por uid + override de umbrales | `REDIS_URL` (`redis_state.py:19`), default `redis://localhost:6379/0`, `socket_connect_timeout=5` (`redis_state.py:97-99`) |
| **Postgres / Supabase** | Tabla `historial_scores` (espejo de días cerrados) | `SUPABASE_DB_URL` (`history_store.py:16`), Direct Connect + `psycopg2`, `pool_size=2, max_overflow=3, pool_pre_ping=True, connect_timeout=3` (`history_store.py:26-32`) |
| **Filesystem** | Artefactos de modelo, en `load_artifacts()` (`artifacts.py:57-75`): `scripts/models/isolation_forest.joblib`, `scripts/models/lstm_threshold.pkl`, `data/feature/{scaler_isoforest,scaler_lstm,type_encoding}.pkl`, `models/score_hibrido/{config_score_hibrido.json,iso_train_reference.pkl,lstm_user_mean_error_train_reference.pkl}` | Rutas derivadas de `REPO_ROOT = Path(__file__).resolve().parents[3]` (`artifacts.py:20`) |

### Comunicación con las otras carpetas

| Contraparte | Medio | Detalle |
|---|---|---|
| `agent/` | HTTP entrante | `POST /eventos` y, desde el fix RF-11 (2026-08-04), también `POST /usuarios/{uid}/confirmar-accion` (§3.4b) — ya no es "solo un endpoint". Ambos con `X-API-Key` = `SCORING_ADMIN_KEY`. La API no inicia ninguna conexión hacia el agente. |
| `frontend/` | HTTP entrante cross-origin | Lecturas + `PUT /config/umbrales` + `PUT /config/acciones` + `PUT /config/reentrenamiento` + `POST/GET /config/auditoria` (RF-17, §3.4c) + `POST /auth/login`. CORS controlado por `SCORING_CORS_ORIGINS` (`main.py:63`), default `http://localhost:5173`. |
| `scripts/` | HTTP entrante **y** import in-process | `simulator.py` habla por HTTP; `run_regression_test.py` y `ensayo_demo_pep.py` importan `app.scoring.main` directamente con `SCORING_FAKE_REDIS=1`. |
| `scripts/` | Import de módulo | `artifacts.py:22-26` inserta `scripts/` en `sys.path` para importar `_score_common` y `_audit_common`. **La API depende de `scripts/` en runtime**, no solo en desarrollo. |

---

## 5. Estado y persistencia

### Redis

Cliente singleton de módulo (`get_redis_client`, `redis_state.py:91-100`).

| Clave | Tipo | Escrita por | Contenido |
|---|---|---|---|
| `scoring:{uid}` | string con un blob JSON | `update_state` (`redis_state.py:229`). `save_state` (`redis_state.py:202-203`) existe pero **nunca se llama** (código muerto, ver §8) | El `UserScoringState` completo |
| `scoring:config:umbrales` | string JSON | `set_umbrales` (`config_store.py:38-40`) | Override global de umbrales |
| `scoring:config:reentrenamiento` | string JSON | `set_periodo_reentrenamiento` (`config_store.py:69`, nuevo) | `{"periodo_dias": int}` |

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
  `last_nivel_sugerido` / `last_cobertura` / `last_accion_sugerida` / **`last_accion_id`**
  (`redis_state.py:156`, agregado 2026-08-04 tras
  [rf11_accionid_alertas_20260803.md](../general/rf11_accionid_alertas_20260803.md) — antes
  de este campo, `GET /usuarios/{uid}/score` devolvía `accion_id: null` siempre porque el
  dataclass no lo tenía).
- `last_confirmacion_accion_id` / `last_confirmacion_estado` / `last_confirmacion_timestamp` /
  `last_confirmacion_detalle` — reporte de RF-11 (§3.4b), escrito por
  `POST /usuarios/{uid}/confirmar-accion`, nunca leído por el pipeline de scoring.

**Concurrencia**: `update_state()` (`redis_state.py:210-236`) hace
`WATCH key → GET → mutate → MULTI → SET → EXEC`, reintentando hasta 5 veces ante
`WatchError` y lanzando `RuntimeError` al agotarlas.

**Enumeración**: `list_uids()` (`redis_state.py:168-177`) usa `scan_iter(match="scoring:*")`,
nunca `KEYS`, y filtra las claves de config vía **prefijo** `CONFIG_KEY_PREFIX = "config:"`
(`redis_state.py:165`, `:174`) — antes era `CONFIG_KEY_SUFFIX` con match por nombre exacto;
el prefijo cubre ahora ambas claves de config (umbrales y reentrenamiento) sin tener que
listarlas una por una. Efecto secundario: un uid real que empezara con `config:` quedaría
excluido por error (irrelevante con uids de CLUE-LDS).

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

Son **tres**, no una:

1. **Umbrales.** `PUT /config/umbrales` persiste en Redis y `get_umbrales()`
   (`config_store.py:32-35`) lo lee en cada evento con fallback al JSON. Reglas de
   validación (`config_store.py:43-57`): exactamente los 4 niveles, `bajo.low == 0.0`,
   `low < high` en cada rango, contigüidad sin huecos ni solapes, y `critico.high >= 100.0`.
2. **Mapeo nivel→acción** (nuevo). `PUT /config/acciones` persiste en Redis y
   `get_acciones()` (`config_store.py`) lo lee en cada evento con fallback a
   `ACCIONES_DEFAULT` — mismo patrón exacto que `umbrales`, reemplaza al antiguo dict
   `ACCION_ID` hardcodeado en `hybrid_service.py`. Reglas de validación: exactamente los 4
   niveles, cada `accion_id` uno de `ACCIONES_VALIDAS` (4 valores conocidos).
3. **Periodicidad de reentrenamiento** (nuevo). `PUT /config/reentrenamiento` persiste
   `periodo_dias` en Redis con default 30 y rango válido 1..365
   (`config_store.py:26-29`, `:72-77`); `get_periodo_reentrenamiento()`
   (`config_store.py:60-64`) puede lanzar `KeyError`/`ValueError` sin capturar si la clave
   existe con un JSON sin `periodo_dias` o no numérico (mismo patrón de fragilidad que
   `get_umbrales`). **No dispara ningún reentrenamiento** — ver §3.5.

El paso de demo que baja el umbral `alto`, y el hecho de que el reset **no** lo revierte,
están documentados en [DEMO.md](../../DEMO.md); no se reproducen acá.

**Nota 2026-08-04**: siguen siendo tres, no cuatro — RF-17 (`POST/GET /config/auditoria`,
§3.4c) no es un cuarto parámetro hot-config, es un log de auditoría de cambios ya aplicados a
estos tres. No se lee en el pipeline de scoring por evento como sí lo hacen `get_umbrales`/
`get_acciones`/`get_periodo_reentrenamiento`.

### Configuración fija (no editable en runtime)

De `models/score_hibrido/config_score_hibrido.json`:

```json
"w_iso": 0.5,
"vida_media_dias": 3.0,
"umbrales": { "bajo": [0,40], "medio": [40,70], "alto": [70,90], "critico": [90,100.0001] },
"regla_piso": { "nivel_minimo": "alto" }
```

`w_iso`, `vida_media_dias` y `regla_piso` son deliberadamente fijos
(`config_store.py:3-7`).

Constantes hardcodeadas en código: `SEQUENCE_LENGTH = 50` (`lstm_service.py:19`),
`LSTM_USER_PERCENTIL_PISO = 95.0` (`lstm_service.py:20`),
`SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000` (`hybrid_service.py:28` **y**
`coverage.py:19`), off-hours `hour < 7 or hour > 20` (`features.py:129`),
`max_retries = 5` de `update_state` (`redis_state.py:213`),
`TOP_N_FEATURES = 3` y `Z_SCORE_MINIMO = 1.0` de la explicabilidad
(`explainability.py:21-22`, nuevo).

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
- `GET /health` **no tiene ninguna dependencia de auth** (`routes.py:164`).

### Redis caído

| Endpoint | Comportamiento |
|---|---|
| `GET /health` | Captura `redis.exceptions.RedisError` (`routes.py:183-189`) → `redis_ok=false`, `status="degraded"`. |
| Todos los demás | **Sin protección**, incluidos los endpoints nuevos. `POST /eventos`, `GET /usuarios`, `GET /usuarios/{uid}/score`, `GET`/`PUT /config/umbrales`, `GET`/`PUT /config/acciones` **y** `GET`/`PUT /config/reentrenamiento` (`routes.py:150`, `:158`) llaman a Redis sin `try/except`: un `ConnectionError` se propaga como **500 no manejado**. No existe exception handler global en `create_scoring_app()` (`main.py:56-71`). |
| `update_state` con 5 reintentos agotados | `RuntimeError` (`redis_state.py:236`) → también 500. |

### Postgres caído o `SUPABASE_DB_URL` ausente

| Camino | Comportamiento |
|---|---|
| Escritura (`write_closed_day`) | `except Exception: logger.exception(...)` (`history_store.py:70-71`). **Se traga todo, por diseño**: `POST /eventos` nunca falla por Postgres. El costo es la pérdida silenciosa de historial. |
| `GET /usuarios/historial` | `list_historial_uids` loguea y **re-lanza** (`history_store.py:86-88`); la ruta captura estrictamente `SQLAlchemyError` y `RuntimeError` (`routes.py:83-89`) y devuelve `postgres_ok=false`. El comentario explica por qué otras excepciones sí se propagan. |
| `GET /usuarios/{uid}/historial` | `get_historial` captura todo y devuelve `[]` (`history_store.py:119-121`). El cliente **no puede distinguir "sin historial" de "Postgres caído"** — `HistorialScoresOut` no tiene campo `postgres_ok`. |

### Artefactos ausentes o ilegibles

`load_artifacts()` (`main.py:51`) lanza `FileNotFoundError` dentro del lifespan y **la app no
arranca** (precondición no satisfecha hoy, ver cabecera del documento). Si por algún motivo
se llega a `get_artifacts()` sin haberlos cargado, lanza `RuntimeError` (`artifacts.py:93-94`),
que `GET /health` captura (`routes.py:180-181`) pero `POST /eventos` no.

**Regresión nueva:** `GET /usuarios/{uid}/score` ahora también llama `get_artifacts()`
(`routes.py:57`) para la explicación, sin ningún `try/except` — antes de esta feature el
endpoint no dependía de los artefactos en absoluto.

### Validación de entrada

- `EventoIn` (`schemas.py:8-17`) valida tipos; un payload mal formado da 422 de FastAPI.
  Acepta también `role` e `isLocalIP` opcionales (`schemas.py:16-17`), no usados por el
  scoring.
- `PUT /config/umbrales` mapea `ValueError` → **400** (`routes.py:143-144`).
- `PUT /config/acciones` mapea `ValueError` → **400**, mismo patrón (nuevo).
- `PUT /config/reentrenamiento` mapea `ValueError` → **400** de igual modo
  (`routes.py:159-160`), pero acepta el body completo de `ReentrenamientoConfig` y descarta
  en silencio los campos `reentrenamiento_automatico`/`nota` — solo persiste `periodo_dias`.
- Los límites de paginación se **recortan en vez de rechazarse**: `routes.py:80` (1..365),
  `routes.py:97` (1..1000), `routes.py:114-115` (limit 1..200, offset ≥ 0).
- `parse_event_time` (`features.py:37-38`) no está protegido: un `time` no ISO produce
  `ValueError` → 500.

---

## 8. Observaciones e inconsistencias detectadas

Sin corregir. Ordenadas por relevancia.

1. **(Resuelto)** Docker publicaba el puerto equivocado: `docker-compose.yml` mapeaba
   `"8000:8000"` mientras el contenedor escucha en **8001** (`Dockerfile.api:10`). Corregido:
   el compose ahora mapea `"8001:8001"`. El hallazgo #2 (rutas de artefactos rotas dentro del
   contenedor) sigue sin corregir.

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

7. **Tres escrituras de política protegidas solo por el tier de dashboard, no una.**
   `PUT /config/umbrales`, `PUT /config/acciones` y `PUT /config/reentrenamiento`
   (`routes.py`, todos `require_api_key`). Esa key la hornea Vite en el bundle del
   frontend, y `.env.example:40-42` lo admite explícitamente ("no es secreto real"). Los
   umbrales determinan cuándo el agente PEP mata procesos (`alto`) y deniega la carpeta
   (`critico`); el mapeo nivel→acción decide directamente qué hace el PEP en cada nivel:
   cualquiera con acceso a devtools puede correr los umbrales o remapear `critico` a
   `alertar` (desactivar el enforcement sin tocar los umbrales). Mismo tier de auth
   insuficiente para los tres. El endpoint de reentrenamiento solo persiste una
   preferencia sin efecto ejecutable, impacto práctico menor.

8. **El fail-open parcial es más peligroso que el total.** Con `SCORING_API_KEY` seteada y
   `SCORING_ADMIN_KEY` sin setear, la API *parece* protegida (las lecturas piden key) pero
   `POST /eventos` y `POST /usuarios/{uid}/reset` quedan completamente abiertos
   (`auth.py:51-52`). Se avisa, pero solo en una línea de log al arrancar.

9. **`GET /health` es público y expone internals.** `routes.py:164` no tiene dependencia de
   auth y devuelve el detalle de qué artefactos cargaron más `redis_ok`.

10. **Ninguna clave de Redis tiene TTL.** `scoring:{uid}` crece con una clave por uid, sin
    expiración ni purga; solo un `POST /reset` explícito borra una.

11. **`GET /health` no distingue el Redis real del fake.** `_InMemoryRedis.ping()` siempre
    devuelve `True` (`redis_state.py:39-40`), así que con `SCORING_FAKE_REDIS=1` el health
    reporta `healthy`. Reconocido en [DEMO.md](../../DEMO.md).

12. **Degradación de Postgres inconsistente entre endpoints hermanos.**
    `list_historial_uids` re-lanza para que la ruta reporte `postgres_ok=false`
    (`history_store.py:86-88`), mientras `get_historial` devuelve `[]` y enmascara la caída
    (`history_store.py:119-121`). `HistorialScoresOut` (`schemas.py:69-71`) no tiene campo
    equivalente a `postgres_ok`.

13. **No hay exception handler global.** `create_scoring_app()` (`main.py:56-71`) no registra
    ninguno, así que cualquier problema de Redis sale como 500 con traceback en vez de un 503
    limpio. La app legacy sí tenía uno (`legacy/app/main.py:84-105`).

14. **Constante duplicada: `SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000`** está definida dos
    veces, en `hybrid_service.py:28` y en `coverage.py:19`. Deben mantenerse sincronizadas y
    nada lo verifica. Lo mismo aplica a `NIVEL_ORDEN`, presente en `config_store.py:24`, en
    `scripts/_score_common.py` y en `agent/enforcement.py:42`; y a
    `PERIODO_REENTRENAMIENTO_MIN_DIAS`/`MAX_DIAS` (`config_store.py:28-29`), que el frontend
    vuelve a hardcodear en `frontend/src/types/schemas.ts` (ver
    [arquitectura_frontend.md](../frontend/arquitectura_frontend.md)).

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

20. **Fragilidad de orden de rutas.** `/usuarios/historial` (`routes.py:95`) se declara
    *después* de `/usuarios/{uid}/score` (`routes.py:49`) y `/usuarios/{uid}/historial`
    (`routes.py:76`). Hoy resuelve bien porque tiene un segmento menos, pero agregar una ruta
    `/usuarios/{uid}` la sombrearía.

21. **`EventoScoreOut(**result)` sin garantía de forma.** `routes.py:46` desempaqueta el dict
    que devuelve `process_event`; una discrepancia de claves sería un 500, no un error de
    validación legible. Se agrava con la clave `explicacion`: existe en el branch normal de
    `_mutate` (`hybrid_service.py:149`) pero no en `_sin_score_response()`
    (`hybrid_service.py:50-57`) — dos formas de dict distintas para el mismo modelo Pydantic,
    cubiertas solo porque `explicacion` tiene default `None` (`schemas.py:33`).

22. **Código muerto confirmado: `save_state()` nunca se llama.** Definida en
    `redis_state.py:202-203`, referenciada solo en el docstring de módulo (`:8`). El único
    escritor real de `scoring:{uid}` es `update_state` (`redis_state.py:229`).

23. **Doble `scaler_isoforest.transform()` por evento.** `score_isoforest()` transforma el
    vector en `isoforest_service.py:78` y `explicar_features()` vuelve a transformar el
    **mismo** `feature_dict` en `explainability.py:40`, sin reutilizar el resultado ya
    calculado. `docs/xai_y_reentrenamiento.md:38-39` afirma que la explicabilidad no agrega
    costo de cómputo; en la práctica hay un `transform` redundante por evento.

24. **`GET /usuarios/{uid}/score` puede explicar un día distinto al del score que devuelve.**
    El snapshot `last_*` (usado para el score) es del último evento procesado
    (`redis_state.py:150-155`); la explicación se calcula sobre `state.iso_day`
    (`routes.py:56-58`), el acumulador del día **en curso**. Si el último evento cerró un día
    y `iso_day` arrancó limpio, la explicación describe el día nuevo mientras el score
    devuelto sigue siendo el del día cerrado.

25. **`PUT /config/reentrenamiento` acepta campos que ignora.** El body puede traer
    `reentrenamiento_automatico` y `nota`; solo se persiste `periodo_dias`
    (`config_store.py:69`), y la respuesta se reconstruye con los defaults del schema
    (`routes.py:161`), descartando en silencio lo que el cliente envió.

26. **`get_periodo_reentrenamiento()` sin guarda ante Redis corrupto.** Si la clave existe
    con un JSON sin `periodo_dias` o no numérico, `int(json.loads(raw)["periodo_dias"])`
    (`config_store.py:64`) lanza `KeyError`/`ValueError` sin capturar → 500. Mismo patrón sin
    guarda en `get_umbrales` (`config_store.py:34-35`).

27. **`EventoIn` acepta `role` e `isLocalIP`, sin uso documentado.** `schemas.py:16-17`
    declara ambos campos opcionales; ningún módulo de `api/app/scoring/` los lee.

**No son inconsistencias — son decisiones deliberadas y documentadas:** la separación
día-cerrado / score provisional en `hybrid_service.py:4-11`; el fail-open de auth
(`auth.py:8-12`, anunciado al arrancar); el stand-in de Redis; la regla de "el historial
nunca se lee de vuelta" (`history_store.py:1-5`); la migración SQL manual con su deuda
técnica declarada (`sql/001_create_historial_scores.sql:5-9`); y `type_changed = 1` en el
primer evento de cada uid (`features.py:84-89`), réplica intencional de un comportamiento de
NaN de pandas del notebook de entrenamiento.

## Changelog

**2026-08-04** — Este doc no se había tocado desde el 2026-08-02, un día antes de los fixes de
RF-11 (`accion_id`/`confirmar-accion`) y RF-17 (`/config/auditoria`). Actualizado
quirúrgicamente: conteo de endpoints 11→17 (§2.1), agregadas §3.4b (`confirmar-accion`, RF-11)
y §3.4c (`/config/auditoria`, RF-17), `last_accion_id` y los campos de confirmación agregados
a la tabla de `UserScoringState` (§5), nota aclaratoria en "Configuración en caliente" (§6) de
que siguen siendo tres superficies y no cuatro, y corregidas dos líneas de §4 que subestimaban
la comunicación agente↔API y frontend↔API. **No se re-verificaron todas las citas
`archivo:línea` del resto del documento** — la inserción de los nuevos endpoints en
`routes.py` puede haber corrido números de línea de código más abajo en el archivo que no
fueron tocados en esta pasada; ante duda, el código manda. Ver también
[dependencias_upstash_supabase.md](dependencias_upstash_supabase.md) (nuevo, mismo día) para
el estado verificado de Redis/Postgres.

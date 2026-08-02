# Auditoría técnica independiente — `api/` (PDP / motor de scoring)

Fecha: 2026-08-02. Rama `feature/data-preprocessing`. Documento redactado desde cero, leyendo
el código fuente completo de `api/app/scoring/` y de los módulos de seguridad no integrados,
sin copiar contenido de `docs/api/arquitectura_api.md` ni de `docs/api/xai_y_reentrenamiento.md`.
Esos dos documentos se usan solo como baseline de comparación en la sección 10; cuando algo
difiere de lo que ellos afirman, se dice explícitamente. Toda cita `archivo:línea` fue
verificada leyendo el archivo indicado en este entorno, en este momento — no se asume que los
números de línea de los documentos previos sigan vigentes (y, de hecho, varios ya no lo están:
ver §10).

Todas las rutas de archivo son relativas a la raíz del repo:
`g:\PFI\Agente-Aut-nomo-de-Vigilancia-Conductual-y-Mitigaci-n-de-Riesgo-de-Identidad`.

---

## 1. Propósito y responsabilidad

La app FastAPI activa es `api/app/scoring/main.py`, instanciada como `app` en
`api/app/scoring/main.py:89`, construida por `create_scoring_app()`
(`api/app/scoring/main.py:71-86`). Arranca con `uvicorn app.scoring.main:app --port 8001`
(`docker_config/Dockerfile.api:10`), corriendo desde `api/`.

Es el **Policy Decision Point**: recibe eventos crudos vía `POST /eventos`
(`api/app/scoring/routes.py:47-51`), calcula un score híbrido (IsolationForest sobre agregado
diario + LSTM autoencoder sobre secuencias de 50 eventos), le aplica regla de piso y decaimiento
exponencial, lo traduce a `nivel_sugerido` + `accion_id` según umbrales/mapeos configurables en
caliente, mantiene el estado vivo por usuario en Redis (`api/app/scoring/redis_state.py`) y
espeja los días cerrados en Postgres (`api/app/scoring/history_store.py`).

**Qué NO hace, verificado leyendo el código, no solo inferido de CLAUDE.md:**

- No ejecuta ninguna acción sobre un host. `ACCION_SUGERIDA` (`hybrid_service.py:30-35`) es
  texto libre para UI, y `accion_id` (vía `get_acciones()`, `config_store.py:71-73`) es un
  identificador de cuatro valores fijos (`alertar`, `terminar_procesos`, `denegar_carpeta`,
  `terminar_y_denegar`) — nunca un nombre de proceso, ruta ni comando. No hay ningún `subprocess`,
  `os.kill`, `icacls` ni llamada equivalente en todo `api/app/scoring/` (confirmado por lectura
  completa de los 15 módulos).
- No reentrena ni refitea modelos. `artifacts.py` solo hace `joblib.load` / `load_model` /
  `pickle.load` sobre binarios ya existentes (`artifacts.py:57-75`). `PUT /config/reentrenamiento`
  persiste una preferencia de periodicidad y nada más — ver §4 y §5.
- No relee Postgres para decidir el score en vivo. `history_store.py:1-5` lo declara en el
  docstring del módulo; ningún módulo de `scoring/` importa `get_historial`/`list_historial_uids`
  fuera de `routes.py` (que solo los expone como lectura de historial, nunca como entrada al
  cálculo).
- No genera eventos ni corre polling. Los produce `agent/` (eventos reales) o `scripts/`
  (replay/simulación) vía HTTP.
- No sirve el frontend ni contiene HTML/JS de UI — el dashboard es un proceso Vite aparte que
  consume estos endpoints cross-origin (CORS configurado en `main.py:78-84`).
- No tiene scheduler ni background task. El cierre de día calendario es reactivo: ocurre dentro
  de `_mutate()` cuando llega un evento cuya fecha difiere de `state.iso_day.date`
  (`hybrid_service.py:90-102`). Si no llega ningún evento nuevo para un uid, ese día nunca cierra
  ni se escribe a Postgres.

---

## 2. Inventario de módulos

Todos bajo `api/app/scoring/`, tamaños verificados por lectura completa:

| Archivo | Líneas | Qué hace |
|---|---|---|
| `__init__.py` | 0 (vacío) | Marcador de paquete. |
| `main.py` | 89 | Factory FastAPI: `load_dotenv()` antes de importar módulos que leen env en import-time (`main.py:13-17`), `lifespan` que anuncia modos degradados y carga artefactos (`main.py:47-68`), CORS, monta `router`. |
| `routes.py` | 228 | 14 endpoints HTTP (ver §3), `APIRouter()` sin prefijo. |
| `schemas.py` | 125 | Modelos Pydantic de request/response. |
| `auth.py` | 81 | `require_api_key`, `require_admin_key`, `authenticate()`, fail-open declarado. |
| `artifacts.py` | 96 | Carga única y read-only de los artefactos Fase 3-6; inyecta `scripts/` a `sys.path` para reusar `_score_common`/`_audit_common`. |
| `features.py` | 157 | Feature engineering evento a evento: 8 features LSTM + acumulador diario incremental de 8 features IsoForest. |
| `coverage.py` | 34 | `determine_coverage()` → `completa` / `parcial` / `sin_score`. |
| `explainability.py` | 53 | `explicar_features()`: interpreta el vector ya escalado por IsoForest como z-scores, hasta 3 features con `abs(z) >= 1.0`. |
| `isoforest_service.py` | 90 | Agregado diario incremental + `score_isoforest()` (decision_function → percentil empírico) + `feature_dict_desde()`. |
| `lstm_service.py` | 80 | Buffer de chunks no solapados de 50 eventos, error de reconstrucción, `lstm_risk_user` como percentil. |
| `hybrid_service.py` | 166 | Orquestador `process_event()`: combina IF+LSTM, regla de piso, decaimiento, cierre de día, escritura a Postgres. |
| `config_store.py` | 109 | Umbrales, mapeo nivel→acción y periodicidad de reentrenamiento, editables en caliente, persistidos en Redis. |
| `redis_state.py` | 237 | Estado JSON por uid en Redis, `update_state()` optimista (WATCH/MULTI/EXEC), stand-in en memoria (`SCORING_FAKE_REDIS=1`). |
| `history_store.py` | 122 | SQLAlchemy contra Postgres/Supabase: upsert de día cerrado + lecturas de historial. |
| `sql/001_create_historial_scores.sql` | 26 | DDL manual de `historial_scores`, ejecución única a mano, sin Alembic. |

**Módulos de seguridad presentes en el árbol pero confirmados sin ningún import activo** (grep de
`anonymization|hmac_integrity|security\.crypto|from app\.security|from api\.security` sobre todo
`api/`, cero resultados fuera de los propios archivos):

- `api/app/security/anonymization.py` (18 líneas): `PIIAnonymizer.anonymize()`, SHA-256 con salt
  desde `ANONYMIZATION_SALT` (default `b"default_static_salt_for_dev"` si no está seteada).
- `api/app/security/hmac_integrity.py` (26 líneas): `HMACIntegrity.generate_signature()` /
  `verify_signature()` sobre un payload JSON, con `HMAC_SECRET_KEY` (default `"dev_secret_key"`).
- `api/security/crypto.py` (57 líneas): `hash_uid()` y `generate_risk_signature()` /
  `verify_risk_signature()`. Efecto secundario notable: al importarse por primera vez, si
  `api/security/keys/pii_salt.bin` o `hmac_key.bin` no existen, los **genera y escribe a disco**
  con `os.urandom()` (`crypto.py:11-22`) — pero como nadie lo importa, este código nunca corre en
  el proceso activo.

Ninguno de los tres define un router FastAPI ni se registra en `routes.py`/`main.py`. Los uids se
guardan en texto plano en Redis (`redis_state.py:158-159`, `_redis_key(uid) = f"scoring:{uid}"`) y
en Postgres (`sql/001_create_historial_scores.sql:13`, columna `uid TEXT`), sin hashear, y ninguna
escritura lleva firma HMAC.

`api/app/main.py`, mencionado por su nombre en el docstring de `main.py:3` y en el `CLAUDE.md` del
repo (sección "Riesgos comunes para un desarrollador nuevo") como el archivo con el que un
desarrollador nuevo podría confundir el entrypoint real, **ya no existe en esa ruta**: `git log
--all -- api/app/main.py` muestra que fue removido de `api/app/` y el contenido equivalente vive
hoy en `legacy/app/main.py` (confirmado también por `docs/api/arquitectura_api.md:17-18` y por
`README.md:13`, que ya fue corregido para decir "no la aplicación heredada de `legacy/`"). El
riesgo de confusión que describe CLAUDE.md ya no puede materializarse tal como está escrito —
hoy no hay ningún `api/app/main.py` con el que confundirse.

`legacy/app/` completo (incluyendo `legacy/app/main.py`) no fue relevado línea por línea en esta
auditoría por estar fuera del alcance pedido (el foco es `api/`, y `legacy/` está marcado en
CLAUDE.md como código muerto confirmado); se usó únicamente para constatar el punto anterior.

---

## 3. Endpoints

`router = APIRouter()` sin prefijo (`routes.py:44`). 14 rutas en total.

| Método | Ruta | Auth | Request | Response (200) | Casos borde verificados |
|---|---|---|---|---|---|
| POST | `/eventos` | `require_admin_key` (`routes.py:47`) | `EventoIn` (`schemas.py:8-17`) | `EventoScoreOut` | Ver desglose abajo — es el único endpoint que muta estado. |
| GET | `/usuarios/{uid}/score` | `require_api_key` (`routes.py:54`) | — | `EventoScoreOut` | 404 si `state.last_cobertura is None` (`routes.py:57-58`, uid sin eventos). **`accion_id` queda `None`**: el handler nunca lo pasa al construir `EventoScoreOut` (`routes.py:65-72`) — a diferencia de `POST /eventos`, que sí lo incluye (`hybrid_service.py:157`). Ver §9 finding nuevo. |
| POST | `/usuarios/{uid}/reset` | `require_admin_key` (`routes.py:75`) | — | `ResetOut` | Borra solo `scoring:{uid}`; no toca `scoring:config:*` ni Postgres (`redis_state.py:206-207`). |
| GET | `/usuarios/{uid}/historial` | `require_api_key` (`routes.py:81`) | query `desde`, `hasta`, `limit` (default 90) | `HistorialScoresOut` | `limit` recortado a `[1, 365]` (`routes.py:85`), nunca rechazado. |
| GET | `/usuarios/historial` | `require_api_key` (`routes.py:100`) | query `limit` (default 500) | `UsuariosHistorialOut` | `limit` recortado a `[1, 1000]` (`routes.py:102`). Si Postgres falla con `SQLAlchemyError`/`RuntimeError`, devuelve `items=[]`, `postgres_ok=false` en vez de propagar el error (`routes.py:103-113`). |
| GET | `/usuarios` | `require_api_key` (`routes.py:117`) | query `limit` (default 50), `offset` (default 0) | `UsuariosListOut` | `limit` recortado a `[1, 200]`, `offset` a `>= 0` (`routes.py:119-120`). `total` es la cantidad total de uids conocidos, no el tamaño de la página (`routes.py:135`). |
| GET | `/config/umbrales` | `require_api_key` (`routes.py:138`) | — | `UmbralesConfig` | Redis si existe override, si no `artifacts.config["umbrales"]` (`config_store.py:33-36`). |
| PUT | `/config/umbrales` | **`require_admin_key`** (`routes.py:144`) | `UmbralesConfig` | `UmbralesConfig` | `ValueError` de validación → 400 (`routes.py:146-149`). |
| GET | `/config/acciones` | `require_api_key` (`routes.py:153`) | — | `AccionesConfig` | Redis o `ACCIONES_DEFAULT` (`config_store.py:63,71-73`). |
| PUT | `/config/acciones` | **`require_admin_key`** (`routes.py:158`) | `AccionesConfig` | `AccionesConfig` | `ValueError` → 400 (`routes.py:160-163`). |
| GET | `/config/reentrenamiento` | `require_api_key` (`routes.py:167`) | — | `ReentrenamientoConfig` | Redis o default 30 días (`config_store.py:91-95`). |
| PUT | `/config/reentrenamiento` | **`require_admin_key`** (`routes.py:172`) | `ReentrenamientoConfig` | `ReentrenamientoConfig` | `ValueError` → 400 (`routes.py:176-179`). Solo persiste `periodo_dias`; `reentrenamiento_automatico`/`nota` del body se ignoran, la respuesta se reconstruye con los defaults del schema (`routes.py:180`). No dispara ningún entrenamiento — ver §4. |
| GET | `/health` | **ninguna** (`routes.py:183`, sin `Depends`) | — | `HealthStatus` | Nunca da error HTTP: captura `RuntimeError` (artefactos no cargados) y `redis.exceptions.RedisError` (`routes.py:186-206`) y responde `status="degraded"`. |
| POST | `/auth/login` | ninguna | `LoginIn` | `LoginOut` | 401 si usuario/password no matchean, mismo mensaje para "no existe" y "password incorrecta" (`routes.py:224-225`). `api_key` puede volver `None` en éxito si la key de ese tier no está seteada en el entorno (`auth.py:70-78` — fail-open, no un bug). |

**Hallazgo importante sobre el nivel de auth de los 3 `PUT /config/*`:** los tres exigen
`require_admin_key`, **no** `require_api_key` (`routes.py:144, 158, 172`, confirmado por grep
línea por línea). Esto es relevante porque contradice tanto `docs/api/arquitectura_api.md` como
el comentario vigente en `.env.example` — ver §10.

### Desglose de `POST /eventos`

```
post_evento(evento: EventoIn)          # routes.py:48-51
  → get_artifacts()
  → process_event(evento.uid, evento.model_dump(), artifacts)   # hybrid_service.py:67
  → EventoScoreOut(**result)
```

`process_event()` prepara valores puros (`event_time`, `event_date`, `uid_type`, `country`,
`hybrid_service.py:73-76`) y delega todo a `update_state(uid, _mutate)`
(`redis_state.py:210-236`, WATCH/MULTI/EXEC con reintento). Dentro de `_mutate`
(`hybrid_service.py:81-160`):

1. `state.total_events += 1` (`hybrid_service.py:83`).
2. **Corte temprano**: si `uid_type == "ipaddress"` o `total_events > 500_000`
   (`SERVICE_ACCOUNT_VOLUME_THRESHOLD`, `hybrid_service.py:28,85`) → respuesta `_sin_score_response()`
   (`hybrid_service.py:57-64`): `risk_score_hibrido=None`, `nivel_sugerido=None`,
   `cobertura="sin_score"`, `accion_sugerida="Fuera de alcance del scoring."`, **sin la clave
   `explicacion`** (queda `None` por el default de `schemas.py:34`) y **sin la clave `accion_id`**
   (mismo default `None` de `schemas.py:33`). Retorno inmediato, nada se calcula.
3. **Cierre de día calendario** (`hybrid_service.py:90-102`): si `state.iso_day.date` difiere de
   `event_date` y hay `last_day_score` previo, pliega el día anterior en el ancla
   (`_fold_in_closed_day`, `hybrid_service.py:46-54`) y arma el dict `closed_day` para Postgres.
4. **Camino LSTM**: `compute_lstm_event_features()` (`features.py:59-98`) calcula las 8 features
   de secuencia; `update_lstm_buffer()` (`lstm_service.py:29-48`) descarta el evento si su `type`
   no estaba en el vocabulario de entrenamiento (`type_encoded is None`); al llegar a 50 eventos
   corre inferencia y reinicia el buffer (ventanas **no** solapadas).
5. `state.continuity` se actualiza con `(time, country, type)` de este evento
   (`hybrid_service.py:112`).
6. **Camino IsoForest**: `update_daily_aggregate()` (`isoforest_service.py:48-59`) acumula el
   evento en el día; `score_isoforest()` (`isoforest_service.py:76-89`) escala las 8 features,
   corre `decision_function`/`predict` del IsolationForest, convierte a percentil empírico contra
   `iso_train_reference` con `higher_is_riskier=False` (`_score_common.py:31-38`).
7. **Explicabilidad** (`hybrid_service.py:116`): `explicar_features(feature_dict, artifacts)`
   (`explainability.py:35-52`) vuelve a correr `scaler_isoforest.transform` sobre el **mismo**
   `feature_dict` que `score_isoforest` ya había escalado en el paso 6 — transform duplicado por
   evento, ver §9.
8. **Cobertura**: `determine_coverage(uid_type, total_events, chunks_completed)`
   (`coverage.py:26-33`).
9. **Combinación** (`hybrid_service.py:120-128`): si `cobertura == "completa"`,
   `combine_weighted_average(risk_iso, lstm_risk_user, w_iso)` (`_score_common.py:41-42`); si no,
   solo `risk_iso` e `is_anomaly_lstm_user = False`.
10. `state.last_day_score` = score del día **pre-decaimiento** (`hybrid_service.py:130`).
11. **Decaimiento provisional** (`hybrid_service.py:132-135`): pliega el score de hoy sobre el
    ancla del último día cerrado (`vida_media_dias`), pero **no persiste** ese ancla — el ancla
    solo avanza en el paso 3, al cierre real de día.
12. **Nivel con regla de piso** (`hybrid_service.py:137-141`): `get_umbrales(artifacts)` lee Redis
    en cada evento; `assign_nivel_con_piso()` (`_score_common.py:85-101`) eleva el nivel a
    `regla_piso.nivel_minimo` (`"alto"`) si `is_anomaly_iso OR is_anomaly_lstm_user`, sin degradar
    un nivel ya superior.
13. `accion_id = get_acciones()[nivel_sugerido]` (`hybrid_service.py:143`), leído de Redis en cada
    evento igual que los umbrales.
14. Se guarda el snapshot (`last_risk_score_hibrido`, `last_nivel_sugerido`, `last_cobertura`,
    `last_accion_sugerida`, `hybrid_service.py:145-148`) y se arma la respuesta con `explicacion`
    y `accion_id` (`hybrid_service.py:150-159`).

Fuera de `_mutate`: si `closed_day` quedó poblado, `write_closed_day(**closed_day)`
(`hybrid_service.py:164`) — la escritura a Postgres queda deliberadamente fuera de la transacción
optimista porque `_mutate` debe ser puro y puede reintentarse.

---

## 4. Pipeline de scoring: qué es fijo vs. configurable

| Parámetro | Origen | Editable en runtime |
|---|---|---|
| `w_iso` (peso IsoForest en la combinación) | `models/score_hibrido/config_score_hibrido.json` → `artifacts.config["w_iso"]`, valor actual `0.5` | **No.** Leído en `hybrid_service.py:123`, sin endpoint que lo modifique. |
| `vida_media_dias` (half-life del decaimiento) | mismo JSON, valor actual `3.0` | **No.** Leído en `hybrid_service.py:93,133`. |
| `regla_piso.nivel_minimo` | mismo JSON, valor actual `"alto"` | **No.** Leído en `hybrid_service.py:140`. |
| `umbrales` (rangos por nivel) | mismo JSON como default; override en Redis `scoring:config:umbrales` | **Sí**, vía `PUT /config/umbrales` (tier admin). |
| Mapeo `nivel → accion_id` | `config_store.ACCIONES_DEFAULT` (`config_store.py:63-68`) como default; override en Redis `scoring:config:acciones` | **Sí**, vía `PUT /config/acciones` (tier admin). |
| `periodo_dias` de reentrenamiento | `config_store.PERIODO_REENTRENAMIENTO_DEFAULT_DIAS = 30` (`config_store.py:28`) como default; override en Redis `scoring:config:reentrenamiento` | **Sí** en el sentido de "se persiste la preferencia"; **no dispara nada**. No hay endpoint, scheduler ni background task que ejecute un reentrenamiento — el único mecanismo real son los notebooks manuales `scripts/Fase4_forest.ipynb` / `scripts/Fase5_autoencoders.ipynb`, ajenos por completo a la API. `ReentrenamientoConfig.nota` (`schemas.py:99-102`) lo declara explícitamente en cada respuesta. |
| `SEQUENCE_LENGTH = 50` (tamaño de ventana LSTM) | hardcodeado, `lstm_service.py:19` | No. |
| `LSTM_USER_PERCENTIL_PISO = 95.0` | hardcodeado, `lstm_service.py:20` | No. |
| `SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000` | hardcodeado **dos veces**: `hybrid_service.py:28` y `coverage.py:19` | No. Sin ningún mecanismo que las mantenga sincronizadas si una cambia y la otra no. |
| Off-hours = `hour < 7 or hour > 20` | hardcodeado, `features.py:129` | No. |
| `max_retries = 5` de `update_state` | hardcodeado, `redis_state.py:222` | No. |
| `TOP_N_FEATURES = 3`, `Z_SCORE_MINIMO = 1.0` (explicabilidad) | hardcodeado, `explainability.py:21-22` | No. |

Esto coincide con lo que documenta CLAUDE.md ("Configuración: fija vs. runtime"), verificado
directamente contra el JSON y el código: `models/score_hibrido/config_score_hibrido.json` en este
entorno contiene exactamente `w_iso=0.5`, `vida_media_dias=3.0`, umbrales
`[0,40)/[40,70)/[70,90)/[90,100.0001)`, `regla_piso.nivel_minimo="alto"`.

---

## 5. Configuración runtime y persistencia

Las tres claves de configuración editable viven en Redis, todas bajo el prefijo `scoring:config:`:

| Clave Redis | Setter | Validación | Fallback si no existe |
|---|---|---|---|
| `scoring:config:umbrales` | `set_umbrales()` (`config_store.py:39-41`) | `_validate_umbrales()` (`config_store.py:44-58`): exactamente los 4 niveles, `bajo` empieza en `0.0`, cada rango `low < high`, rangos contiguos sin huecos ni solapes, `critico.high >= 100.0` | `artifacts.config["umbrales"]` (el JSON fijo) |
| `scoring:config:acciones` | `set_acciones()` (`config_store.py:76-78`) | `_validate_acciones()` (`config_store.py:81-88`): exactamente los 4 niveles, cada valor uno de `ACCIONES_VALIDAS` | `ACCIONES_DEFAULT` (`config_store.py:63-68`) |
| `scoring:config:reentrenamiento` | `set_periodo_reentrenamiento()` (`config_store.py:98-100`) | `_validate_periodo_reentrenamiento()` (`config_store.py:103-108`): `1 <= dias <= 365` | `30` (`PERIODO_REENTRENAMIENTO_DEFAULT_DIAS`) |

Los tres getters (`get_umbrales`, `get_acciones`, `get_periodo_reentrenamiento`) hacen
`get_redis_client().get(...)` sin `try/except`: si Redis no está disponible, la excepción de la
librería `redis` se propaga sin capturar hacia el handler de FastAPI, que no tiene ningún
exception handler global registrado (`main.py:71-86` no llama a `app.exception_handler`) — el
cliente recibe un **500 con traceback**, no un 503 controlado. Esto aplica también dentro de
`_mutate()` en `POST /eventos` (`hybrid_service.py:137,143`), que llama `get_umbrales`/
`get_acciones` en cada evento.

`get_periodo_reentrenamiento()` (`config_store.py:91-95`) además es fràgil ante un valor Redis
corrupto: si la clave existe pero el JSON no tiene `periodo_dias` o no es numérico,
`int(json.loads(raw)["periodo_dias"])` lanza `KeyError`/`ValueError` sin capturar → 500. Mismo
patrón sin guarda en `get_umbrales()` (`config_store.py:34-36`, acceso directo a
`data.items()` sin validar forma).

`list_uids()` (`redis_state.py:168-177`) excluye las tres claves de config del listado de
`GET /usuarios` filtrando por **prefijo** `CONFIG_KEY_PREFIX = "config:"`
(`redis_state.py:165,174`) sobre el sufijo de la clave tras `scoring:` — no por nombre exacto, así
que cualquier clave de config nueva bajo `scoring:config:*` queda excluida automáticamente.

No hay TTL en ninguna clave Redis del módulo (ninguna llamada a `expire`/`setex`/`ttl` en todo
`api/app/scoring/`, confirmado por lectura completa de `redis_state.py` y `config_store.py`).
`scoring:{uid}` vive indefinidamente hasta un `POST /usuarios/{uid}/reset` explícito.

**Si Redis no está disponible:** ningún catch específico en el camino de escritura de eventos ni
en los getters de config — se propaga como 500. La única ruta que sí lo maneja es `GET /health`,
que captura `redis.exceptions.RedisError` en el `ping()` (`routes.py:202-206`) y reporta
`redis_ok=false`, `status="degraded"`, pero sin abortar la respuesta.

---

## 6. Seguridad de la superficie expuesta

Autenticación por header `X-API-Key`, comparado con `hmac.compare_digest` (`auth.py:47,57`), en
dos tiers:

- `require_api_key` (`auth.py:42-49`): acepta `SCORING_API_KEY` **o** `SCORING_ADMIN_KEY` (admin
  es superset). 401 si falla.
- `require_admin_key` (`auth.py:52-59`): exige exactamente `SCORING_ADMIN_KEY`. 403 si falla.

**Fail-open en dos niveles independientes**, verificado leyendo `auth.py` completo:

1. Si **ninguna** de las dos env vars está seteada, `keys_configuradas()` devuelve lista vacía
   (`auth.py:31-35`) y tanto `require_api_key` como `require_admin_key` retornan sin validar nada
   (`auth.py:45-46, 55-56`) — toda la API queda abierta.
2. Si solo `SCORING_API_KEY` está seteada (sin `SCORING_ADMIN_KEY`), `require_admin_key` sigue
   retornando sin validar (`admin is None` en `auth.py:55`) — `POST /eventos` y
   `POST /usuarios/{uid}/reset` quedan sin auth aunque las lecturas ya la exijan.

Ambos casos se anuncian por log al arrancar (`main.py:31-44`), no de forma silenciosa, pero solo
como una línea de WARNING — no hay ningún indicador en las respuestas HTTP de que la API está en
modo fail-open.

`GET /health` no tiene ninguna dependencia de auth (`routes.py:183`, sin `Depends`) y devuelve
qué artefactos cargaron y si Redis responde — información interna expuesta sin protección.

`POST /auth/login` (`routes.py:215-227`) también es público, respaldado por `authenticate()`
(`auth.py:62-80`): tabla de exactamente 2 usuarios hardcodeados en memoria (`admin` con password
de `ADMIN_PASSWORD` env, default `"admin"`; `operador` con `OPERADOR_PASSWORD`, default
`"operador"`), sin base de datos, sin hashing de contraseña (comparación directa por
`hmac.compare_digest` contra el valor plano del env), sin alta/baja de usuarios.

**Nivel de auth por tipo de escritura, verificado por grep exacto sobre `routes.py`:**

- `POST /eventos`, `POST /usuarios/{uid}/reset` → `require_admin_key`.
- `PUT /config/umbrales`, `PUT /config/acciones`, `PUT /config/reentrenamiento` → **también
  `require_admin_key`**, no `require_api_key` (`routes.py:144,158,172`).

Esto es relevante para el frontend: si las tres escrituras de configuración exigen la key admin,
esa key tiene que llegarle al navegador de alguna forma para que el dashboard pueda guardar
umbrales/acciones/periodicidad. Se verificó en `frontend/src/lib/dashboardAuth.ts:1-17` y
`frontend/.env.example:1-11` que el mecanismo actual es `VITE_SCORING_ADMIN_KEY`, una env var de
Vite que **se hornea en el bundle de producción** (queda visible en devtools/network de cualquier
usuario del dashboard) — documentado ahí mismo como "Aceptable solo en dev local; NUNCA usar esto
en un deploy real". El login usuario/contraseña (`POST /auth/login`) existe en el backend y
funciona, pero está desconectado de la UI del dashboard (confirmado en
`docs/frontend/umbrales_login_gate_reversion.md`, fechado 2026-08-01 — no verificado por esta
auditoría corriendo la UI, solo por lectura de código y de ese documento de sesión).

CORS: `allow_origins` desde `SCORING_CORS_ORIGINS` (env, default `http://localhost:5173`),
`allow_methods=["GET","POST","PUT"]`, `allow_headers=["*"]` (`main.py:78-84`). No hay DELETE ni
PATCH expuestos por ningún endpoint, consistente con los métodos permitidos.

No hay rate limiting, ni CSRF, ni sanitización de `uid` como parámetro de path más allá de lo que
FastAPI hace por defecto — `uid` se usa directo como sufijo de clave Redis
(`redis_state.py:158-159`) y como parámetro bindeado en SQL vía SQLAlchemy `text()` con parámetros
nombrados (`history_store.py:47-69`, `:79-85`, `:108-118` — parametrizado correctamente, no hay
concatenación de string en las queries SQL revisadas).

---

## 7. Manejo de errores y modos degradados

| Situación | Comportamiento verificado | Ubicación |
|---|---|---|
| Artefactos de modelo faltantes al arrancar | `load_artifacts()` lanza `FileNotFoundError`; el `lifespan` lo captura, loguea un mensaje explícito con instrucciones (regenerar `scripts/models/`, correr `export_train_references.py`, correr los notebooks Fase4/Fase5) y hace `raise SystemExit(1)` — **la app no llega a arrancar**. | `main.py:50-66` |
| `get_artifacts()` llamado antes de `load_artifacts()` | `RuntimeError("Artefactos no cargados todavia...")` | `artifacts.py:92-95` |
| Redis caído, en el camino de scoring/config | Sin `try/except` en ningún punto de `hybrid_service.py`, `config_store.py` ni `redis_state.py` fuera de `update_state`'s `WatchError`; una excepción de `redis-py` (p.ej. `ConnectionError`) se propaga como 500 no manejado — no existe exception handler global en `create_scoring_app()`. | `main.py:71-86` (ausencia), `redis_state.py:210-236` |
| Redis caído, en `GET /health` | Capturado explícitamente: `redis_ok=false`, `status="degraded"`, 200 igual. | `routes.py:202-206` |
| `update_state` agota sus 5 reintentos por `WatchError` concurrente | `RuntimeError` sin capturar → 500. | `redis_state.py:236` |
| Postgres caído/no configurado, al **escribir** día cerrado | `write_closed_day()` atrapa `except Exception` genérico, loguea con `logger.exception` y **no relanza** — `POST /eventos` nunca falla por esto, a costa de perder el historial silenciosamente. | `history_store.py:70-71` |
| Postgres caído, en `GET /usuarios/historial` | `list_historial_uids()` loguea y **relanza**; la ruta captura solo `SQLAlchemyError`/`RuntimeError` y responde `postgres_ok=false` — cualquier otra excepción no capturada se propaga como 500. | `history_store.py:86-88`, `routes.py:103-113` |
| Postgres caído, en `GET /usuarios/{uid}/historial` | `get_historial()` captura `except Exception` genérico y devuelve `[]` — el cliente **no puede distinguir** "sin historial" de "Postgres caído" (`HistorialScoresOut` no tiene campo `postgres_ok`). | `history_store.py:119-121`, `schemas.py:70-73` |
| `SUPABASE_DB_URL` no configurada | `get_engine()` lanza `RuntimeError("SUPABASE_DB_URL no configurada")`, capturado por los mismos paths de arriba según el endpoint. | `history_store.py:21-25` |
| Payload de evento inválido (tipos incorrectos) | Pydantic devuelve 422 automático vía `EventoIn`. | `schemas.py:8-17` |
| `time` del evento no parseable como ISO8601 | `parse_event_time()` no tiene try/except; un `ValueError` de `datetime.fromisoformat` se propaga como 500. | `features.py:37-38` |
| `PUT /config/*` con datos que violan las reglas de validación | `ValueError` de `_validate_*` capturado explícitamente y traducido a HTTP 400. | `routes.py:146-149, 160-163, 176-179` |
| Paginación fuera de rango (`limit`/`offset`) | Se **recorta silenciosamente**, nunca se rechaza con 400. | `routes.py:85, 102, 119-120` |

---

## 8. Dependencias externas

### Librerías (`api/requirements.txt`, 24 líneas)

```
fastapi==0.104.1
uvicorn[standard]==0.24.0
sqlalchemy          (sin pin)
psycopg2-binary==2.9.9
redis==5.0.0
aioredis==2.0.1      (sin uso confirmado en scoring/ — ver §9)
cryptography         (sin uso confirmado en scoring/ — ver §9)
python-jose           (sin uso confirmado en scoring/ — ver §9)
pydantic==2.4.2
pydantic-settings==2.0.3   (sin uso confirmado en scoring/ — ver §9)
python-dotenv==1.0.0
joblib
scikit-learn==1.4.2
tensorflow
pandas
numpy
scipy
requests              (cliente del simulador, no de la API en sí)
```

El comentario en el propio archivo (`requirements.txt:13-14`) ya aclara que la sección de Fase 7
sirve solo para cargar artefactos ya entrenados. `pandas`/`scipy` no se importan directamente
desde ningún módulo de `api/app/scoring/` (confirmado por grep) — llegan indirectamente porque
`artifacts.py:22-26` agrega `scripts/` a `sys.path` y `scripts/_score_common.py` (que sí importa
`pandas`, línea 10) se ejecuta en el mismo proceso.

### Servicios externos

| Servicio | Variable de config | Default | Dónde se lee |
|---|---|---|---|
| Redis | `REDIS_URL` | `redis://localhost:6379/0` | `redis_state.py:19` (import-time) |
| Postgres/Supabase | `SUPABASE_DB_URL` | ninguno (→ `RuntimeError` en `get_engine`) | `history_store.py:16` (import-time) |
| Filesystem (artefactos) | rutas derivadas de `REPO_ROOT = Path(__file__).resolve().parents[3]` | — | `artifacts.py:20-30, 57-75` |

### Dependencia inversa hacia `scripts/`

`artifacts.py:20-26` calcula `REPO_ROOT` y agrega `REPO_ROOT/scripts` a `sys.path` para importar
`_score_common` y `_audit_common` sin duplicar las fórmulas de normalización/decaimiento/inferencia
LSTM. Esto significa que **la API depende de `scripts/` en tiempo de ejecución, no solo en
desarrollo** — si `scripts/_score_common.py` o `scripts/_audit_common.py` cambian o se mueven, la
API deja de arrancar.

---

## 9. Inconsistencias y deuda técnica encontradas (ubicación exacta)

1. **`GET /usuarios/{uid}/score` nunca devuelve `accion_id`.** El handler construye
   `EventoScoreOut` sin ese kwarg (`routes.py:65-72`), así que siempre queda en su default `None`
   (`schemas.py:33`) — aunque `state.last_nivel_sugerido` está disponible y `get_acciones()`
   podría resolverlo igual que hace `POST /eventos` (`hybrid_service.py:143,157`). Un consumidor
   que solo llama a este endpoint de lectura (en vez de confiar en la respuesta del `POST`) nunca
   ve qué acción de enforcement corresponde al nivel actual. No encontrado documentado en
   `docs/api/arquitectura_api.md` ni en `docs/api/xai_y_reentrenamiento.md`.

2. **Transform duplicado por evento.** `score_isoforest()` escala el vector de features en
   `isoforest_service.py:78`, y `explicar_features()` vuelve a escalar el **mismo** `feature_dict`
   en `explainability.py:40`, sin reutilizar el resultado ya calculado. Ambas llamadas ocurren
   dentro de `_mutate()` en cada `POST /eventos` (`hybrid_service.py:115-116`), así que se repite
   en cada reintento de la transacción optimista.

3. **`SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000` duplicado.** Definido de forma independiente en
   `hybrid_service.py:28` y en `coverage.py:19`. Nada verifica que se mantengan sincronizados si
   uno cambia.

4. **Sin exception handler global.** `create_scoring_app()` (`main.py:71-86`) no registra ningún
   `@app.exception_handler`, así que fallas de Redis/Postgres no capturadas explícitamente salen
   como 500 con traceback crudo en vez de una respuesta controlada.

5. **`GET /usuarios/{uid}/score` depende de `get_artifacts()` sin try/except** para construir la
   explicación (`routes.py:62`, llama `explicar_features` que necesita `artifacts.scaler_isoforest`)
   — si los artefactos no están cargados (estado que en teoría no debería ocurrir porque el
   `lifespan` aborta el arranque si falla `load_artifacts()`, pero el código no impide llamar
   `get_artifacts()` en otros escenarios hipotéticos), este endpoint fallaría con `RuntimeError`
   no capturado → 500, mientras que `GET /health` sí protege la misma llamada (`routes.py:187-199`).

6. **Getters de config sin guarda ante Redis corrupto.** `get_periodo_reentrenamiento()`
   (`config_store.py:91-95`) y `get_umbrales()` (`config_store.py:33-36`) asumen que el JSON
   guardado tiene exactamente la forma esperada; un valor corrupto en Redis (escrito por fuera de
   `set_*`, por ejemplo a mano) produce `KeyError`/`ValueError`/`AttributeError` sin capturar → 500.

7. **Postgres se degrada de forma inconsistente entre endpoints hermanos.**
   `GET /usuarios/historial` expone `postgres_ok` (`schemas.py:56-59`); `GET /usuarios/{uid}/historial`
   no tiene campo equivalente y simplemente devuelve `[]` tanto si el uid no tiene historial como
   si Postgres está caído (`history_store.py:119-121`).

8. **Campos de `EventoIn` sin ningún consumidor dentro de `scoring/`.** `role` e `isLocalIP`
   (`schemas.py:16-17`) se aceptan y validan pero ningún módulo de `api/app/scoring/` los lee
   (confirmado por grep de `isLocalIP`/`.role` sobre todo el paquete).

9. **Dependencias sin uso confirmado en el path activo.** `aioredis`, `python-jose`, `cryptography`,
   `pydantic-settings` figuran en `api/requirements.txt` sin que ningún módulo de
   `api/app/scoring/` los importe (grep negativo). Es consistente con ser remanentes del árbol
   `legacy/`, que sí los usaba.

10. **`docker-compose.yml` inyecta variables que la API activa no lee, y omite las que sí usa.**
    `docker_config/docker-compose.yml:12-13` define `HMAC_SECRET_KEY` y `ANONYMIZATION_SALT` — que
    solo leen los módulos de seguridad no integrados de §2, ninguno importado por `scoring/`. El
    mismo bloque **no** define `SUPABASE_DB_URL`, `SCORING_API_KEY`, `SCORING_ADMIN_KEY` ni
    `SCORING_CORS_ORIGINS` (`docker-compose.yml:4-17`) — el servicio `api` levantado por Docker
    Compose tal como está hoy correría sin historial en Postgres y completamente sin
    autenticación.

11. **Posible ruptura de rutas de artefactos dentro del contenedor Docker.** `artifacts.py:20`
    calcula `REPO_ROOT = Path(__file__).resolve().parents[3]`. En el host, el archivo vive en
    `<repo>/api/app/scoring/artifacts.py`, y `parents[3]` resuelve correctamente a `<repo>`. Dentro
    del contenedor, `Dockerfile.api:8` hace `COPY api/ .` sobre `WORKDIR /app`, así que el archivo
    queda en `/app/app/scoring/artifacts.py` y `parents[3]` resuelve a `/` — las rutas de
    `FEATURE_DIR`/`ISOFOREST_MODEL_DIR`/`SCORE_HIBRIDO_MODEL_DIR` (`artifacts.py:28-30`) quedarían
    apuntando a `/data/feature`, `/scripts/models`, `/models/score_hibrido`, ninguno de los cuales
    existe en la imagen. **No verificado corriendo el contenedor en este entorno** (no se levantó
    Docker); es una lectura de las rutas, no una ejecución confirmada.

12. **`save_state()` no tiene ningún llamador.** Definida en `redis_state.py:202-203`, mencionada
    solo en el docstring de módulo (`redis_state.py:8`); el único escritor real de `scoring:{uid}`
    es `update_state()` (`redis_state.py:229`). Código muerto dentro de un módulo por lo demás
    activo.

13. **Columna `cierre_de_dia` de la tabla Postgres nunca se escribe explícitamente.** Está en el
    DDL (`sql/001_create_historial_scores.sql:19`, `DEFAULT TRUE`) pero el `INSERT` de
    `write_closed_day()` no la incluye en su lista de columnas (`history_store.py:47-58`) — siempre
    toma el default, columna vestigial en la práctica.

14. **`api/security/crypto.py` escribe material de clave a disco en el primer import** (`crypto.py:11-22`,
    `os.urandom()` + `open(path,"wb")`), con un comentario en el propio archivo que reconoce que no
    debería hacerlo así en un setup real. Irrelevante en la práctica porque nada lo importa, pero
    es una superficie de riesgo latente si alguien lo conecta sin revisar ese detalle.

---

## 10. Comparación contra la documentación existente

### `docs/api/arquitectura_api.md`

Documento extenso y ya bastante riguroso (se autodescribe como "relevamiento", no oficial). La
mayor parte de su descripción del pipeline de scoring, el modelo de estado en Redis y el manejo de
Postgres sigue vigente y coincide con lo verificado en esta auditoría independiente. Diferencias
concretas encontradas:

- **Números de línea desactualizados en todo el documento.** Cita, por ejemplo, `main.py:56-71` y
  `main.py:74` para `create_scoring_app()`/`app`; en el estado actual del archivo esas funciones
  están en `main.py:71-86` y `main.py:89`. Lo mismo ocurre con la mayoría de las citas a
  `routes.py`, `hybrid_service.py` y `redis_state.py` (desplazadas por la incorporación posterior
  de `POST /auth/login`, `AccionesConfig` y `ReentrenamientoConfig`). El contenido descrito sigue
  siendo correcto en casi todos los casos; solo el número de línea exacto quedó viejo.

- **Hallazgo #7 de ese documento ("las tres escrituras de configuración están protegidas solo por
  el tier de dashboard") está resuelto y ya no es cierto.** El código actual (`routes.py:144,158,172`)
  protege las tres con `require_admin_key`, no `require_api_key`. Esto fue un cambio deliberado,
  documentado en `docs/frontend/login_admin_tier_fix.md` (fechado 2026-08-01, una sesión de trabajo
  posterior a la redacción de `arquitectura_api.md`), que además agregó `POST /auth/login` para
  paliar la fricción de conseguir la key admin. `arquitectura_api.md` no fue actualizado tras ese
  cambio y sigue describiendo el estado anterior tanto en su tabla de endpoints como en su lista de
  hallazgos.

- **Hallazgo #6 de ese documento ("el README todavía referencia `api/app/main.py`") también está
  resuelto.** `README.md:13` ya dice explícitamente "no la aplicación heredada de `legacy/`", sin
  ninguna mención a `api/app/main.py` en las líneas relevantes verificadas en esta auditoría.

- **La precondición de artefactos ausentes, descrita como parcialmente mitigada en la cabecera de
  ese documento, no aplica en este entorno de trabajo concreto.** `scripts/models/`, `data/feature/`
  y `models/score_hibrido/` están gitignoreados (confirmado con `git check-ignore -v` sobre los
  tres) pero **actualmente presentes en disco** en este working tree — `load_artifacts()` cargaría
  sin error si se arrancara la API aquí y ahora. Esto no contradice la documentación (que describe
  correctamente el comportamiento en un clon limpio), pero es una precisión que vale la pena dejar
  explícita: el estado real de este checkout no reproduce el escenario de fallo que describe el
  documento.

- **Nuevo hallazgo no reportado ahí:** `GET /usuarios/{uid}/score` nunca incluye `accion_id` (ítem
  1 de §9 de este documento). El documento previo describe en detalle la asimetría de `explicacion`
  entre `POST /eventos` y `GET /usuarios/{uid}/score`, pero no menciona esta segunda asimetría, más
  simple y con el mismo efecto práctico (un consumidor de solo-lectura pierde información que sí
  tiene el flujo de escritura).

### `docs/api/xai_y_reentrenamiento.md`

Descripción técnica del mecanismo de explicabilidad (z-score reusando `scaler_isoforest`) y de la
configuración de periodicidad de reentrenamiento. Ambos mecanismos se verificaron íntegros y
consistentes con lo que describe: `explicar_features()` (`explainability.py:35-52`) efectivamente
reutiliza `StandardScaler.transform` como z-score, y `PUT /config/reentrenamiento`
(`routes.py:172-180`) efectivamente no dispara ningún entrenamiento, solo persiste una preferencia.
No se encontró nada en este documento que contradiga el código actual. Su propia sección final
("Pendiente menor") ya reconoce una inconsistencia menor de nombres (`CONFIG_KEY_SUFFIX` vs.
`CONFIG_KEY_PREFIX`) en el otro documento, no en sí mismo.

### No verificado en este entorno

- No se levantó la API (`uvicorn`), Redis ni Postgres reales — todo el análisis de comportamiento
  en tiempo de ejecución (arranque exitoso, respuestas HTTP reales, `GET /health` con servicios
  realmente caídos, comportamiento dentro del contenedor Docker) es una lectura estática del
  código, no una observación empírica.
- No se ejecutó `scripts/run_regression_test.py` ni `scripts/ensayo_demo_pep.py`.
- No se confirmó en runtime si `load_artifacts()` efectivamente carga sin error con los binarios
  presentes en este checkout — solo se confirmó su presencia en el filesystem.
- No se auditó `legacy/app/` en profundidad (fuera del alcance pedido); solo se usó para confirmar
  que `api/app/main.py` ya no existe en su ubicación original.
- No se confirmó en runtime si el dashboard efectivamente funciona hoy contra un backend con las
  tres escrituras en tier admin (solo se verificó por lectura de código de frontend y de los
  documentos de sesión `docs/frontend/login_admin_tier_fix.md` y
  `docs/frontend/umbrales_login_gate_reversion.md`).

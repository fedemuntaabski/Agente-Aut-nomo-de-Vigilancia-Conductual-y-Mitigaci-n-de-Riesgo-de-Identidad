# Auditoría técnica independiente — `api/` (PDP / motor de scoring)

Fecha: 2026-08-02, repasado y actualizado 2026-08-08. Rama `feature/data-preprocessing`.
Documento redactado desde cero, leyendo el código fuente completo de `api/app/scoring/` y de los
módulos de seguridad no integrados, sin copiar contenido de `docs/api/arquitectura_api.md` ni de
`docs/api/xai_y_reentrenamiento.md`. Esos dos documentos se usan solo como baseline de comparación
en la sección 10; cuando algo difiere de lo que ellos afirman, se dice explícitamente. Toda cita
`archivo:línea` fue verificada leyendo el archivo indicado en este entorno, en este momento — no se
asume que los números de línea de los documentos previos (ni de una versión anterior de este mismo
documento) sigan vigentes (y, de hecho, varios ya no lo están: ver §10).

El repaso del 08-08 extendió la cobertura a lo que `api/app/scoring/` gana entre el 02-08 y el
07-08: `DELETE /usuarios/{uid}`, `GET /usuarios/{uid}/eventos-recientes` (RF-09),
`POST /usuarios/{uid}/confirmar-accion` (RF-11), `GET`/`PUT /config/notificaciones` +
`app/scoring/notifications.py`, `POST`/`GET /config/auditoria` (RF-17), el catálogo de 6
`accion_id`, y los reintentos con backoff de `update_state()`. El código fuente de esos módulos se
releyó completo para este documento; los detalles de *qué sesión de trabajo* introdujo cada cambio
viven en `docs/general/sesiones_5.md`, `sesiones_7.md` y `sesiones_8.md` — citados acá solo como
referencia, no repetidos.

Todas las rutas de archivo son relativas a la raíz del repo:
`g:\PFI\Agente-Aut-nomo-de-Vigilancia-Conductual-y-Mitigaci-n-de-Riesgo-de-Identidad`.

---

## 1. Propósito y responsabilidad

La app FastAPI activa es `api/app/scoring/main.py`, instanciada como `app` en
`api/app/scoring/main.py:102`, construida por `create_scoring_app()`
(`api/app/scoring/main.py:84-99`). Arranca con `uvicorn app.scoring.main:app --port 8001`
(`docker_config/Dockerfile.api:10`), corriendo desde `api/`.

Es el **Policy Decision Point**: recibe eventos crudos vía `POST /eventos`
(`api/app/scoring/routes.py:73-77`), calcula un score híbrido (IsolationForest sobre agregado
diario + LSTM autoencoder sobre secuencias de 50 eventos), le aplica regla de piso y decaimiento
exponencial, lo traduce a `nivel_sugerido` + `accion_id` según umbrales/mapeos configurables en
caliente, mantiene el estado vivo por usuario en Redis (`api/app/scoring/redis_state.py`) y
espeja los días cerrados en Postgres (`api/app/scoring/history_store.py`).

**Qué NO hace, verificado leyendo el código, no solo inferido de CLAUDE.md:**

- No ejecuta ninguna acción de enforcement *sobre el host*. `ACCION_SUGERIDA`
  (`hybrid_service.py:31-36`) es texto libre para UI, y `accion_id` (vía `get_acciones()`,
  `config_store.py:86-88`) es un identificador de seis valores fijos —
  `ACCIONES_VALIDAS` (`config_store.py:70-77`): `alertar`, `terminar_procesos`, `denegar_carpeta`,
  `terminar_y_denegar`, `suspender_proceso`, `notificar_admin` — nunca un nombre de proceso, ruta ni
  comando. No hay ningún `subprocess`, `os.kill`, `icacls` ni llamada equivalente en todo
  `api/app/scoring/` (confirmado por lectura completa de los 16 módulos). **Única excepción real a
  "la API nunca produce un efecto externo":** cuando `accion_id == "notificar_admin"`,
  `notificar_admin_si_corresponde()` (`app/scoring/notifications.py:24-48`, invocada desde
  `hybrid_service.py:193-194`) sí dispara un efecto externo real — un email SMTP — pero no toca el
  host que generó el evento; sigue siendo la API decidiendo y ejecutando algo *fuera* del endpoint
  vigilado, no una acción de enforcement local. Ver §3 y §5.
- No reentrena ni refitea modelos. `artifacts.py` solo hace `joblib.load` / `load_model` /
  `pickle.load` sobre binarios ya existentes (`artifacts.py:64-110`, función `load_artifacts()`).
  `PUT /config/reentrenamiento` persiste una preferencia de periodicidad y nada más — ver §4 y §5.
- No relee Postgres para decidir el score en vivo. `history_store.py:1-5` lo declara en el
  docstring del módulo; ningún módulo de `scoring/` importa `get_historial`/`list_historial_uids`
  fuera de `routes.py` (que solo los expone como lectura de historial, nunca como entrada al
  cálculo).
- No genera eventos ni corre polling. Los produce `agent/` (eventos reales) o `scripts/`
  (replay/simulación) vía HTTP.
- No sirve el frontend ni contiene HTML/JS de UI — el dashboard es un proceso Vite aparte que
  consume estos endpoints cross-origin (CORS configurado en `main.py:91-97`).
- No tiene scheduler ni background task. El cierre de día calendario es reactivo: ocurre dentro
  de `_mutate()` cuando llega un evento cuya fecha difiere de `state.iso_day.date`
  (`hybrid_service.py:109-121`). Si no llega ningún evento nuevo para un uid, ese día nunca cierra
  ni se escribe a Postgres.

---

## 2. Inventario de módulos

Todos bajo `api/app/scoring/`, tamaños verificados por lectura completa:

| Archivo | Líneas | Qué hace |
|---|---|---|
| `__init__.py` | 0 (vacío) | Marcador de paquete. |
| `main.py` | 102 | Factory FastAPI: carga `.env` de la raíz por path absoluto + capa `api/.env` acotada a `SMTP_*` (`main.py:14-30`, ver §5), `lifespan` que anuncia modos degradados y carga artefactos (`main.py:60-81`), CORS, monta `router`. |
| `routes.py` | 374 | 21 endpoints HTTP (ver §3), `APIRouter()` sin prefijo. |
| `schemas.py` | 198 | Modelos Pydantic de request/response. |
| `auth.py` | 81 | `require_api_key`, `require_admin_key`, `authenticate()`, fail-open declarado. |
| `artifacts.py` | 117 | Carga única y read-only de los artefactos Fase 3-6; inyecta `scripts/` a `sys.path` para reusar `_score_common`/`_audit_common`. |
| `features.py` | 157 | Feature engineering evento a evento: 8 features LSTM + acumulador diario incremental de 8 features IsoForest. |
| `coverage.py` | 34 | `determine_coverage()` → `completa` / `parcial` / `sin_score`. |
| `explainability.py` | 53 | `explicar_features()`: interpreta el vector ya escalado por IsoForest como z-scores, hasta 3 features con `abs(z) >= 1.0`. |
| `isoforest_service.py` | 90 | Agregado diario incremental + `score_isoforest()` (decision_function → percentil empírico) + `feature_dict_desde()`. |
| `lstm_service.py` | 80 | Buffer de chunks no solapados de 50 eventos, error de reconstrucción, `lstm_risk_user` como percentil. |
| `hybrid_service.py` | 196 | Orquestador `process_event()`: combina IF+LSTM, regla de piso, decaimiento, cierre de día, escritura a Postgres, registro de evento reciente (RF-09) y disparo de `notificar_admin` cuando corresponde. |
| `config_store.py` | 144 | Umbrales, mapeo nivel→acción (6 valores), periodicidad de reentrenamiento y email de notificación, editables en caliente, persistidos en Redis. |
| `redis_state.py` | 307 | Estado JSON por uid en Redis (`scoring:{uid}`) + lista acotada de eventos recientes (`scoring:{uid}:eventos`, RF-09), `update_state()` optimista (WATCH/MULTI/EXEC, 20 reintentos con backoff+jitter), stand-in en memoria (`SCORING_FAKE_REDIS=1`). |
| `history_store.py` | 195 | SQLAlchemy contra Postgres/Supabase: upsert de día cerrado, borrado de historial por uid, auditoría de cambios de política (RF-17), lecturas de historial. |
| `notifications.py` | 49 | `notificar_admin_si_corresponde()`: envío best-effort de email SMTP para `accion_id="notificar_admin"`, credenciales por env var, nunca rompe `POST /eventos`. |
| `sql/001_create_historial_scores.sql` | 26 | DDL manual de `historial_scores`, ejecución única a mano, sin Alembic. |
| `sql/002_create_historial_politicas.sql` | 30 | DDL manual de `historial_politicas` (RF-17, auditoría de cambios de config, sin columna `uid`), RLS habilitado sin políticas (deniega `anon`/`authenticated`; la API entra como `postgres` del Session Pooler). |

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
guardan en texto plano en Redis (`redis_state.py:180-181`, `_redis_key(uid) = f"scoring:{uid}"`) y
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

`router = APIRouter()` sin prefijo (`routes.py:70`). 21 rutas en total (creció desde las 14 de la
versión anterior de este documento: se insertaron `confirmar-accion`, `DELETE /usuarios/{uid}`,
`eventos-recientes`, el par `/config/notificaciones` y el par `/config/auditoria` — no se
agregaron al final del archivo, así que casi todas las líneas de las rutas ya existentes también
se corrieron).

| Método | Ruta | Auth | Request | Response (200) | Casos borde verificados |
|---|---|---|---|---|---|
| POST | `/eventos` | `require_admin_key` (`routes.py:73`) | `EventoIn` (`schemas.py:8-17`) | `EventoScoreOut` | Ver desglose abajo — es el único endpoint que muta estado de scoring. |
| GET | `/usuarios/{uid}/score` | `require_api_key` (`routes.py:80`) | — | `EventoScoreOut` | 404 si `state.last_cobertura is None` (`routes.py:83-84`, uid sin eventos). `accion_id` **sí** se incluye hoy (`state.last_accion_id`, `routes.py:97`) — ver §9, este era un hallazgo del documento anterior y ya está resuelto en el código actual. |
| POST | `/usuarios/{uid}/confirmar-accion` | `require_admin_key` (`routes.py:105`) | `ConfirmarAccionIn` (`schemas.py:171-180`) | `ConfirmarAccionOut` | RF-11: el agente (PEP) reporta si una mitigación decidida por la API se ejecutó o falló en el host. Solo registra el reporte en el estado (`last_confirmacion_*`, `routes.py:113-118`); no valida contra el `accion_id` que la API sugirió — el agente puede reportar con latencia. `alertar` no genera confirmación (no hay nada que ejecutar). |
| POST | `/usuarios/{uid}/reset` | `require_admin_key` (`routes.py:126`) | — | `ResetOut` | Borra solo `scoring:{uid}`; no toca `scoring:{uid}:eventos`, `scoring:config:*` ni Postgres. |
| DELETE | `/usuarios/{uid}` | `require_admin_key` (`routes.py:132`) | — | `204` sin body | Herramienta de limpieza para pruebas/demo (`routes.py:132-150`): a diferencia de `POST .../reset`, borra también `scoring:{uid}:eventos` (`delete_recent_events`) **y** todas las filas de `historial_scores` en Postgres para ese uid (`delete_historial`), para no contaminar la baseline/decaimiento de la corrida siguiente. No toca `historial_politicas` (auditoría de config global, sin `uid`). 404 si el uid no tenía ni estado en Redis ni filas en Postgres (`routes.py:144,148-149`). |
| GET | `/usuarios/{uid}/eventos-recientes` | `require_api_key` (`routes.py:153`) | — | `EventosRecientesOut` | RF-09: últimos eventos evaluados de `uid`, más reciente primero, hasta el límite configurado (`GET/PUT /config/eventos`, default 30 — antes fijo en 20). Ver desglose de campos en §3.1. |
| GET | `/usuarios/{uid}/historial` | `require_api_key` (`routes.py:161`) | query `desde`, `hasta`, `limit` (default 90) | `HistorialScoresOut` | `limit` recortado a `[1, 365]` (`routes.py:165`), nunca rechazado. |
| GET | `/usuarios/historial` | `require_api_key` (`routes.py:180`) | query `limit` (default 500) | `UsuariosHistorialOut` | `limit` recortado a `[1, 1000]` (`routes.py:182`). Si Postgres falla con `SQLAlchemyError`/`RuntimeError`, devuelve `items=[]`, `postgres_ok=false` en vez de propagar el error (`routes.py:183-192`). |
| GET | `/usuarios` | `require_api_key` (`routes.py:197`) | query `limit` (default 50), `offset` (default 0) | `UsuariosListOut` | `limit` recortado a `[1, 200]`, `offset` a `>= 0` (`routes.py:199-200`). `total` es la cantidad total de uids conocidos, no el tamaño de la página (`routes.py:216`). |
| GET | `/config/umbrales` | `require_api_key` (`routes.py:219`) | — | `UmbralesConfig` | Redis si existe override, si no `artifacts.config["umbrales"]` (`config_store.py:41-44`). |
| PUT | `/config/umbrales` | **`require_admin_key`** (`routes.py:225`) | `UmbralesConfig` | `UmbralesConfig` | `ValueError` de validación → 400 (`routes.py:227-230`). |
| GET | `/config/acciones` | `require_api_key` (`routes.py:234`) | — | `AccionesConfig` | Redis o `ACCIONES_DEFAULT` (`config_store.py:109-114`) — default sigue siendo `alto→terminar_procesos`, viejo; el mapeo vigente hoy en Redis es `alto→alertar`, override post-50% deliberado (ver `CLAUDE.md`). |
| PUT | `/config/acciones` | **`require_admin_key`** (`routes.py:239`) | `AccionesConfig` | `AccionesConfig` | `ValueError` → 400 (`routes.py:241-244`). Cada valor debe estar en `ACCIONES_VALIDAS`, hoy 6 valores — ver §4. |
| GET | `/config/reentrenamiento` | `require_api_key` (`routes.py:248`) | — | `ReentrenamientoConfig` | Redis o default 30 días (`config_store.py:106-110`). |
| PUT | `/config/reentrenamiento` | **`require_admin_key`** (`routes.py:253`) | `ReentrenamientoConfig` | `ReentrenamientoConfig` | `ValueError` → 400 (`routes.py:257-260`). Solo persiste `periodo_dias`; `reentrenamiento_automatico`/`nota` del body se ignoran, la respuesta se reconstruye con los defaults del schema (`routes.py:261`). No dispara ningún entrenamiento — ver §4. |
| GET | `/config/notificaciones` | `require_api_key` (`routes.py:264`) | — | `NotificacionesConfig` | `email_admin=None` si nunca se configuró (`config_store.py:129-133`, sin default de negocio a diferencia de umbrales/acciones/reentrenamiento). |
| PUT | `/config/notificaciones` | **`require_admin_key`** (`routes.py:269`) | `NotificacionesConfig` | `NotificacionesConfig` | 400 explícito si `email_admin is None` (`routes.py:271-272`, *antes* de llamar a `set_email_admin`), 400 también si el email tiene formato inválido (`_validate_email_admin`, `config_store.py:141-143`). **No hay forma de volver `email_admin` a `null` una vez seteado** — ni `DELETE`, ni un `PUT` que acepte `None` (este mismo endpoint lo rechaza). Recomendación, no aplicada: agregar una vía de reset explícita si se quiere cerrar el gap; es cambio de contrato, no un fix de una línea. |
| POST | `/config/auditoria` | `require_admin_key` (`routes.py:280`) | `AuditoriaEntryIn` (`schemas.py:132-140`) | `AuditoriaEntryIn` (eco) | RF-17: el frontend llama esto en el `onSuccess` de un `PUT /config/*` exitoso, para dejar rastro de quién cambió qué. Best-effort (`write_audit_entry`, `history_store.py:145-173`): si Postgres no responde, se loguea y se traga, no rompe el flujo. `actor` es una etiqueta de cliente no verificada — la API no tiene identidad real de usuario. |
| GET | `/config/auditoria` | `require_api_key` (`routes.py:289`) | query `limit` (default 50) | `AuditoriaListOut` | `limit` recortado a `[1, 200]` (`routes.py:291`). Mismo patrón `postgres_ok` que `GET /usuarios/historial` (`routes.py:292-296`). |
| GET | `/health` | **ninguna** (`routes.py:310`, sin `Depends`) | — | `HealthStatus` | Nunca da error HTTP: captura `RuntimeError` (artefactos no cargados) y `redis.exceptions.RedisError` (`routes.py:312-344`) y responde `status="degraded"`. |
| POST | `/auth/login` | ninguna | `LoginIn` | `LoginOut` | 401 si usuario/password no matchean, mismo mensaje para "no existe" y "password incorrecta" (`routes.py:370-371`). `api_key` puede volver `None` en éxito si la key de ese tier no está seteada en el entorno (`auth.py:70-78` — fail-open, no un bug). |

**Hallazgo (histórico, sigue vigente) sobre el nivel de auth de los 5 `PUT /config/*`:** los cinco
(`umbrales`, `acciones`, `reentrenamiento`, `notificaciones`, y el `POST /config/auditoria`) exigen
`require_admin_key`, **no** `require_api_key` (`routes.py:225,239,253,269,280`, confirmado por grep
línea por línea). Esto es relevante porque contradice tanto `docs/api/arquitectura_api.md` como
el comentario vigente en `.env.example` — ver §10. **Verificación en vivo, no solo lectura de
código:** los 21 endpoints fueron probados contra la API real el 2026-08-07 (sin key / con key
incorrecta en ambos casos negativos) sin encontrar ningún gap — `require_api_key` devuelve 401 en
ambos casos negativos, `require_admin_key` devuelve 403 en ambos; solo `GET /health` y
`POST /auth/login` quedan deliberadamente sin `Depends` de auth. Tabla completa por endpoint en
`docs/general/sesiones_8.md §3`, no repetida acá.

### 3.1. `GET /usuarios/{uid}/eventos-recientes` (RF-09)

Lee `list_recent_events(uid)` (`redis_state.py:261-264`) sobre `scoring:{uid}:eventos`, una **LIST**
de Redis (no el JSON de `scoring:{uid}`) construida por `push_recent_event()`
(`redis_state.py:249-258`), llamada desde `hybrid_service.py:183-190` en cada `POST /eventos`, fuera
de la transacción `update_state`. `push_recent_event` hace `LPUSH` + `LTRIM` con el límite resuelto
en el momento de la escritura desde `config_store.get_eventos_recientes_limite()` (Redis, default
30; antes fijo en 20/`max_len=20`) — `LPUSH` inserta en la cabeza, así que `LRANGE 0 -1` ya devuelve
más-reciente-primero sin ordenar en Python (`redis_state.py:261-264`).

Cada entrada (`EventoRecienteItem`, `schemas.py:76-88`) trae `timestamp`, `tipo`,
`risk_score_hibrido`, `nivel_sugerido`, `accion_id` y `detalle`. `detalle` es un string corto
derivado de `event["params"]` por `_derivar_detalle()` (`hybrid_service.py:58-73`): nombre de
archivo para `file_created`/`file_written`/`file_deleted`/`file_renamed`, nombre de proceso para
`app_enabled`/`app_disabled`, `"ip:puerto"` para `public_share_accessed`; `None` para cualquier otro
tipo de evento sin campo relevante — no amplía el contrato del evento, solo lee campos que
`agent/collectors.py` ya manda. `detalle` tiene default `None` en el schema no solo por estilo:
entradas persistidas en Redis antes de que este campo existiera no lo tienen, y sin ese default
`EventoRecienteItem(**item)` fallaría con "field required" al leerlas (`schemas.py:85-88`).

`list_uids()` (`redis_state.py:196-207`) tuvo que aprender a excluir también las claves que
terminan en `:eventos` (`EVENTOS_KEY_SUFFIX`, `redis_state.py:193`), además del prefijo `config:`
ya existente — sin ese filtro, `scoring:{uid}:eventos` (una LIST) se confundiría con un uid string y
`load_state()` reventaría con `WRONGTYPE` al hacer `GET` sobre una key que es una lista
(`redis_state.py:204-205`).

### Desglose de `POST /eventos`

```
post_evento(evento: EventoIn)          # routes.py:73-77
  → get_artifacts()
  → process_event(evento.uid, evento.model_dump(), artifacts)   # hybrid_service.py:86
  → EventoScoreOut(**result)
```

`process_event()` prepara valores puros (`event_time`, `event_date`, `uid_type`, `country`,
`hybrid_service.py:92-95`) y delega todo a `update_state(uid, _mutate)`
(`redis_state.py:271-306`, WATCH/MULTI/EXEC con reintento). Dentro de `_mutate`
(`hybrid_service.py:100-180`):

1. `state.total_events += 1` (`hybrid_service.py:102`).
2. **Corte temprano**: si `uid_type == "ipaddress"` o `total_events > 500_000`
   (`SERVICE_ACCOUNT_VOLUME_THRESHOLD`, `hybrid_service.py:29,104`) → respuesta `_sin_score_response()`
   (`hybrid_service.py:76-83`): `risk_score_hibrido=None`, `nivel_sugerido=None`,
   `cobertura="sin_score"`, `accion_sugerida="Fuera de alcance del scoring."`, **sin la clave
   `explicacion`** (queda `None` por el default de `schemas.py:34`) y **sin la clave `accion_id`**
   (mismo default `None` de `schemas.py:33`). Retorno inmediato, nada se calcula.
3. **Cierre de día calendario** (`hybrid_service.py:109-121`): si `state.iso_day.date` difiere de
   `event_date` y hay `last_day_score` previo, pliega el día anterior en el ancla
   (`_fold_in_closed_day`, `hybrid_service.py:47-55`) y arma el dict `closed_day` para Postgres.
4. **Camino LSTM**: `compute_lstm_event_features()` (`features.py:59-98`) calcula las 8 features
   de secuencia; `update_lstm_buffer()` (`lstm_service.py:29-48`) descarta el evento si su `type`
   no estaba en el vocabulario de entrenamiento (`type_encoded is None`); al llegar a 50 eventos
   corre inferencia y reinicia el buffer (ventanas **no** solapadas).
5. `state.continuity` se actualiza con `(time, country, type)` de este evento
   (`hybrid_service.py:131`).
6. **Camino IsoForest**: `update_daily_aggregate()` (`isoforest_service.py:48-59`) acumula el
   evento en el día; `score_isoforest()` (`isoforest_service.py:76-89`) escala las 8 features,
   corre `decision_function`/`predict` del IsolationForest, convierte a percentil empírico contra
   `iso_train_reference` con `higher_is_riskier=False` (`_score_common.py:31-38`).
7. **Explicabilidad** (`hybrid_service.py:135`): `explicar_features(feature_dict, artifacts)`
   (`explainability.py:35-52`) vuelve a correr `scaler_isoforest.transform` sobre el **mismo**
   `feature_dict` que `score_isoforest` ya había escalado en el paso 6 — transform duplicado por
   evento, ver §9.
8. **Cobertura**: `determine_coverage(uid_type, total_events, chunks_completed)`
   (`coverage.py:26-33`, llamado en `hybrid_service.py:137`).
9. **Combinación** (`hybrid_service.py:139-147`): si `cobertura == "completa"`,
   `combine_weighted_average(risk_iso, lstm_risk_user, w_iso)` (`_score_common.py:41-42`); si no,
   solo `risk_iso` e `is_anomaly_lstm_user = False`.
10. `state.last_day_score` = score del día **pre-decaimiento** (`hybrid_service.py:149`).
11. **Decaimiento provisional** (`hybrid_service.py:151-154`): pliega el score de hoy sobre el
    ancla del último día cerrado (`vida_media_dias`), pero **no persiste** ese ancla — el ancla
    solo avanza en el paso 3, al cierre real de día.
12. **Nivel con regla de piso** (`hybrid_service.py:156-160`): `get_umbrales(artifacts)` lee Redis
    en cada evento; `assign_nivel_con_piso()` (`_score_common.py:85-101`) eleva el nivel a
    `regla_piso.nivel_minimo` (`"alto"`) si `is_anomaly_iso OR is_anomaly_lstm_user`, sin degradar
    un nivel ya superior.
13. `accion_id = get_acciones()[nivel_sugerido]` (`hybrid_service.py:162`), leído de Redis en cada
    evento igual que los umbrales — hoy resuelve a uno de los 6 valores de `ACCIONES_VALIDAS` (§4).
14. Se guarda el snapshot (`last_risk_score_hibrido`, `last_nivel_sugerido`, `last_cobertura`,
    `last_accion_sugerida`, `last_accion_id`, `hybrid_service.py:164-168`) y se arma la respuesta
    con `explicacion` y `accion_id` (`hybrid_service.py:170-179`).

Fuera de `_mutate`, en este orden (`hybrid_service.py:182-194`):

15. `update_state(uid, _mutate)` (línea 182).
16. `push_recent_event(uid, {...})` (líneas 183-190): registra la entrada en
    `scoring:{uid}:eventos` — ver §3.1. Deliberadamente fuera de la transacción optimista de
    `update_state`, igual que el resto de lo que sigue.
17. Si `closed_day` quedó poblado, `write_closed_day(**closed_day)` (línea 192) — la escritura a
    Postgres queda fuera de la transacción porque `_mutate` debe ser puro y puede reintentarse.
18. Si `response["accion_id"] == "notificar_admin"`,
    `notificar_admin_si_corresponde(uid, nivel_sugerido, risk_score_hibrido)` (líneas 193-194) —
    ver §5 para el detalle del envío de email. Todo lo de este bloque (16-18) corre exactamente una
    vez por evento, incluso si `update_state` tuvo que reintentar internamente por `WatchError`
    (`_mutate` sí puede correr más de una vez; este bloque, no).

---

## 4. Pipeline de scoring: qué es fijo vs. configurable

| Parámetro | Origen | Editable en runtime |
|---|---|---|
| `w_iso` (peso IsoForest en la combinación) | `models/score_hibrido/config_score_hibrido.json` → `artifacts.config["w_iso"]`, valor actual `0.5` | **No.** Leído en `hybrid_service.py:142`, sin endpoint que lo modifique. |
| `vida_media_dias` (half-life del decaimiento) | mismo JSON, valor actual `3.0` | **No.** Leído en `hybrid_service.py:112,152`. |
| `regla_piso.nivel_minimo` | mismo JSON, valor actual `"alto"` | **No.** Leído en `hybrid_service.py:159`. |
| `umbrales` (rangos por nivel) | mismo JSON como default; override en Redis `scoring:config:umbrales` | **Sí**, vía `PUT /config/umbrales` (tier admin). |
| Mapeo `nivel → accion_id` | `config_store.ACCIONES_DEFAULT` (`config_store.py:109-114`) como default; override en Redis `scoring:config:acciones`. Mapeo vigente hoy (post-50%, sesión 2026-09-01): `bajo→alertar, medio→alertar, alto→alertar, critico→terminar_y_denegar` — **no** coincide con `ACCIONES_DEFAULT` (que sigue con `alto→terminar_procesos`); decisión deliberada de mantener lo que arrancó como prueba, ver `CLAUDE.md`. | **Sí**, vía `PUT /config/acciones` (tier admin). |
| `email_admin` (destino de `accion_id="notificar_admin"`) | sin default de negocio (a diferencia de las tres filas de arriba); `None` hasta que se configure; persistido en Redis `scoring:config:email_admin` | **Sí**, vía `PUT /config/notificaciones` (tier admin) — ver §5. |
| `periodo_dias` de reentrenamiento | `config_store.PERIODO_REENTRENAMIENTO_DEFAULT_DIAS = 30` (`config_store.py:36`) como default; override en Redis `scoring:config:reentrenamiento` | **Sí** en el sentido de "se persiste la preferencia"; **no dispara nada**. No hay endpoint, scheduler ni background task que ejecute un reentrenamiento — el único mecanismo real son los notebooks manuales `scripts/Fase4_forest.ipynb` / `scripts/Fase5_autoencoders.ipynb`, ajenos por completo a la API. `ReentrenamientoConfig.nota` (`schemas.py:120-123`) lo declara explícitamente en cada respuesta. |
| `SEQUENCE_LENGTH = 50` (tamaño de ventana LSTM) | hardcodeado, `lstm_service.py:19` | No. |
| `LSTM_USER_PERCENTIL_PISO = 95.0` | hardcodeado, `lstm_service.py:20` | No. |
| `SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000` | hardcodeado **dos veces**: `hybrid_service.py:29` y `coverage.py:19` | No. Sin ningún mecanismo que las mantenga sincronizadas si una cambia y la otra no. |
| Off-hours = `hour < 7 or hour > 20` | hardcodeado, `features.py:129` | No. |
| `max_retries = 20` de `update_state`, con backoff+jitter | hardcodeado, `redis_state.py:274,302` | No. Subido desde `5` sin backoff tras un gap de concurrencia encontrado contra Upstash real (el stand-in en memoria nunca lanza `WatchError` porque `.watch()` ahí es un no-op, así que el gap solo aparecía bajo carga real) — ver `docs/general/sesiones_4.md` y `docs/api/dependencias_upstash_supabase.md`. |
| `SMTP_TIMEOUT_SEC = 3` (timeout de envío de `notificar_admin`) | hardcodeado, `notifications.py:21` | No. |
| `TOP_N_FEATURES = 3`, `Z_SCORE_MINIMO = 1.0` (explicabilidad) | hardcodeado, `explainability.py:21-22` | No. |

Esto coincide con lo que documenta CLAUDE.md ("Configuración: fija vs. runtime"), verificado
directamente contra el JSON y el código: `models/score_hibrido/config_score_hibrido.json` en este
entorno contiene exactamente `w_iso=0.5`, `vida_media_dias=3.0`, umbrales
`[0,40)/[40,70)/[70,90)/[90,100.0001)`, `regla_piso.nivel_minimo="alto"`.

---

## 5. Configuración runtime y persistencia

Cuatro claves de configuración editable viven en Redis, todas bajo el prefijo `scoring:config:`:

| Clave Redis | Setter | Validación | Fallback si no existe |
|---|---|---|---|
| `scoring:config:umbrales` | `set_umbrales()` (`config_store.py:47-49`) | `_validate_umbrales()` (`config_store.py:52-66`): exactamente los 4 niveles, `bajo` empieza en `0.0`, cada rango `low < high`, rangos contiguos sin huecos ni solapes, `critico.high >= 100.0` | `artifacts.config["umbrales"]` (el JSON fijo) |
| `scoring:config:acciones` | `set_acciones()` (`config_store.py:91-93`) | `_validate_acciones()` (`config_store.py:96-103`): exactamente los 4 niveles, cada valor uno de `ACCIONES_VALIDAS` (6 valores, `config_store.py:70-77`: `alertar`, `terminar_procesos`, `denegar_carpeta`, `terminar_y_denegar`, `suspender_proceso`, `notificar_admin` — los dos últimos son los agregados más recientes, ver `docs/general/sesiones_5.md`) | `ACCIONES_DEFAULT` (`config_store.py:109-114`) — sigue con `alto→terminar_procesos`, viejo; ver fila de arriba en §4 y `CLAUDE.md` sobre el mapeo vigente en Redis |
| `scoring:config:reentrenamiento` | `set_periodo_reentrenamiento()` (`config_store.py:113-115`) | `_validate_periodo_reentrenamiento()` (`config_store.py:118-123`): `1 <= dias <= 365` | `30` (`PERIODO_REENTRENAMIENTO_DEFAULT_DIAS`) |
| `scoring:config:email_admin` | `set_email_admin()` (`config_store.py:136-138`) | `_validate_email_admin()` (`config_store.py:141-143`): regex simple `usuario@dominio.tld` | `None` — a diferencia de las tres filas de arriba, no tiene default de negocio; `notificar_admin` sigue siendo un `accion_id` válido con `email_admin=None`, solo que no envía nada (ver §3.1 en `notifications.py`). |

Los cuatro getters (`get_umbrales`, `get_acciones`, `get_periodo_reentrenamiento`,
`get_email_admin`) hacen `get_redis_client().get(...)` sin `try/except`: si Redis no está
disponible, la excepción de la librería `redis` se propaga sin capturar hacia el handler de
FastAPI, que no tiene ningún exception handler global registrado (`main.py:84-99` no llama a
`app.exception_handler`) — el cliente recibe un **500 con traceback**, no un 503 controlado. Esto
aplica también dentro de `_mutate()` en `POST /eventos` (`hybrid_service.py:156,162`), que llama
`get_umbrales`/`get_acciones` en cada evento.

`get_periodo_reentrenamiento()` (`config_store.py:106-110`) además es fràgil ante un valor Redis
corrupto: si la clave existe pero el JSON no tiene `periodo_dias` o no es numérico,
`int(json.loads(raw)["periodo_dias"])` lanza `KeyError`/`ValueError` sin capturar → 500. Mismo
patrón sin guarda en `get_umbrales()` (`config_store.py:41-44`, acceso directo a
`data.items()` sin validar forma).

`list_uids()` (`redis_state.py:196-207`) excluye del listado de `GET /usuarios` tanto las claves de
config (**prefijo** `CONFIG_KEY_PREFIX = "config:"`, `redis_state.py:187,202`) como las de eventos
recientes (**sufijo** `EVENTOS_KEY_SUFFIX = ":eventos"`, `redis_state.py:193,204`) sobre el sufijo
de la clave tras `scoring:` — no por nombre exacto, así que cualquier clave nueva bajo
`scoring:config:*` o `scoring:*:eventos` queda excluida automáticamente. Este segundo filtro es
nuevo (RF-09): antes de agregarlo, `scoring:{uid}:eventos` se colaba como si fuera un uid y
`load_state()` reventaba con `WRONGTYPE` (ver §3.1).

No hay TTL en ninguna clave Redis del módulo (ninguna llamada a `expire`/`setex`/`ttl` en todo
`api/app/scoring/`, confirmado por lectura completa de `redis_state.py` y `config_store.py`).
`scoring:{uid}` vive indefinidamente hasta un `POST /usuarios/{uid}/reset` o
`DELETE /usuarios/{uid}` explícito; `scoring:{uid}:eventos` solo se limpia junto con `DELETE`, no
con `reset` (`redis_state.py:267-268`, `routes.py:145-146`).

**Si Redis no está disponible:** ningún catch específico en el camino de escritura de eventos ni
en los getters de config — se propaga como 500. La única ruta que sí lo maneja es `GET /health`,
que captura `redis.exceptions.RedisError` en el `ping()` (`routes.py:332-336`) y reporta
`redis_ok=false`, `status="degraded"`, pero sin abortar la respuesta.

**Correcciones al `.env`/entorno (2026-08-07, ver `docs/general/sesiones_8.md §1`):** `main.py`
llamaba antes a `load_dotenv()` sin path, que busca subiendo desde el cwd — con el arranque que
indica el guion de ejecución (`cd api && uvicorn ...`), encontraba `api/.env` (gitignored,
credenciales placeholder rotas) antes de llegar al `.env` real de la raíz del repo. El fix vigente
(`main.py:14-30`) carga primero el `.env` de la raíz por path absoluto derivado de `__file__`
(`Path(__file__).resolve().parents[3] / ".env"`, sin `override=True`), y solo después capa
`api/.env` encima, pero acotado exclusivamente a claves `SMTP_*` (`main.py:28-30`, filtro manual
sobre `dotenv_values()`) — cualquier otra clave de `api/.env` (p. ej. un `SCORING_ADMIN_KEY` de
ejemplo desactualizado) ya no se filtra al proceso.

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

Ambos casos se anuncian por log al arrancar (`main.py:44-57`), no de forma silenciosa, pero solo
como una línea de WARNING — no hay ningún indicador en las respuestas HTTP de que la API está en
modo fail-open. El mensaje del segundo caso ya menciona `DELETE /usuarios/{uid}` junto a
`POST /eventos` y `POST /usuarios/{uid}/reset` como las tres rutas que quedan sin auth
(`main.py:56-57`).

`GET /health` no tiene ninguna dependencia de auth (`routes.py:310`, sin `Depends`) y devuelve
qué artefactos cargaron y si Redis responde — información interna expuesta sin protección.

`POST /auth/login` (`routes.py:361-373`) también es público, respaldado por `authenticate()`
(`auth.py:62-80`): tabla de exactamente 2 usuarios hardcodeados en memoria (`admin` con password
de `ADMIN_PASSWORD` env, default `"admin"`; `operador` con `OPERADOR_PASSWORD`, default
`"operador"`), sin base de datos, sin hashing de contraseña (comparación directa por
`hmac.compare_digest` contra el valor plano del env), sin alta/baja de usuarios.

**Nivel de auth por tipo de escritura, verificado por grep exacto sobre `routes.py`:**

- `POST /eventos`, `POST /usuarios/{uid}/confirmar-accion`, `POST /usuarios/{uid}/reset`,
  `DELETE /usuarios/{uid}`, `PUT /config/umbrales`, `PUT /config/acciones`,
  `PUT /config/reentrenamiento`, `PUT /config/notificaciones`, `POST /config/auditoria` →
  todas exigen `require_admin_key` (`routes.py:73,105,126,132,225,239,253,269,280`) — es decir, las
  **cinco** rutas `PUT`/`POST` de `/config/*` exigen la key admin, no la de dashboard.
- Todas las lecturas (`GET /usuarios/...`, `GET /config/...`) exigen `require_api_key` (acepta
  también la key admin, por ser superset).

**Verificado en vivo, no solo por lectura de código** (2026-08-07, API real, sin key / con key
incorrecta contra los 21 endpoints): sin gaps — `require_api_key` devolvió 401 en ambos casos
negativos para cada endpoint de ese tier, `require_admin_key` devolvió 403 en ambos casos para cada
endpoint de ese tier; solo `GET /health` y `POST /auth/login` no exigieron nada, como se espera.
Tabla completa endpoint por endpoint en `docs/general/sesiones_8.md §3`, no repetida acá.

Esto es relevante para el frontend: si las escrituras de configuración exigen la key admin, esa key
tiene que llegarle al navegador de alguna forma para que el dashboard pueda guardarlas. Se verificó
en `frontend/src/lib/dashboardAuth.ts:1-17` y `frontend/.env.example:1-11` que el mecanismo actual
es `VITE_SCORING_ADMIN_KEY`, una env var de Vite que **se hornea en el bundle de producción**
(queda visible en devtools/network de cualquier usuario del dashboard) — documentado ahí mismo como
"Aceptable solo en dev local; NUNCA usar esto en un deploy real". El login usuario/contraseña
(`POST /auth/login`) existe en el backend y está conectado a la UI del dashboard desde el
commit `27ed13a` (2026-08-09, ver `docs/general/sesiones_17.md`) — gatea `/umbrales` y el resto
de rutas vía `ProtectedShell`. Esto supera lo que documentaba
`docs/frontend/login_admin_gate_historia.md` Parte 3/3 (fechado 2026-08-01), que quedó obsoleto
tras ese commit.

CORS: `allow_origins` desde `SCORING_CORS_ORIGINS` (env, default `http://localhost:5173`),
`allow_methods=["GET","POST","PUT","DELETE"]`, `allow_headers=["*"]` (`main.py:91-97`). `DELETE`
se agregó junto con `DELETE /usuarios/{uid}` — a diferencia de una versión anterior de este
documento, hoy **sí** hay un método `DELETE` expuesto y CORS lo permite explícitamente. Sigue sin
haber `PATCH` en ningún endpoint, consistente con los métodos permitidos.

No hay rate limiting, ni CSRF, ni sanitización de `uid` como parámetro de path más allá de lo que
FastAPI hace por defecto — `uid` se usa directo como sufijo de clave Redis
(`redis_state.py:180-181`) y como parámetro bindeado en SQL vía SQLAlchemy `text()` con parámetros
nombrados (`history_store.py:53-75` en `write_closed_day`, `:85-91` en `list_historial_uids`,
`:103-106` en `delete_historial`, `:129-139` en `get_historial` — parametrizado correctamente, no
hay concatenación de string en las queries SQL revisadas). `uid` tampoco tiene `min_length` en ningún
schema (`EventoIn.uid`, `schemas.py:11`, y los demás campos `uid: str`): `POST /eventos` con
`uid=""` devuelve 200, no 4xx, y crea un uid "fantasma" navegable desde `GET /usuarios`. Recomendado
(no implementado en esta sesión, cambio de contrato fuera de alcance): agregar
`Field(min_length=1)`. Ver `docs/general/sesiones_8.md §4`.

---

## 7. Manejo de errores y modos degradados

| Situación | Comportamiento verificado | Ubicación |
|---|---|---|
| Artefactos de modelo faltantes al arrancar | `load_artifacts()` lanza `FileNotFoundError`; el `lifespan` lo captura, loguea un mensaje explícito con instrucciones (regenerar `scripts/models/`, correr `export_train_references.py`, correr los notebooks Fase4/Fase5) y hace `raise SystemExit(1)` — **la app no llega a arrancar**. | `main.py:64-79` |
| `get_artifacts()` llamado antes de `load_artifacts()` | `RuntimeError("Artefactos no cargados todavia...")` | `artifacts.py:113-116` |
| Redis caído, en el camino de scoring/config | Sin `try/except` en ningún punto de `hybrid_service.py`, `config_store.py` ni `redis_state.py` fuera de `update_state`'s `WatchError`; una excepción de `redis-py` (p.ej. `ConnectionError`) se propaga como 500 no manejado — no existe exception handler global en `create_scoring_app()`. | `main.py:84-99` (ausencia), `redis_state.py:271-306` |
| Redis caído, en `GET /health` | Capturado explícitamente: `redis_ok=false`, `status="degraded"`, 200 igual. | `routes.py:332-336` |
| `update_state` agota sus 20 reintentos (con backoff+jitter) por `WatchError` concurrente | `RuntimeError` sin capturar → 500. Umbral subido desde 5 sin backoff — ver §4. | `redis_state.py:306` |
| Postgres caído/no configurado, al **escribir** día cerrado | `write_closed_day()` atrapa `except Exception` genérico, loguea con `logger.exception` y **no relanza** — `POST /eventos` nunca falla por esto, a costa de perder el historial silenciosamente. | `history_store.py:76-77` |
| Postgres caído, en `GET /usuarios/historial` | `list_historial_uids()` loguea y **relanza**; la ruta captura solo `SQLAlchemyError`/`RuntimeError` y responde `postgres_ok=false` — cualquier otra excepción no capturada se propaga como 500. | `history_store.py:92-94`, `routes.py:183-192` |
| Postgres caído, en `GET /usuarios/{uid}/historial` | `get_historial()` captura `except Exception` genérico y devuelve `[]` — el cliente **no puede distinguir** "sin historial" de "Postgres caído" (`HistorialScoresOut` no tiene campo `postgres_ok`). | `history_store.py:140-142`, `schemas.py:71-73` |
| Postgres caído, en `DELETE /usuarios/{uid}` | `delete_historial()` loguea y **relanza** (mismo criterio que `list_historial_uids`, no traga el error: el endpoint necesita saber si el borrado realmente funcionó) — se propaga como 500 no capturado por la ruta. | `history_store.py:107-109`, `routes.py:132-150` |
| `SUPABASE_DB_URL` no configurada | `get_engine()` lanza `RuntimeError("SUPABASE_DB_URL no configurada")`, capturado por los mismos paths de arriba según el endpoint. | `history_store.py:27-31` |
| Payload de evento inválido (tipos incorrectos) | Pydantic devuelve 422 automático vía `EventoIn`. | `schemas.py:8-17` |
| `uid=""` (string vacío) en `POST /eventos` | Pydantic lo acepta (`uid: str` sin `min_length`) — 200, no 4xx. Crea un uid "fantasma" navegable desde `/usuarios`. Recomendación sin aplicar: `min_length=1`. | `schemas.py:11` |
| `time` del evento no parseable como ISO8601 | `parse_event_time()` no tiene try/except; un `ValueError` de `datetime.fromisoformat` se propaga como 500. | `features.py:37-38` |
| `PUT /config/*` con datos que violan las reglas de validación | `ValueError` de `_validate_*` capturado explícitamente y traducido a HTTP 400. | `routes.py:227-230, 241-244, 257-260, 273-276` |
| `PUT /config/notificaciones` con `email_admin=None` | 400 explícito ("email_admin es requerido"), chequeado *antes* de llamar `set_email_admin` — no hay forma de volver a `null` un `email_admin` ya seteado (ni este `PUT` lo acepta, ni existe un `DELETE` para esa clave). Recomendación sin aplicar. | `routes.py:271-272` |
| Falla de envío SMTP en `notificar_admin` | `except Exception` genérico, logueado y tragado — nunca rompe `POST /eventos`. Sin `SMTP_HOST`/`email_admin` configurados, ni siquiera se intenta (estado esperado, no error). | `notifications.py:27-29, 47-48` |
| Paginación fuera de rango (`limit`/`offset`) | Se **recorta silenciosamente**, nunca se rechaza con 400. | `routes.py:165, 182, 199-200, 291` |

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
`artifacts.py:20-26` agrega `scripts/` a `sys.path` y `scripts/_score_common.py` (que sí importa
`pandas`, línea 10) se ejecuta en el mismo proceso. El envío de email de `notifications.py` usa
`smtplib` (stdlib, sin entrada en `requirements.txt`).

### Servicios externos

| Servicio | Variable de config | Default | Dónde se lee |
|---|---|---|---|
| Redis | `REDIS_URL` | `redis://localhost:6379/0` | `redis_state.py:21` (import-time) |
| Postgres/Supabase | `SUPABASE_DB_URL` | ninguno (→ `RuntimeError` en `get_engine`) | `history_store.py:17` (import-time) |
| SMTP (para `notificar_admin`) | `SMTP_HOST`/`PORT`/`USER`/`PASSWORD`/`FROM` | ninguno (→ no se intenta el envío, no error) | `notifications.py:26,32-35` (leídas en cada llamada, no import-time) |
| Filesystem (artefactos) | rutas derivadas de `REPO_ROOT = Path(__file__).resolve().parents[3]` | — | `artifacts.py:20-23,28-44,64-110` |

### Dependencia inversa hacia `scripts/`

`artifacts.py:20-26` calcula `REPO_ROOT` y agrega `REPO_ROOT/scripts` a `sys.path` para importar
`_score_common` y `_audit_common` sin duplicar las fórmulas de normalización/decaimiento/inferencia
LSTM. Esto significa que **la API depende de `scripts/` en tiempo de ejecución, no solo en
desarrollo** — si `scripts/_score_common.py` o `scripts/_audit_common.py` cambian o se mueven, la
API deja de arrancar.

---

## 9. Inconsistencias y deuda técnica encontradas (ubicación exacta)

1. **Transform duplicado por evento.** `score_isoforest()` escala el vector de features en
   `isoforest_service.py:78`, y `explicar_features()` vuelve a escalar el **mismo** `feature_dict`
   en `explainability.py:40`, sin reutilizar el resultado ya calculado. Ambas llamadas ocurren
   dentro de `_mutate()` en cada `POST /eventos` (`hybrid_service.py:134-135`), así que se repite
   en cada reintento de la transacción optimista. Sigue sin resolverse.

2. **`SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000` duplicado.** Definido de forma independiente en
   `hybrid_service.py:29` y en `coverage.py:19`. Nada verifica que se mantengan sincronizados si
   uno cambia.

3. **Sin exception handler global.** `create_scoring_app()` (`main.py:84-99`) no registra ningún
   `@app.exception_handler`, así que fallas de Redis/Postgres no capturadas explícitamente salen
   como 500 con traceback crudo en vez de una respuesta controlada.

4. **`GET /usuarios/{uid}/score` depende de `get_artifacts()` sin try/except** para construir la
   explicación (`routes.py:88`, llama `explicar_features` que necesita `artifacts.scaler_isoforest`)
   — si los artefactos no están cargados (estado que en teoría no debería ocurrir porque el
   `lifespan` aborta el arranque si falla `load_artifacts()`, pero el código no impide llamar
   `get_artifacts()` en otros escenarios hipotéticos), este endpoint fallaría con `RuntimeError`
   no capturado → 500, mientras que `GET /health` sí protege la misma llamada (`routes.py:314-330`).

5. **Getters de config sin guarda ante Redis corrupto.** `get_periodo_reentrenamiento()`
   (`config_store.py:106-110`) y `get_umbrales()` (`config_store.py:41-44`) asumen que el JSON
   guardado tiene exactamente la forma esperada; un valor corrupto en Redis (escrito por fuera de
   `set_*`, por ejemplo a mano) produce `KeyError`/`ValueError`/`AttributeError` sin capturar → 500.
   `get_email_admin()` (`config_store.py:129-133`) tiene el mismo patrón sin guarda.

6. **Postgres se degrada de forma inconsistente entre endpoints hermanos.**
   `GET /usuarios/historial` y `GET /config/auditoria` exponen `postgres_ok`
   (`schemas.py:57-60`, `151-153`); `GET /usuarios/{uid}/historial` no tiene campo equivalente y
   simplemente devuelve `[]` tanto si el uid no tiene historial como si Postgres está caído
   (`history_store.py:140-142`).

7. **Campos de `EventoIn` sin ningún consumidor dentro de `scoring/`.** `role` e `isLocalIP`
   (`schemas.py:16-17`) se aceptan y validan pero ningún módulo de `api/app/scoring/` los lee
   (confirmado por grep de `isLocalIP`/`.role` sobre todo el paquete).

8. **Dependencias sin uso confirmado en el path activo.** `aioredis`, `python-jose`, `cryptography`,
   `pydantic-settings` figuran en `api/requirements.txt` sin que ningún módulo de
   `api/app/scoring/` los importe (grep negativo). Es consistente con ser remanentes del árbol
   `legacy/`, que sí los usaba.

9. **`docker-compose.yml` inyecta variables que la API activa no lee, y omite varias que sí usa.**
   `docker_config/docker-compose.yml:12-13` define `HMAC_SECRET_KEY` y `ANONYMIZATION_SALT` — que
   solo leen los módulos de seguridad no integrados de §2, ninguno importado por `scoring/`. El
   mismo bloque **no** define `SUPABASE_DB_URL`, `SCORING_API_KEY`, `SCORING_ADMIN_KEY`,
   `SCORING_CORS_ORIGINS` ni ninguna variable `SMTP_*` (confirmado por grep sobre
   `docker-compose.yml`, cero coincidencias de `SMTP`) — el servicio `api` levantado por Docker
   Compose tal como está hoy correría sin historial en Postgres, sin autenticación, y con
   `accion_id="notificar_admin"` degradado a no-op silencioso (§5).

10. **Posible ruptura de rutas de artefactos dentro del contenedor Docker.** `artifacts.py:20`
    calcula `REPO_ROOT = Path(__file__).resolve().parents[3]`. En el host, el archivo vive en
    `<repo>/api/app/scoring/artifacts.py`, y `parents[3]` resuelve correctamente a `<repo>`. Dentro
    del contenedor, `Dockerfile.api:8` hace `COPY api/ .` sobre `WORKDIR /app`, así que el archivo
    queda en `/app/app/scoring/artifacts.py` y `parents[3]` resuelve a `/` — las rutas de
    `FEATURE_DIR`/`ISOFOREST_MODEL_DIR`/`SCORE_HIBRIDO_MODEL_DIR` (`artifacts.py:28-30`) quedarían
    apuntando a `/data/feature`, `/scripts/models`, `/models/score_hibrido`, ninguno de los cuales
    existe en la imagen. **No verificado corriendo el contenedor en este entorno** (no se levantó
    Docker); es una lectura de las rutas, no una ejecución confirmada.

11. **`save_state()` no tiene ningún llamador.** Definida en `redis_state.py:237-238`, mencionada
    solo en el docstring de módulo (`redis_state.py:8`); el único escritor real de `scoring:{uid}`
    es `update_state()` (`pipe.set(...)`, `redis_state.py:298`). Código muerto dentro de un módulo
    por lo demás activo.

12. **Columna `cierre_de_dia` de la tabla Postgres nunca se escribe explícitamente.** Está en el
    DDL (`sql/001_create_historial_scores.sql:19`, `DEFAULT TRUE`) pero el `INSERT` de
    `write_closed_day()` no la incluye en su lista de columnas (`history_store.py:42-59`) — siempre
    toma el default, columna vestigial en la práctica.

13. **`api/security/crypto.py` escribe material de clave a disco en el primer import** (`crypto.py:11-22`,
    `os.urandom()` + `open(path,"wb")`), con un comentario en el propio archivo que reconoce que no
    debería hacerlo así en un setup real. Irrelevante en la práctica porque nada lo importa, pero
    es una superficie de riesgo latente si alguien lo conecta sin revisar ese detalle.

14. **`uid=""` sin validar** (`schemas.py:11`, `EventoIn.uid` y los demás campos `uid: str` sin
    `min_length`). Ver §6 y §7 — recomendación documentada, no aplicada (cambio de contrato).

15. **`email_admin` sin vía de reset a `null`.** Una vez seteado vía `PUT /config/notificaciones`,
    no hay forma de volverlo a `null`: ni un `DELETE`, ni el mismo `PUT` (rechaza `None` con 400,
    `routes.py:271-272`). Ver §3 y §5 — recomendación documentada, no aplicada.

**Hallazgo de una versión anterior de este documento, ya resuelto:** `GET /usuarios/{uid}/score`
solía no devolver `accion_id` nunca. El handler actual sí lo incluye (`state.last_accion_id`,
`routes.py:97`) — ver §3, fila de ese endpoint.

---

## 10. Comparación contra la documentación existente

### `docs/api/arquitectura_api.md`

Documento extenso y ya bastante riguroso (se autodescribe como "relevamiento", no oficial). La
mayor parte de su descripción del pipeline de scoring, el modelo de estado en Redis y el manejo de
Postgres sigue vigente y coincide con lo verificado en esta auditoría independiente. Diferencias
concretas encontradas:

- **Números de línea desactualizados en todo el documento.** Cita, por ejemplo, `main.py:56-71` y
  `main.py:74` para `create_scoring_app()`/`app`; en el estado actual del archivo esas funciones
  están en `main.py:84-99` y `main.py:102`. Lo mismo ocurre con la mayoría de las citas a
  `routes.py`, `hybrid_service.py`, `config_store.py`, `history_store.py` y `redis_state.py`
  (desplazadas por la incorporación posterior de `POST /auth/login`, `AccionesConfig`,
  `ReentrenamientoConfig`, y más recientemente `confirmar-accion`, `DELETE /usuarios/{uid}`,
  `eventos-recientes`, `notificaciones` y `auditoria`). El contenido descrito sigue siendo correcto
  en casi todos los casos; solo el número de línea exacto quedó viejo — y ese mismo problema fue lo
  primero que se corrigió en la revisión 2026-08-08 de este documento (ver §1-§9 arriba).

- **Hallazgo #7 de ese documento ("las tres escrituras de configuración están protegidas solo por
  el tier de dashboard") está resuelto y ya no es cierto** — y ya no son tres, son cinco (§3, §6).
  El código actual (`routes.py:225,239,253,269,280`) protege las cinco con `require_admin_key`, no
  `require_api_key`. Esto fue un cambio deliberado, documentado en
  `docs/frontend/login_admin_gate_historia.md` Parte 1/3 (fechado 2026-08-01, una sesión de trabajo posterior a la
  redacción de `arquitectura_api.md`), que además agregó `POST /auth/login` para paliar la fricción
  de conseguir la key admin. `arquitectura_api.md` no fue actualizado tras ese cambio y sigue
  describiendo el estado anterior tanto en su tabla de endpoints como en su lista de hallazgos.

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

- **Hallazgo resuelto entre la versión anterior de este documento y la actual:**
  `GET /usuarios/{uid}/score` solía nunca incluir `accion_id` — ver la nota al final de §9 para el
  detalle, no repetido acá.

- **No cubierto por `arquitectura_api.md` (puede haber quedado desactualizado, no confirmado en
  esta pasada):** `arquitectura_api.md` es anterior a `DELETE /usuarios/{uid}`,
  `GET /usuarios/{uid}/eventos-recientes` (RF-09), `POST /usuarios/{uid}/confirmar-accion` (RF-11),
  `/config/notificaciones` + `notifications.py`, `/config/auditoria` (RF-17), el catálogo de 6
  `accion_id` y el fix del bug de shadowing de `api/.env` — todos cubiertos en este documento (§3,
  §4, §5, §6). No se releyó `arquitectura_api.md` completo en esta pasada para confirmar si ya
  incorporó alguno de estos puntos por su cuenta; la comparación de arriba es contra el contenido
  verificado en la pasada original del 2026-08-02.

### `docs/api/xai_y_reentrenamiento.md`

Descripción técnica del mecanismo de explicabilidad (z-score reusando `scaler_isoforest`) y de la
configuración de periodicidad de reentrenamiento. Ambos mecanismos se verificaron íntegros y
consistentes con lo que describe: `explicar_features()` (`explainability.py:35-52`) efectivamente
reutiliza `StandardScaler.transform` como z-score, y `PUT /config/reentrenamiento`
(`routes.py:253-261`) efectivamente no dispara ningún entrenamiento, solo persiste una preferencia.
No se encontró nada en este documento que contradiga el código actual. Su propia sección final
("Pendiente menor") ya reconoce una inconsistencia menor de nombres (`CONFIG_KEY_SUFFIX` vs.
`CONFIG_KEY_PREFIX`) en el otro documento, no en sí mismo.

### No verificado en este entorno

- No se levantó la API (`uvicorn`), Redis ni Postgres reales **durante esta lectura de código** —
  todo el análisis de comportamiento en tiempo de ejecución de este documento (arranque exitoso,
  respuestas HTTP reales, comportamiento dentro del contenedor Docker) es una lectura estática del
  código, no una observación empírica hecha en esta pasada. Dicho esto, varios de los hechos que
  este documento reporta como vigentes (los 21 tiers de auth, el mapeo `nivel→accion_id` de la
  demo, el fix del shadowing de `.env`) **sí fueron verificados en vivo contra la API real** en una
  sesión de trabajo separada (`docs/general/sesiones_8.md`), citada pero no reproducida acá.
- No se ejecutó `scripts/run_regression_test.py` ni `scripts/ensayo_demo_pep.py` en esta pasada
  (`sesiones_8.md §2` sí corrió una demo E2E en dry-run con el mapeo de acciones nuevo, pero es un
  guion distinto).
- No se confirmó en runtime si `load_artifacts()` efectivamente carga sin error con los binarios
  presentes en este checkout — solo se confirmó su presencia en el filesystem.
- No se auditó `legacy/app/` en profundidad (fuera del alcance pedido); solo se usó para confirmar
  que `api/app/main.py` ya no existe en su ubicación original.
- No se confirmó en runtime si el dashboard efectivamente funciona hoy contra un backend con las
  cinco escrituras en tier admin (solo se verificó por lectura de código de frontend y de los
  documento de sesión `docs/frontend/login_admin_gate_historia.md` (Partes 1/3 y 3/3) y
  `docs/general/sesiones_8.md §2`).
- No se confirmó si `frontend/` ya tiene UI para `/config/notificaciones`, `/config/auditoria`,
  `eventos-recientes` o `confirmar-accion` — este documento cubre solo `api/app/scoring/`, el lado
  del dashboard queda fuera de su alcance.

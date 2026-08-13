# Relevamiento de clases para diagramas UML (clases y objetos) — agent/ + api/

Fecha: 2026-08-12. Motivo: entrega del 50% del PFI (2026-08-18), necesidad de diagramas UML
de clases y de objetos que documenten la arquitectura ya implementada (PEP en `agent/`, PDP en
`api/app/scoring/`). Tarea de solo lectura — ningún archivo de código fue modificado para
producir este relevamiento.

Alcance: `agent/` completo (`config.py`, `collectors.py`, `enforcement.py`, `api_client.py`,
`main.py`) y `api/app/scoring/` completo (`schemas.py`, `redis_state.py`,
`isoforest_service.py`, `lstm_service.py`, `hybrid_service.py`, `history_store.py`,
`config_store.py`, `notifications.py`, `coverage.py`, `features.py`, `explainability.py`,
`artifacts.py`, `routes.py`, `auth.py`). Frontend explícitamente excluido.

**Hallazgo que condiciona el diagrama**: `api/` no tiene clases de servicio reales — los
"servicios" (`hybrid_service.py`, `isoforest_service.py`, `lstm_service.py`, `redis_state.py`,
`history_store.py`, `config_store.py`, `notifications.py`, `coverage.py`) son módulos de
funciones sueltas, y `nivel_sugerido`/`accion_id` son constantes `tuple`/`dict`
(`config_store.py:38,75-88`), no `Enum`. Por decisión del autor, en el diagrama de clases estos
módulos se representan como clases lógicas `«module»` (con sus funciones públicas más
relevantes como operaciones) y `Nivel`/`AccionId` como `«enumeration»` conceptuales — ambos
casos marcados explícitamente como modelado UML, no como clases Python reales. `agent/main.py`
recibe el mismo tratamiento (`«module» AgentMain`), por ser también composición raíz sin
clase propia.

---

## 1. Tabla de clases relevadas

### 1.1 Agente (`agent/`)

#### `AgentConfig` — `agent/config.py:83`
`@dataclass(frozen=True)`, inmutable, sin herencia.

| Atributo | Tipo | Vis. |
|---|---|---|
| uid | str | + |
| country | str | + |
| api_url | str | + |
| api_key | str \| None | + |
| watch_dirs | tuple[Path, ...] | + |
| protected_path | Path | + |
| acl_backup_path | Path | + |
| suspended_state_path | Path | + |
| process_markers | tuple[str, ...] | + |
| app_markers | tuple[str, ...] | + |
| country_override_file | Path | + |
| is_local_ip_override_file | Path | + |
| poll_interval_sec | float | + |
| debounce_sec | float | + |
| max_events_per_minute | int | + |
| network_scope | str | + |
| dry_run_enforcement | bool | + |
| hora_simulada | int \| None | + |
| auto_create_dirs | bool | + |

| Método | Descripción |
|---|---|
| `validate() -> None` | Valida invariantes (uid no vacío, hora_simulada 0-23, network_scope válido, protected_path dentro de DEMO_ROOT, watch_dirs no vacío); crea directorios si `auto_create_dirs`. Lanza `ValueError`. |

**Relaciones**: asociación con `AgentMain` (`«module»`), `Enforcer`/`EnforcementPolicy`,
`FileSystemCollector`, `AppAccessCollector`, `NetworkCollector`, `ScoringClient` — todos la
reciben como parámetro de construcción; ninguno la posee (`AgentConfig` es un objeto de valor
compartido, no compuesto por nadie).

#### `Signal` — `agent/collectors.py:66`
`@dataclass(frozen=True)`. Sin herencia. "Señal local ya traducida al vocabulario del motor".

| Atributo | Tipo | Vis. |
|---|---|---|
| event_type | str | + |
| params | dict[str, str] | + |
| dedup_key | str | + |

Sin métodos propios más allá de los generados por `@dataclass`.

**Relaciones**: asociación (uso como parámetro, no posesión) desde `Debouncer.allow()`,
`EventFactory.build()`, `AgentMain.handle_signal()`. Producida (composición transitoria) por
`FileSystemCollector`, `ProcessCollector`, `AppAccessCollector`, `NetworkCollector`.

#### `_FileState` — `agent/collectors.py:106` (privada)
`@dataclass(frozen=True)`. Usada únicamente por `FileSystemCollector`.

| Atributo | Tipo | Vis. |
|---|---|---|
| size | int | + |
| mtime_ns | int | + |

**Relaciones**: composición — `FileSystemCollector` crea y posee sus instancias en `_known:
dict[str, _FileState]`.

#### `Debouncer` — `agent/collectors.py:74`
Sin herencia. Deduplica/limita tasa de `Signal`.

| Atributo | Tipo | Vis. |
|---|---|---|
| _window_sec | float | # |
| _max_per_minute | int | # |
| _last_seen | dict[str, float] | # |
| _recent | list[float] | # |

| Método | Descripción |
|---|---|
| `__init__(window_sec: float, max_events_per_minute: int)` | Constructor. |
| `allow(signal: Signal) -> bool` | `False` si `dedup_key` visto dentro de la ventana o si se superó el máximo por minuto; si no, registra y devuelve `True`. |

**Relaciones**: dependencia de `Signal` (parámetro de `allow()`, no lo posee). Instanciado y
poseído (composición) por `AgentMain`.

#### `FileSystemCollector` — `agent/collectors.py:111`
Sin herencia. No existe una interfaz/ABC común de "Collector" en el código — el contrato
`poll() -> list[Signal]` es compartido de forma informal (duck typing) por los 4 collectors.

| Atributo | Tipo | Vis. |
|---|---|---|
| _watch_dir | Path | # |
| _inaccesible | bool | # |
| _known | dict[str, _FileState] | # |

| Método | Descripción |
|---|---|
| `__init__(watch_dir: Path)` | Constructor, toma snapshot inicial. |
| `poll() -> list[Signal]` | Diffea snapshot del directorio vigilado, empareja altas/bajas de igual tamaño como renombres, devuelve `Signal` (`FILE_CREATED`/`FILE_DELETED`/`FILE_WRITTEN`/`FILE_RENAMED`). Loguea y devuelve `[]` ante `PermissionError`/`OSError`. |

**Relaciones**: composición de `_FileState`; produce (composición transitoria) `Signal`;
poseído (composición, uno por `watch_dir`) por `AgentMain`.

#### `ProcessCollector` — `agent/collectors.py:193`
Sin herencia.

| Atributo | Tipo | Vis. |
|---|---|---|
| _known | dict[int, str] | # |

| Método | Descripción |
|---|---|
| `__init__()` | Toma snapshot inicial vía `psutil.process_iter()`. |
| `poll() -> list[Signal]` | Diffea PIDs conocidos vs. actuales; emite `PROCESS_STARTED`/`PROCESS_ENDED`. |

**Relaciones**: asociación externa con `psutil` (no es clase del proyecto). Poseído
(composición) por `AgentMain`.

#### `AppAccessCollector` — `agent/collectors.py:234`
Sin herencia. Vigila allowlist fija de ejecutables asociados a exfiltración
(`AgentConfig.app_markers`).

| Atributo | Tipo | Vis. |
|---|---|---|
| _markers | tuple[str, ...] | # |
| _known | dict[int, str] | # |

| Método | Descripción |
|---|---|
| `__init__(app_markers: tuple[str, ...])` | Constructor. |
| `poll() -> list[Signal]` | Mismo patrón que `ProcessCollector` pero acotado a `_markers`; `params={"process":name,"categoria":"app_vigilada"}`. |

**Relaciones**: dependencia de `AgentConfig.app_markers` (parámetro de construcción). Poseído
(composición) por `AgentMain`.

#### `NetworkCollector` — `agent/collectors.py:291`
Sin herencia.

| Atributo | Tipo | Vis. |
|---|---|---|
| _markers | tuple[str, ...] | # |
| _scope | str | # |
| _own_user | str | # |
| _own_pid | int | # |
| _known | set[tuple[int, str, int]] | # |

| Método | Descripción |
|---|---|
| `__init__(process_markers: tuple[str, ...], scope: str = "marked")` | Constructor. |
| `poll() -> list[Signal]` | Diffea conexiones salientes establecidas; emite `NETWORK_CONNECTION` para tuplas (pid, ip, puerto) nuevas. Captura `psutil.Error`/`OSError`. |

**Relaciones**: asociación externa con `psutil`. Poseído (composición) por `AgentMain`.

#### `EventFactory` — `agent/collectors.py:375`
Sin herencia. Construye el payload de `POST /eventos` a partir de un `Signal`.

| Atributo | Tipo | Vis. |
|---|---|---|
| _uid | str | # |
| _country_provider | Callable[[], str] | # |
| _time_provider | Callable[[], datetime] | # |
| _is_local_ip_provider | Callable[[], bool] | # |
| _ids | itertools.count | # |

| Método | Descripción |
|---|---|
| `__init__(uid, country_provider, time_provider=None, is_local_ip_provider=None)` | Constructor con inyección de proveedores. |
| `build(signal: Signal) -> dict` | Construye el dict de evento (ver §2) usando los proveedores inyectados. |

**Relaciones**: asociación con `Signal` (parámetro, no lo posee). Poseído (composición) por
`AgentMain`.

#### `EnforcementPolicy` — `agent/enforcement.py:74`
`@dataclass(frozen=True)`. Objeto de valor/config puro.

| Atributo | Tipo | Vis. |
|---|---|---|
| process_markers | tuple[str, ...] | + |
| protected_path | Path | + |
| acl_backup_path | Path | + |
| suspended_state_path | Path | + |

**Relaciones**: agregación con `Enforcer` — construida por `AgentMain.build_enforcer()` y
pasada al constructor de `Enforcer`, que la referencia pero no la crea internamente.

#### `Enforcer` — `agent/enforcement.py:98`
Sin herencia. "Aplica y revierte acciones locales. Idempotente."

| Atributo | Tipo | Vis. |
|---|---|---|
| _policy | EnforcementPolicy | # |
| _dry_run | bool | # |
| _path_denied | bool | # |
| _deny_abandonado | bool | # |

| Método | Descripción |
|---|---|
| `dry_run` (property) | Devuelve `_dry_run`. |
| `apply(nivel: str \| None, accion_id: str \| None = None) -> list[str]` | Despacha por `accion_id` si viene, si no por `nivel`; devuelve log de acciones aplicadas. |
| `revert() -> list[str]` | Restaura ACL de la carpeta protegida vía `icacls /remove:d`. |
| `resume_suspended_processes() -> list[str]` | Reanuda procesos suspendidos persistidos en `suspended_state_path`. |

**Relaciones**: agregación con `EnforcementPolicy` (ver arriba); dependencia conceptual de
`AccionId`/`Nivel` (valida `accion_id`/`nivel` contra esos catálogos); asociación externa con
`psutil`/`subprocess`/`icacls`. Poseído (composición) por `AgentMain`.

#### `ScoringClient` — `agent/api_client.py:14`
`@dataclass`. Sin herencia. Cliente HTTP, usable como context manager.

| Atributo | Tipo | Vis. |
|---|---|---|
| api_url | str | + |
| api_key | str \| None | + |
| timeout_sec | float (default 30.0) | + |
| _session | requests.Session | # |

| Método | Descripción |
|---|---|
| `__post_init__()` | Normaliza `api_url`, setea header `X-API-Key` si hay `api_key`. |
| `__enter__() -> ScoringClient` / `__exit__(...)` | Soporte de `with`. |
| `close() -> None` | Cierra la sesión HTTP. |
| `post_event(event: dict) -> dict` | `POST {api_url}/eventos`, devuelve veredicto JSON (equivalente a `EventoScoreOut`). |
| `reset_uid(uid: str) -> dict` | `POST {api_url}/usuarios/{uid}/reset`. |
| `confirmar_accion(uid, accion_id, estado, detalle, timestamp) -> dict` | `POST {api_url}/usuarios/{uid}/confirmar-accion`. |

**Relaciones**: composición de `requests.Session` (creada internamente vía
`field(default_factory=requests.Session)`). Asociación con `EventoIn`/`EventoScoreOut` de la
API (envía/recibe esas estructuras vía HTTP, sin dependencia de código). Poseído (composición,
como context manager) por `AgentMain`.

#### `«module» AgentMain` — `agent/main.py`
No define clases; es la raíz de composición del agente. Se modela como módulo lógico.

| Operación relevante | Descripción |
|---|---|
| `build_enforcer(cfg) -> Enforcer` | Instancia `EnforcementPolicy` y luego `Enforcer`. |
| `handle_signal(signal, factory, client, enforcer) -> None` | Pipeline: `factory.build(signal)` → `client.post_event(event)` → `enforcer.apply(nivel, accion_id)`. |
| `run(cfg: AgentConfig) -> int` | Instancia y orquesta un `FileSystemCollector` por `watch_dir`, `ProcessCollector`, `AppAccessCollector`, `NetworkCollector`, `Debouncer`, `EventFactory`, `Enforcer` (vía `build_enforcer`), `ScoringClient` (como context manager). Bucle de polling principal. |

**Relaciones**: composición de todos los collectors, `Debouncer`, `EventFactory`, `Enforcer`,
`ScoringClient`; dependencia de `AgentConfig` (recibido como parámetro, no poseído
persistentemente).

---

### 1.2 API (`api/app/scoring/`)

#### Pydantic (`schemas.py`) — núcleo de scoring/config (incluidas en el diagrama de clases)

Todas heredan de `pydantic.BaseModel` (herencia real).

| Clase | Línea | Atributos |
|---|---|---|
| `EventoIn` | 8 | id:int; time:str; uid:str; uidType:str; type:str; params:dict={}; location:dict\|None; role:str\|None; isLocalIP:bool\|None |
| `FeatureContribucion` (schema) | 20 | feature:str; z_score:float; direccion:str |
| `EventoScoreOut` | 27 | uid:str; risk_score_hibrido:float\|None; nivel_sugerido:str\|None; cobertura:str; accion_sugerida:str; accion_id:str\|None=None; explicacion:list[FeatureContribucion]\|None=None |
| `UsuarioResumen` | 37 | uid:str; risk_score_hibrido:float\|None; nivel_sugerido:str\|None; cobertura:str; accion_sugerida:str\|None; ultima_actividad:str\|None |
| `UsuariosListOut` | 46 | items:list[UsuarioResumen]; total:int; limit:int; offset:int |
| `UsuarioHistorialItem` | 53 | uid:str |
| `UsuariosHistorialOut` | 57 | items:list[UsuarioHistorialItem]; total:int; postgres_ok:bool |
| `HistorialScoreItem` | 63 | fecha:str; risk_score_hibrido:float\|None; nivel_sugerido:str\|None; cobertura:str; accion_sugerida:str |
| `HistorialScoresOut` | 71 | uid:str; items:list[HistorialScoreItem] |
| `EventoRecienteItem` | 76 | timestamp:str; tipo:str; risk_score_hibrido:float\|None; nivel_sugerido:str\|None; accion_id:str\|None; detalle:str\|None=None |
| `EventosRecientesOut` | 92 | uid:str; items:list[EventoRecienteItem] |
| `UmbralesConfig` | 97 | bajo/medio/alto/critico: tuple[float,float]. Método `as_dict() -> dict[str, tuple[float,float]]` (línea 103). |
| `AccionesConfig` | 107 | bajo/medio/alto/critico: str (cada uno un `accion_id`). Método `as_dict() -> dict[str,str]` (línea 113). |
| `ReentrenamientoConfig` | 117 | periodo_dias:int; reentrenamiento_automatico:bool=False; nota:str |
| `EventosConfig` | 127 | limite:int |
| `NotificacionesConfig` | 134 | emails_admin:list[str]=[]; notif_niveles:dict[str,bool]={bajo:False,medio:True,alto:False,critico:False} |
| `ConfirmarAccionIn` | 187 | accion_id:str; estado:str; detalle:list[str]; timestamp:str |
| `ConfirmarAccionOut` | 199 | uid:str; accion_id:str; estado:str; registrado:bool |

**Relaciones comunes**: herencia (`--|>`) de `BaseModel` (externa, pydantic). Composición de
`EventoScoreOut`→`FeatureContribucion` (schema) vía `explicacion` (0..*); composición de las
4 clases `*ListOut`/`*HistorialOut`/`*RecientesOut` sobre su `items` respectivo (1 a 0..*).
`EventoScoreOut.nivel_sugerido`/`UsuarioResumen.nivel_sugerido`/`HistorialScoreItem.nivel_sugerido`/
`EventoRecienteItem.nivel_sugerido`: asociación conceptual con `«enumeration» Nivel`.
`EventoScoreOut.accion_id`/`EventoRecienteItem.accion_id`/`AccionesConfig.*`/
`ConfirmarAccionIn.accion_id`: asociación conceptual con `«enumeration» AccionId`.

#### Pydantic (`schemas.py`) — periféricas a scoring (en tabla, **fuera del diagrama de clases**)

| Clase | Línea | Atributos | Motivo de exclusión del diagrama |
|---|---|---|---|
| `LoginIn` | 206 | username:str; password:str | Autenticación, no scoring |
| `LoginOut` | 211 | role:str; api_key:str\|None | Autenticación, no scoring |
| `AuditoriaEntryIn` | 148 | form:str; before:dict\|None; after:dict; actor:str\|None | Auditoría de config, no scoring |
| `AuditoriaEntryOut` | 159 | form:str; actor:str\|None; before:dict\|None; after:dict; timestamp:str | Auditoría de config, no scoring |
| `AuditoriaListOut` | 167 | items:list[AuditoriaEntryOut]; postgres_ok:bool | Auditoría de config, no scoring |
| `HealthStatus` | 172 | status:str; artefactos_cargados:bool; redis_ok:bool; redis_modo:str; postgres_configurado:bool; postgres_ok:bool; detalle:dict[str,bool] | Observabilidad, no scoring |
| `ResetOut` | 182 | uid:str; reset:bool | DTO trivial de confirmación |

#### Dataclasses de estado (`redis_state.py`) — serializadas juntas a `scoring:{uid}`

| Clase | Línea | Atributos |
|---|---|---|
| `ContinuityState` | 119 | last_time:str\|None; last_country:str\|None; last_type:str\|None |
| `LstmState` | 127 | buffer:list[list[float]]=[]; chunks_completed:int=0; error_sum:float=0.0 |
| `IsoDayState` | 134 | date:str\|None; n_events:int=0; distinct_types:list[str]=[]; distinct_countries:list[str]=[]; n_file_events:int=0; n_login_events:int=0; sum_hours:float=0.0; n_off_hours:int=0; type_counts:dict[str,int]={} |
| `HybridAnchorState` | 147 | date:str\|None; score:float\|None (último score decayed del último día **cerrado**) |
| `UserScoringState` | 155 | continuity:ContinuityState; lstm:LstmState; iso_day:IsoDayState; hybrid_anchor:HybridAnchorState; total_events:int; last_day_score:float\|None; last_risk_score_hibrido:float\|None; last_nivel_sugerido:str\|None; last_cobertura:str\|None; last_accion_sugerida:str\|None; last_accion_id:str\|None; last_confirmacion_accion_id:str\|None; last_confirmacion_estado:str\|None; last_confirmacion_timestamp:str\|None; last_confirmacion_detalle:list[str]=[] |

**Relaciones**: `UserScoringState` **compone** (1 a 1, crea y posee) `ContinuityState`,
`LstmState`, `IsoDayState`, `HybridAnchorState` — es el objeto serializado entero
(`dataclasses.asdict`) a la clave Redis `scoring:{uid}`. `UserScoringState.last_nivel_sugerido`
→ asociación conceptual con `Nivel`; `last_accion_id`/`last_confirmacion_accion_id` →
asociación conceptual con `AccionId`.

#### Dataclasses de resultado

| Clase | Archivo:línea | Atributos |
|---|---|---|
| `IsoForestResult` | isoforest_service.py:69 | decision_function_raw:float; is_anomaly:bool; risk_score_iso:float |
| `LstmChunkResult` | lstm_service.py:23 | completed:bool; reconstruction_error:float\|None=None |
| `LstmUserRisk` | lstm_service.py:63 | lstm_risk_user:float\|None; is_anomaly_lstm_user:bool |
| `FeatureContribucion` (dataclass) | explainability.py:28 | feature:str; z_score:float; direccion:str — **distinta** de la Pydantic homónima en `schemas.py:20`; se convierte a esta última vía `dataclasses.asdict()` antes de responder. |
| `LstmEventFeatures` | features.py:42 | type_encoded:int\|None; hour_sin/hour_cos/dow_sin/dow_cos:float; time_delta_sec:float; country_changed:int; type_changed:int. Método `as_vector() -> list[float]` (línea 52). |
| `DailyAggregateAccumulator` | features.py:101 | date:str; n_events:int=0; distinct_types:set[str]; distinct_countries:set[str]; n_file_events:int=0; n_login_events:int=0; sum_hours:float=0.0; n_off_hours:int=0; type_counts:dict[str,int]={}. Métodos: `add_event(event:dict)->None` (116), `type_entropy()->float` (133), `as_feature_dict()->dict[str,float]` (144). |
| `Artifacts` | artifacts.py:47 | isolation_forest:object; scaler_isoforest:object; lstm_autoencoder:object; lstm_get_target:Callable; scaler_lstm:object; type_encoding:dict[str,int]; lstm_threshold:float; config:dict; iso_train_reference:ndarray; lstm_user_mean_error_train_reference:ndarray. Sin métodos; singleton cargado en el `lifespan` de FastAPI. |

**Relaciones**: `IsoForestService`, `LstmService`, `explainability` (módulo), `HybridService`
tienen **asociación** con estas dataclasses (las producen/consumen como parámetros/retornos,
no las poseen). `Artifacts` tiene asociación (no composición) con toda función de scoring que
lo recibe como parámetro — su dueño real es el singleton a nivel de módulo, no una clase.

#### Clases hand-written reales (`redis_state.py`)

| Clase | Línea | Atributos | Métodos públicos |
|---|---|---|---|
| `_InMemoryRedis` | 24 | _store:dict[str,str]; _lists:dict[str,list[str]] | `get`, `set`, `delete`, `ping()->bool`, `lpush`, `ltrim`, `lrange`, `scan_iter(match=None)`, `pipeline(transaction=True)->_InMemoryPipeline` |
| `_InMemoryPipeline` | 67 | _store:dict[str,str] (referencia compartida); _pending:tuple[str,str]\|None | `watch(key)`, `get(key)`, `multi()`, `set(key,value)`, `execute()->list`, `reset()` |

**Relaciones**: `_InMemoryRedis` **compone** `_InMemoryPipeline` (crea una nueva instancia por
cada llamada a `pipeline()`). Ambas son stand-in de `redis.Redis`/pipeline real, activado por
`SCORING_FAKE_REDIS=1`; sin interfaz compartida explícita con el cliente real (duck typing).

#### Módulos-como-clase `«module»` (funciones sueltas, tratadas como clase lógica por decisión de diseño)

| «module» | Archivo | Operaciones relevantes |
|---|---|---|
| `HybridService` | hybrid_service.py | `process_event(uid, event, artifacts) -> dict` — orquestador real: combina IsoForest+LSTM, aplica decay/regla de piso, decide nivel/acción, notifica, persiste. |
| `IsoForestService` | isoforest_service.py | `update_daily_aggregate(...)`, `feature_dict_desde(...)`, `score_isoforest(...) -> IsoForestResult` |
| `LstmService` | lstm_service.py | `update_lstm_buffer(...)`, `compute_lstm_user_risk(...) -> LstmUserRisk` |
| `RedisState` | redis_state.py | `load_state(uid)`, `save_state(uid, state)`, `update_state(uid, mutator)`, `reset_state(uid)`, `push_recent_event(...)`, `list_recent_events(uid)`, `list_uids()`, `get_redis_client()` |
| `HistoryStore` | history_store.py | `write_closed_day(...)`, `get_historial(uid)`, `list_historial_uids()`, `write_audit_entry(...)`, `list_audit_entries()` |
| `ConfigStore` | config_store.py | `get_umbrales()`/`set_umbrales(...)`, `get_acciones()`/`set_acciones(...)`, `get_notif_niveles()`/`set_notif_niveles(...)`, `get_emails_admin()`/`set_emails_admin(...)` |
| `Notifications` | notifications.py | `notificar_admin_si_corresponde(uid, ...)` — email best-effort vía SMTP, con cooldown y narrativa (Gemini o fallback mecánico). |
| `Routes` | routes.py | `post_evento(...)`, `get_score(uid)`, `confirmar_accion(uid, ...)`, `list_usuarios(...)`, endpoints `GET/PUT /config/*` — punto de entrada HTTP (`fastapi.APIRouter`). |

**Relaciones** (dependencia, `..>`, ya que son módulos sin ciclo de vida propio):
`Routes` → `HybridService`, `RedisState`, `HistoryStore`, `ConfigStore`; `Routes` → `EventoIn`
(consume), `EventoScoreOut`/`UsuarioResumen`/etc. (produce). `HybridService` → `IsoForestService`,
`LstmService`, `RedisState`, `HistoryStore`, `ConfigStore`, `Notifications`, `Artifacts`
(asociación), `UserScoringState` (asociación, lee/muta vía `RedisState`). `ConfigStore` →
`Nivel`, `AccionId` (valida contra esos catálogos). Módulos auxiliares `coverage.py`
(`determine_coverage()`), `features.py`, `explainability.py`, `auth.py` no se modelan como cajas
completas en el diagrama (se documentan aquí, dependencia liviana desde `HybridService`) para no
saturarlo.

#### `«enumeration»` conceptuales

| Enumeración | Valores | Fuente real en código |
|---|---|---|
| `Nivel` | bajo, medio, alto, critico | `NIVEL_ORDEN` — lista duplicada en `config_store.py:38` y `scripts/_score_common.py:28` (no compartida/importada entre sí) |
| `AccionId` | alertar, terminar_procesos, denegar_carpeta, terminar_y_denegar, suspender_proceso, notificar_admin | `ACCIONES_VALIDAS` — tupla en `config_store.py:75-82` |

Marcadas explícitamente como modelado conceptual: en el código **no son `Enum` de Python**,
son constantes `list`/`tuple` usadas para validación. Se incluyen como `«enumeration»` porque
mejora la legibilidad de las asociaciones (ej. `EventoScoreOut.nivel_sugerido: Nivel`) y es
notación UML estándar para dominios de valores cerrados — no implica que exista una clase Enum
real.

---

## 2. Diagrama de clases (PlantUML)

```plantuml
@startuml relevamiento_clases_uml
skinparam classAttributeIconSize 0
skinparam packageStyle rectangle
hide empty members

package "agent" {

  class AgentConfig <<dataclass, frozen>> {
    +uid: str
    +country: str
    +api_url: str
    +api_key: str
    +watch_dirs: tuple
    +protected_path: Path
    +acl_backup_path: Path
    +suspended_state_path: Path
    +process_markers: tuple
    +app_markers: tuple
    +poll_interval_sec: float
    +debounce_sec: float
    +max_events_per_minute: int
    +network_scope: str
    +dry_run_enforcement: bool
    +hora_simulada: int
    +auto_create_dirs: bool
    +validate(): None
  }

  class Signal <<dataclass, frozen>> {
    +event_type: str
    +params: dict
    +dedup_key: str
  }

  class "_FileState" as FileState <<dataclass, frozen>> {
    +size: int
    +mtime_ns: int
  }

  class Debouncer {
    -_window_sec: float
    -_max_per_minute: int
    -_last_seen: dict
    -_recent: list
    +allow(signal: Signal): bool
  }

  class FileSystemCollector {
    -_watch_dir: Path
    -_inaccesible: bool
    -_known: dict
    +poll(): list<Signal>
  }

  class ProcessCollector {
    -_known: dict
    +poll(): list<Signal>
  }

  class AppAccessCollector {
    -_markers: tuple
    -_known: dict
    +poll(): list<Signal>
  }

  class NetworkCollector {
    -_markers: tuple
    -_scope: str
    -_own_user: str
    -_own_pid: int
    -_known: set
    +poll(): list<Signal>
  }

  note top of NetworkCollector
    FileSystemCollector, ProcessCollector,
    AppAccessCollector y NetworkCollector comparten
    informalmente el contrato poll()->list<Signal>
    (duck typing). No existe ABC/Protocol en el
    código -- no se modela como herencia.
  end note

  class EventFactory {
    -_uid: str
    -_country_provider: Callable
    -_time_provider: Callable
    -_is_local_ip_provider: Callable
    -_ids: count
    +build(signal: Signal): dict
  }

  class EnforcementPolicy <<dataclass, frozen>> {
    +process_markers: tuple
    +protected_path: Path
    +acl_backup_path: Path
    +suspended_state_path: Path
  }

  class Enforcer {
    -_policy: EnforcementPolicy
    -_dry_run: bool
    -_path_denied: bool
    -_deny_abandonado: bool
    +dry_run: bool
    +apply(nivel: str, accion_id: str): list<str>
    +revert(): list<str>
    +resume_suspended_processes(): list<str>
  }

  class ScoringClient <<dataclass>> {
    +api_url: str
    +api_key: str
    +timeout_sec: float
    -_session: Session
    +post_event(event: dict): dict
    +reset_uid(uid: str): dict
    +confirmar_accion(uid, accion_id, estado, detalle, timestamp): dict
  }

  class AgentMain <<module>> {
    +build_enforcer(cfg: AgentConfig): Enforcer
    +handle_signal(signal, factory, client, enforcer): None
    +run(cfg: AgentConfig): int
  }

  AgentMain *-- "1..*" FileSystemCollector
  AgentMain *-- "1" ProcessCollector
  AgentMain *-- "1" AppAccessCollector
  AgentMain *-- "1" NetworkCollector
  AgentMain *-- "1" Debouncer
  AgentMain *-- "1" EventFactory
  AgentMain *-- "1" Enforcer
  AgentMain *-- "1" ScoringClient
  AgentMain ..> AgentConfig : usa

  FileSystemCollector *-- "0..*" FileState
  Debouncer ..> Signal : usa
  EventFactory ..> Signal : usa
  Enforcer o-- "1" EnforcementPolicy
  ScoringClient *-- "1" "requests.Session" as ReqSession
}

package "api.scoring" {

  abstract class BaseModel <<pydantic (externa)>>

  class EventoIn {
    +id: int
    +time: str
    +uid: str
    +uidType: str
    +type: str
    +params: dict
    +location: dict
    +role: str
    +isLocalIP: bool
  }
  class FeatureContribucionSchema as "FeatureContribucion (schema)" {
    +feature: str
    +z_score: float
    +direccion: str
  }
  class EventoScoreOut {
    +uid: str
    +risk_score_hibrido: float
    +nivel_sugerido: str
    +cobertura: str
    +accion_sugerida: str
    +accion_id: str
    +explicacion: list<FeatureContribucion>
  }
  class UsuarioResumen {
    +uid: str
    +risk_score_hibrido: float
    +nivel_sugerido: str
    +cobertura: str
    +accion_sugerida: str
    +ultima_actividad: str
  }
  class UsuariosListOut {
    +items: list<UsuarioResumen>
    +total: int
    +limit: int
    +offset: int
  }
  class HistorialScoreItem {
    +fecha: str
    +risk_score_hibrido: float
    +nivel_sugerido: str
    +cobertura: str
    +accion_sugerida: str
  }
  class HistorialScoresOut {
    +uid: str
    +items: list<HistorialScoreItem>
  }
  class EventoRecienteItem {
    +timestamp: str
    +tipo: str
    +risk_score_hibrido: float
    +nivel_sugerido: str
    +accion_id: str
    +detalle: str
  }
  class EventosRecientesOut {
    +uid: str
    +items: list<EventoRecienteItem>
  }
  class UmbralesConfig {
    +bajo: tuple
    +medio: tuple
    +alto: tuple
    +critico: tuple
    +as_dict(): dict
  }
  class AccionesConfig {
    +bajo: str
    +medio: str
    +alto: str
    +critico: str
    +as_dict(): dict
  }
  class ReentrenamientoConfig {
    +periodo_dias: int
    +reentrenamiento_automatico: bool
    +nota: str
  }
  class EventosConfig {
    +limite: int
  }
  class NotificacionesConfig {
    +emails_admin: list<str>
    +notif_niveles: dict
  }
  class ConfirmarAccionIn {
    +accion_id: str
    +estado: str
    +detalle: list<str>
    +timestamp: str
  }
  class ConfirmarAccionOut {
    +uid: str
    +accion_id: str
    +estado: str
    +registrado: bool
  }

  BaseModel <|-- EventoIn
  BaseModel <|-- FeatureContribucionSchema
  BaseModel <|-- EventoScoreOut
  BaseModel <|-- UsuarioResumen
  BaseModel <|-- UsuariosListOut
  BaseModel <|-- HistorialScoreItem
  BaseModel <|-- HistorialScoresOut
  BaseModel <|-- EventoRecienteItem
  BaseModel <|-- EventosRecientesOut
  BaseModel <|-- UmbralesConfig
  BaseModel <|-- AccionesConfig
  BaseModel <|-- ReentrenamientoConfig
  BaseModel <|-- EventosConfig
  BaseModel <|-- NotificacionesConfig
  BaseModel <|-- ConfirmarAccionIn
  BaseModel <|-- ConfirmarAccionOut

  EventoScoreOut *-- "0..*" FeatureContribucionSchema : explicacion
  UsuariosListOut *-- "0..*" UsuarioResumen : items
  HistorialScoresOut *-- "0..*" HistorialScoreItem : items
  EventosRecientesOut *-- "0..*" EventoRecienteItem : items

  enum Nivel <<enumeration (conceptual)>> {
    bajo
    medio
    alto
    critico
  }
  enum AccionId <<enumeration (conceptual)>> {
    alertar
    terminar_procesos
    denegar_carpeta
    terminar_y_denegar
    suspender_proceso
    notificar_admin
  }

  EventoScoreOut --> Nivel : nivel_sugerido
  EventoScoreOut --> AccionId : accion_id
  UsuarioResumen --> Nivel : nivel_sugerido
  HistorialScoreItem --> Nivel : nivel_sugerido
  EventoRecienteItem --> Nivel : nivel_sugerido
  EventoRecienteItem --> AccionId : accion_id
  AccionesConfig --> AccionId : bajo/medio/alto/critico
  ConfirmarAccionIn --> AccionId : accion_id

  class ContinuityState <<dataclass>> {
    +last_time: str
    +last_country: str
    +last_type: str
  }
  class LstmState <<dataclass>> {
    +buffer: list
    +chunks_completed: int
    +error_sum: float
  }
  class IsoDayState <<dataclass>> {
    +date: str
    +n_events: int
    +distinct_types: list
    +distinct_countries: list
    +n_file_events: int
    +n_login_events: int
    +sum_hours: float
    +n_off_hours: int
    +type_counts: dict
  }
  class HybridAnchorState <<dataclass>> {
    +date: str
    +score: float
  }
  class UserScoringState <<dataclass>> {
    +total_events: int
    +last_day_score: float
    +last_risk_score_hibrido: float
    +last_nivel_sugerido: str
    +last_cobertura: str
    +last_accion_sugerida: str
    +last_accion_id: str
    +last_confirmacion_accion_id: str
    +last_confirmacion_estado: str
    +last_confirmacion_timestamp: str
    +last_confirmacion_detalle: list
  }

  UserScoringState *-- "1" ContinuityState : continuity
  UserScoringState *-- "1" LstmState : lstm
  UserScoringState *-- "1" IsoDayState : iso_day
  UserScoringState *-- "1" HybridAnchorState : hybrid_anchor
  UserScoringState --> Nivel : last_nivel_sugerido
  UserScoringState --> AccionId : last_accion_id

  class IsoForestResult <<dataclass>> {
    +decision_function_raw: float
    +is_anomaly: bool
    +risk_score_iso: float
  }
  class LstmChunkResult <<dataclass>> {
    +completed: bool
    +reconstruction_error: float
  }
  class LstmUserRisk <<dataclass>> {
    +lstm_risk_user: float
    +is_anomaly_lstm_user: bool
  }
  class FeatureContribucionDC as "FeatureContribucion (dataclass)" <<dataclass>> {
    +feature: str
    +z_score: float
    +direccion: str
  }
  class Artifacts <<dataclass, singleton>> {
    +isolation_forest: object
    +scaler_isoforest: object
    +lstm_autoencoder: object
    +scaler_lstm: object
    +type_encoding: dict
    +lstm_threshold: float
    +config: dict
  }

  class "_InMemoryRedis" as InMemoryRedis {
    -_store: dict
    -_lists: dict
    +get(key)
    +set(key, value)
    +ping(): bool
    +pipeline(transaction): "_InMemoryPipeline"
  }
  class "_InMemoryPipeline" as InMemoryPipeline {
    -_store: dict
    -_pending: tuple
    +watch(key)
    +multi()
    +execute(): list
  }
  InMemoryRedis *-- "0..*" InMemoryPipeline : crea por pipeline()

  class HybridService <<module>> {
    +process_event(uid, event, artifacts): dict
  }
  class IsoForestService <<module>> {
    +update_daily_aggregate(...)
    +score_isoforest(...): IsoForestResult
  }
  class LstmService <<module>> {
    +update_lstm_buffer(...)
    +compute_lstm_user_risk(...): LstmUserRisk
  }
  class RedisState <<module>> {
    +load_state(uid): UserScoringState
    +save_state(uid, state): None
    +update_state(uid, mutator): dict
    +list_uids(): list<str>
  }
  class HistoryStore <<module>> {
    +write_closed_day(...): None
    +get_historial(uid): list
  }
  class ConfigStore <<module>> {
    +get_umbrales(): UmbralesConfig
    +set_umbrales(...): None
    +get_acciones(): AccionesConfig
    +set_acciones(...): None
    +get_notif_niveles(): dict
    +set_notif_niveles(...): None
  }
  class Notifications <<module>> {
    +notificar_admin_si_corresponde(uid, ...): None
  }
  class Routes <<module>> {
    +post_evento(evento: EventoIn): EventoScoreOut
    +get_score(uid): EventoScoreOut
    +confirmar_accion(uid, body: ConfirmarAccionIn): ConfirmarAccionOut
    +list_usuarios(...): UsuariosListOut
  }

  Routes ..> HybridService
  Routes ..> RedisState
  Routes ..> HistoryStore
  Routes ..> ConfigStore
  Routes ..> EventoIn : consume
  Routes ..> EventoScoreOut : produce
  Routes ..> ConfirmarAccionIn : consume
  Routes ..> ConfirmarAccionOut : produce

  HybridService ..> IsoForestService
  HybridService ..> LstmService
  HybridService ..> RedisState
  HybridService ..> HistoryStore
  HybridService ..> ConfigStore
  HybridService ..> Notifications
  HybridService ..> Artifacts : usa (parametro)
  HybridService ..> UserScoringState : lee/muta
  HybridService ..> FeatureContribucionDC : produce

  IsoForestService ..> IsoForestResult : produce
  LstmService ..> LstmUserRisk : produce
  ConfigStore ..> Nivel
  ConfigStore ..> AccionId
  RedisState ..> UserScoringState : (de)serializa
  RedisState ..> InMemoryRedis : usa si SCORING_FAKE_REDIS=1
}

agent.ScoringClient ..> api.scoring.EventoIn : envia (HTTP, sin dependencia de codigo)
agent.ScoringClient ..> api.scoring.EventoScoreOut : recibe (HTTP, sin dependencia de codigo)

@enduml
```

---

## 3. Diagrama de objetos (PlantUML) — snapshot real de `demo-pfi`

**Fuente de los valores** (no inventados, citados exactamente):
- `docs/general/verificacion_redis_real_y_demo_pfi.md:119-156` — JSON completo de la clave
  Redis `scoring:demo-pfi`, capturado 2026-08-11 contra **Redis real** (Upstash, no FakeRedis;
  confirmado por `GET /health` → `redis_modo:"real"` en la misma corrida).
- `docs/general/manual_demo_18082026.md`, Escena 2 y 3 — comandos exactos que generaron ese
  estado: `python -m agent.main --uid demo-pfi --country AR --hora-simulada 11
  --dry-run-enforcement` seguido de `python scripts/demo_exfil.py --ciclos 14 --pausa 1.2
  --vpn RU --vpn-desde-ciclo 7`.

**Nota de coherencia**: `AgentConfig.country="AR"` es el valor inicial pasado por CLI; el
`continuity.last_country="RU"` capturado en Redis corresponde al último evento, posterior a que
`demo_exfil.py` activara el override de país en el ciclo 7 (`country_override.txt`) — **no es
una contradicción**, son dos momentos distintos de la misma corrida (país base vs. país resuelto
del último evento).

```plantuml
@startuml relevamiento_objetos_uml
skinparam objectAttributeIconSize 0

object "cfg : AgentConfig" as cfg {
  uid = "demo-pfi"
  country = "AR"
  hora_simulada = 11
  dry_run_enforcement = true
  api_url = "http://localhost:8001"
}

object "ultimoEvento : EventoIn" as evento {
  uid = "demo-pfi"
  uidType = "name"
  type = "app_enabled"
  time = "2026-08-10T14:02:46Z"
  location.countryCode = "RU"
  role = null
  id = "?? no confirmado en la fuente"
  params = "?? no confirmado (AppAccessCollector produce {process, categoria=app_vigilada}, valor exacto no capturado)"
  isLocalIP = "?? no confirmado para este evento puntual (probable false por VPN activa, sin confirmar)"
}

object "verdict : EventoScoreOut" as verdict {
  uid = "demo-pfi"
  risk_score_hibrido = 89.31857036502618
  nivel_sugerido = "alto"
  cobertura = "completa"
  accion_sugerida = "Alertar a equipo de seguridad. Revision manual."
  accion_id = "terminar_procesos"
}

object "estado : UserScoringState" as estado {
  total_events = 119
  last_day_score = 89.31857036502618
  last_risk_score_hibrido = 89.31857036502618
  last_nivel_sugerido = "alto"
  last_cobertura = "completa"
  last_accion_sugerida = "Alertar a equipo de seguridad. Revision manual."
  last_accion_id = "terminar_procesos"
  last_confirmacion_accion_id = null
  last_confirmacion_estado = null
  last_confirmacion_timestamp = null
  last_confirmacion_detalle = []
}

object "continuity : ContinuityState" as continuity {
  last_time = "2026-08-10T14:02:46+00:00"
  last_country = "RU"
  last_type = "app_enabled"
}

object "iso_day : IsoDayState" as isoday {
  date = "2026-08-10"
  n_events = 119
  distinct_types = [app_disabled, app_enabled, file_created, file_deleted, file_renamed, file_written, login_successful]
  distinct_countries = [AR, RU]
  n_file_events = 11
  n_login_events = 1
  sum_hours = 1666.0
  n_off_hours = 0
  type_counts = {login_successful:1, app_disabled:45, app_enabled:45, file_created:7, file_deleted:7, file_renamed:10, file_written:4}
}

object "hybrid_anchor : HybridAnchorState" as anchor {
  date = null
  score = null
  __
  nota: null porque el dia 2026-08-10 nunca cerro
  (no llego evento posterior con fecha distinta)
}

object "lstm : LstmState" as lstm {
  chunks_completed = 2
  error_sum = 3.1218159064113604
  buffer = "[19 vectores de 8 floats -- contenido omitido en la fuente por extension]"
}

estado *-- continuity
estado *-- lstm
estado *-- isoday
estado *-- anchor

cfg ..> evento : agente construye y envia (POST /eventos)
evento ..> verdict : API responde (hybrid_service.process_event)
estado ..> verdict : verdict deriva del estado acumulado (last_* == valores de verdict)

@enduml
```

---

## 4. Ambigüedades y datos no confirmados

Marcados explícitamente, sin completar con supuestos:

1. **`EventoIn.id` del evento puntual que llevó el score a 89.3**: no capturado en la fuente —
   `docs/general/verificacion_redis_real_y_demo_pfi.md` solo registra
   `continuity.last_time`/`last_country`/`last_type`, no el evento completo con su `id`
   numérico.
2. **`EventoIn.params` exacto de ese último evento**: `AppAccessCollector` produce
   `{"process": name, "categoria": "app_vigilada"}` (`collectors.py:280-285`), pero el `name`
   real (qué ejecutable disparó ese `app_enabled` puntual) no está en la fuente.
3. **`EventoIn.isLocalIP` de ese evento puntual**: no confirmado directamente para esta corrida.
   Es plausible que sea `false` (la VPN ya estaba activa desde el ciclo 7 de `demo_exfil.py`,
   y el comportamiento documentado de `resolve_is_local_ip()` en `ensayo_demo_pep.py` liga
   VPN→`isLocalIP=false`), pero eso es inferencia de comportamiento general del sistema, no un
   valor observado en esta corrida específica.
4. **`risk_score_iso` y `lstm_risk_user` individuales** (sub-scores antes de combinarse en
   `risk_score_hibrido`): el snapshot de Redis solo persiste el score híbrido final
   (`last_risk_score_hibrido`), no los componentes `IsoForestResult.risk_score_iso` ni
   `LstmUserRisk.lstm_risk_user` por separado — no hay forma de reconstruirlos desde la fuente
   disponible.
5. **`regla_piso` (floor rule) — si fue o no la causa de `nivel_sugerido="alto"`**: `regla_piso`
   nunca se expone en la respuesta ni se persiste en el estado — solo existe como config estática
   (`nivel_minimo="alto"`, `models/score_hibrido/config_score_hibrido.json`). Con
   `risk_score_hibrido=89.3` el nivel `alto` (rango 70-90 por umbral default) se explica también
   sin necesidad de la regla de piso — no se puede confirmar cuál de las dos causas aplicó en este
   caso puntual a partir de los datos disponibles.
6. **Contenido completo de `lstm.buffer`**: 19 vectores de 8 floats cada uno fueron capturados en
   la corrida original pero omitidos en el documento fuente "por brevedad" — no reproducibles acá.
7. **Interfaz común de "Collector"**: no existe ABC/Protocol en el código para
   `FileSystemCollector`/`ProcessCollector`/`AppAccessCollector`/`NetworkCollector` — el
   diagrama de clases lo señala con una nota en vez de modelarlo como herencia, para no
   inventar una jerarquía que no existe.
8. **Ubicación final de este archivo**: se guardó en `docs/general/` por consistencia con
   `manual_demo_18082026.md`/`guion_demo_50porciento_1.md`/`relevamiento_score_hibrido_cu04.md`
   (mismo directorio, misma convención de nombre `relevamiento_*`). Si se prefiere en la raíz
   del repo u otro lugar, es un solo archivo a mover.

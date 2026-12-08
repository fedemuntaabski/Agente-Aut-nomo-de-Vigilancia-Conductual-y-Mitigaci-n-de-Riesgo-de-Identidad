"""Estado por usuario en Redis.

Se usa un único key JSON por uid (`scoring:{uid}`): se lee el estado completo
al empezar a procesar un evento y se escribe de vuelta al terminar. Es
suficiente para el volumen de esta fase y evita coordinar transacciones
Redis campo por campo. Dos eventos del mismo uid en paralelo se resuelven
con `update_state()` (WATCH/MULTI/EXEC + reintento) en vez de `load_state`
+ `save_state` sueltos.
"""
from __future__ import annotations

import json
import os
import random
import time
from dataclasses import asdict, dataclass, field
from typing import Callable

import redis

from app.scoring.features import ISOFOREST_FEATURE_COLS, LSTM_SEQUENCE_FEATURES

# 127.0.0.1, no "localhost": en Windows, resolver "localhost" contra un
# proceso local cuesta ~1-2s (intenta IPv6 antes de caer a IPv4) -- ver
# docs/contexto/configuracion.md.
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")


class _InMemoryRedis:
    """Stand-in mínimo (get/set/ping) para entornos sin Redis/Docker
    disponibles, activado con SCORING_FAKE_REDIS=1. Producción siempre usa
    el `redis.Redis` real (ya provisto por docker-compose)."""

    def __init__(self) -> None:
        self._store: dict[str, str] = {}
        self._lists: dict[str, list[str]] = {}
        self._sets: dict[str, set[str]] = {}

    def get(self, key: str) -> str | None:
        return self._store.get(key)

    def set(self, key: str, value: str, ex: int | None = None) -> None:
        # `ex` se ignora: el stand-in no expira (ver dedup_service).
        self._store[key] = value

    def mset(self, mapping: dict[str, str]) -> None:
        self._store.update(mapping)

    def delete(self, key: str) -> None:
        self._store.pop(key, None)
        self._lists.pop(key, None)
        self._sets.pop(key, None)

    def ping(self) -> bool:
        return True

    def lpush(self, key: str, value: str) -> None:
        self._lists.setdefault(key, []).insert(0, value)

    def ltrim(self, key: str, start: int, end: int) -> None:
        lst = self._lists.get(key, [])
        self._lists[key] = lst[start:] if end == -1 else lst[start : end + 1]

    def lrange(self, key: str, start: int, end: int) -> list[str]:
        lst = self._lists.get(key, [])
        return lst[start:] if end == -1 else lst[start : end + 1]

    def scan_iter(self, match: str | None = None, count: int | None = None):
        # count es solo un hint de batching del SCAN real (irrelevante para
        # este stand-in en memoria, que ya recorre todo de una) -- sin
        # aceptarlo, cualquier caller que lo pase (ej. auth.py::
        # agent_key_configurada) revienta con TypeError bajo SCORING_FAKE_REDIS=1.
        prefix = match[:-1] if match and match.endswith("*") else match
        for key in list(self._store.keys()):
            if prefix is None or key.startswith(prefix):
                yield key

    def mget(self, keys: list[str]) -> list[str | None]:
        return [self.get(key) for key in keys]

    def sadd(self, key: str, *values: str) -> None:
        self._sets.setdefault(key, set()).update(values)

    def srem(self, key: str, *values: str) -> None:
        self._sets.get(key, set()).difference_update(values)

    def smembers(self, key: str) -> set[str]:
        return set(self._sets.get(key, set()))

    def pipeline(self, transaction: bool = True) -> "_InMemoryPipeline":
        return _InMemoryPipeline(self._store, self)


class _InMemoryPipeline:
    """Imita lo mínimo del pipeline transaccional de redis-py que usa
    `update_state()` (watch/get/multi/set/execute/reset). Proceso único en
    tests, así que no hay concurrencia real que WatchError necesite detectar."""

    def __init__(self, store: dict[str, str], redis: "_InMemoryRedis | None" = None) -> None:
        self._store = store
        self._redis = redis
        self._pending: tuple[str, str] | None = None
        self._listas: list = []  # lpush/ltrim encolados (pipeline sin transaccion de push_recent_event)

    def lpush(self, key: str, value: str) -> None:
        self._listas.append(lambda: self._redis.lpush(key, value))

    def ltrim(self, key: str, start: int, end: int) -> None:
        self._listas.append(lambda: self._redis.ltrim(key, start, end))

    def sadd(self, key: str, *values: str) -> None:
        self._listas.append(lambda: self._redis.sadd(key, *values))

    def watch(self, key: str) -> None:
        pass

    def get(self, key: str) -> str | None:
        return self._store.get(key)

    def multi(self) -> None:
        pass

    def set(self, key: str, value: str) -> None:
        self._pending = (key, value)

    def execute(self) -> list:
        if self._pending is not None:
            self._store[self._pending[0]] = self._pending[1]
        for op in self._listas:
            op()
        self._listas = []
        return [True]

    def reset(self) -> None:
        self._pending = None


_redis_client: redis.Redis | _InMemoryRedis | None = None

_errores_redis_total = 0


def contar_error_redis() -> None:
    """RF 2.5: acumulador in-memory de errores Redis, incrementado en el
    punto de captura de excepcion que ya existe (health(), routes.py). Se
    resetea en cada reinicio del proceso -- mismo criterio que
    `history_store.contar_error_postgres`."""
    global _errores_redis_total
    _errores_redis_total += 1


def get_errores_redis_total() -> int:
    return _errores_redis_total


def fake_redis_activo() -> bool:
    """¿El stand-in en memoria reemplaza a Redis? Expuesto para que el arranque
    de la API pueda anunciar el modo degradado sin duplicar la condición."""
    return os.getenv("SCORING_FAKE_REDIS") == "1"


def get_redis_client() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        if fake_redis_activo():
            _redis_client = _InMemoryRedis()
        else:
            _redis_client = redis.Redis.from_url(
                REDIS_URL, decode_responses=True, socket_connect_timeout=5,
            )
    return _redis_client


@dataclass
class ContinuityState:
    """Último evento del uid, en formato serializable (ISO string)."""
    last_time: str | None = None
    last_country: str | None = None
    last_type: str | None = None


@dataclass
class LstmState:
    buffer: list[list[float]] = field(default_factory=list)  # vectores crudos de 8 features pendientes
    chunks_completed: int = 0
    error_sum: float = 0.0


@dataclass
class IsoDayState:
    date: str | None = None  # día calendario (UTC, ISO 'YYYY-MM-DD') que se está acumulando
    n_events: int = 0
    distinct_types: list[str] = field(default_factory=list)
    distinct_countries: list[str] = field(default_factory=list)
    n_file_events: int = 0
    n_login_events: int = 0
    sum_hours: float = 0.0
    n_off_hours: int = 0
    type_counts: dict[str, int] = field(default_factory=dict)
    n_share_events: int = 0  # solo feature set v2


@dataclass
class HybridAnchorState:
    """Último día CERRADO cuyo score decaído ya quedó persistido (ver
    hybrid_service.py para el porqué de no actualizar esto en cada evento)."""
    date: str | None = None
    score: float | None = None


@dataclass
class WelfordStat:
    """Terna Welford (n, mean, m2) para estadistica incremental de UNA
    feature. m2 es la suma de diferencias al cuadrado respecto a la media
    corrida (varianza = m2/n o m2/(n-1), sin resolver todavia -- Fase 1 del
    baseline personal solo acumula, no consume esto en ningun calculo)."""
    n: int = 0
    mean: float = 0.0
    m2: float = 0.0


@dataclass
class PersonalBaselineState:
    """Baseline personal por uid, Fase 1 (100% aditivo). Una terna Welford
    por cada una de las 16 features (8 IsoForest + 8 LSTM, ver features.py).
    No participa todavia de risk_score_hibrido_dia/nivel_sugerido/
    regla_piso -- se actualiza exclusivamente via
    personal_baseline_service.update_personal_baseline.

    anchor_iso/anchor_lstm/anchor_date (Fase 2b, drift alert, ver
    drift_service.py): copia congelada del WelfordStat de cada feature al
    momento de la ultima rotacion, mas su fecha. Se guarda el WelfordStat
    completo (no solo la media) porque el desvio estandar del corrimiento se
    calcula con el m2/n DEL ANCLA, no del baseline actual (pedido explicito
    del encargo). anchor_date=None significa "sin ancla todavia" (uid nuevo o
    blob viejo sin este campo) -- drift_service.check_and_rotate_anchor lo
    interpreta como "primera vez", fija el ancla inicial sin comparar."""
    iso: dict[str, WelfordStat] = field(
        default_factory=lambda: {c: WelfordStat() for c in ISOFOREST_FEATURE_COLS}
    )
    lstm: dict[str, WelfordStat] = field(
        default_factory=lambda: {c: WelfordStat() for c in LSTM_SEQUENCE_FEATURES}
    )
    anchor_iso: dict[str, WelfordStat] = field(
        default_factory=lambda: {c: WelfordStat() for c in ISOFOREST_FEATURE_COLS}
    )
    anchor_lstm: dict[str, WelfordStat] = field(
        default_factory=lambda: {c: WelfordStat() for c in LSTM_SEQUENCE_FEATURES}
    )
    anchor_date: str | None = None


@dataclass
class UserScoringState:
    continuity: ContinuityState = field(default_factory=ContinuityState)
    lstm: LstmState = field(default_factory=LstmState)
    iso_day: IsoDayState = field(default_factory=IsoDayState)
    hybrid_anchor: HybridAnchorState = field(default_factory=HybridAnchorState)
    personal_baseline: PersonalBaselineState = field(default_factory=PersonalBaselineState)
    total_events: int = 0
    # score_hibrido_dia (pre-decaimiento) del día que iso_day.date está acumulando;
    # se usa para plegar ese día dentro del ancla cuando llegue el primer evento
    # del día siguiente (ver hybrid_service.process_event).
    last_day_score: float | None = None
    # último snapshot devuelto por POST /eventos, para que GET /usuarios/{uid}/score
    # no tenga que recalcular nada.
    last_risk_score_hibrido: float | None = None
    last_nivel_sugerido: str | None = None
    last_cobertura: str | None = None
    last_accion_sugerida: str | None = None
    last_accion_id: str | None = None
    # HU-15: explicacion/motivo del ultimo evento procesado, capturados aca
    # para que closed_day (hybrid_service.process_event) pueda persistir en
    # historial_scores la explicacion TAL COMO ERA al cierre del dia, sin
    # recalcularla despues contra un modelo que pudo haber cambiado (RF-21
    # hot-swap).
    last_explicacion: list[dict] | None = None
    last_motivo: str | None = None
    # Eje 3 (b): rol/departamento resueltos via mock IAM (app.scoring.
    # iam_service), guardados aca para que GET /usuarios/{uid}/score no
    # tenga que pegarle al IAM en cada lectura -- se actualizan en un
    # update_state() propio, separado de _mutate (ver hybrid_service.
    # process_event), porque la llamada HTTP no puede vivir dentro del
    # closure que reintenta con WATCH/MULTI/EXEC.
    last_role: str | None = None
    last_department: str | None = None
    # UEBA -> IAM: ultimo nivel que la API logro escribir en el IAM
    # (iam_service.sincronizar_riesgo_iam). Solo se sincroniza cuando el
    # nivel cambia respecto de este valor.
    last_iam_nivel: str | None = None
    # Reloj de la API al recibir el ultimo evento (epoch). No es el `time` del
    # evento (puede venir simulado): sirve para detectar un agente sin reportar.
    last_event_epoch: float | None = None
    # RF-11: última confirmación de ejecución que el agente reportó (no la
    # decisión de la API, sino el resultado real de aplicarla en el host).
    last_confirmacion_accion_id: str | None = None
    last_confirmacion_estado: str | None = None
    last_confirmacion_timestamp: str | None = None
    last_confirmacion_detalle: list[str] = field(default_factory=list)
    # Tercer modelo (markov_service.py, solo con SCORING_TERCER_MODELO=markov): perfil Markov en linea del uid,
    # dict JSON-nativo. None con el flag apagado o en blobs viejos.
    markov: dict | None = None
    # Detector de novedad (novedad_service.py, solo con SCORING_DETECTOR_NOVEDAD=1): recursos vistos por el uid.
    # None con el flag apagado o en blobs viejos.
    novedad: dict | None = None
    # Camino `iso` (markov_service.historia_iso): ultimos dias activos, para calibrar solo con historia.
    iso_dias: list[str] = field(default_factory=list)
    # Cola por cuenta (cola_service.py, solo con SCORING_COLA_CUENTA=1). No interviene en nivel ni accion.
    cola: dict | None = None
    # Regla de ubicacion (ubicacion_service.py, camino `iso`): paises conocidos vistos por el uid. None en blobs viejos.
    ubicacion: dict | None = None
    # D1 (linea_base_service.py): conteos por grupo de hoy, de los ultimos dias activos y maximos. None en blobs viejos.
    linea_base: dict | None = None
    # 3d (exposicion_service.py, solo con SCORING_DETECTOR_EXPOSICION=1): rutas y destinos externos vistos. None si no.
    exposicion: dict | None = None

    def en_aprendizaje(self, umbral: int) -> bool:
        """Estado derivado (no persistido): CU-04, RF-24. Depende solo del
        estado (total_events < umbral), nunca del evento: la excepcion de
        recurso sensible vive unicamente en la atenuacion de accion_id
        (hybrid_service.accion_atenuada). Metodo en vez de field para que
        asdict()/_deserialize() lo ignoren -- no rompe compatibilidad con
        blobs ya persistidos en Redis. Recibe el umbral como parametro (no
        importa config_store aca) para evitar import circular."""
        return self.total_events < umbral


def _redis_key(uid: str) -> str:
    return f"scoring:{uid}"


# Las claves de configuracion viven bajo el mismo prefijo scoring:, asi que
# se excluyen por prefijo (no por nombre exacto): cualquier config nueva se
# excluye sola en vez de aparecer como un uid fantasma.
CONFIG_KEY_PREFIX = "config:"
# SET con los uids que tienen estado: GET /usuarios lo lee en un viaje en vez de recorrer todo Redis con SCAN
# (las claves de dedup crecen con cada evento). Bajo config: para que el SCAN de respaldo lo saltee.
UIDS_KEY = f"scoring:{CONFIG_KEY_PREFIX}uids"
# scoring:login_fail:{usuario} (STRING JSON, ver app.scoring.auth): intentos fallidos de login. No es un uid.
LOGIN_FAIL_KEY_PREFIX = "login_fail:"

# scoring:{uid}:eventos (LIST, ver _eventos_key) vive bajo el mismo prefijo
# scoring: que scoring:{uid} (STRING); sin excluir este sufijo, list_uids()
# devuelve "{uid}:eventos" como si fuera un uid y load_state() revienta con
# WRONGTYPE al hacer GET sobre una key que es una lista.
EVENTOS_KEY_SUFFIX = ":eventos"

# scoring:{uid}:notif_cooldown (STRING con epoch de expiracion, ver
# notif_cooldown_activo/marcar_notif_cooldown) vive bajo el mismo prefijo
# scoring: que scoring:{uid} y scoring:{uid}:eventos; misma razon que
# EVENTOS_KEY_SUFFIX arriba: sin excluirlo, list_uids() lo trata como uid
# fantasma y load_state() revienta con WRONGTYPE.
NOTIF_COOLDOWN_KEY_SUFFIX = ":notif_cooldown"

# scoring:dedup:{hash} (STRING, ver app.scoring.dedup_service) vive bajo el
# mismo prefijo scoring: -- misma razon que los de arriba: sin excluirlo,
# list_uids() lo trata como uid fantasma y load_state() revienta con
# WRONGTYPE. Definido aca (no en dedup_service.py) para que dedup_service
# pueda importarlo sin generar un import circular (dedup_service ya importa
# get_redis_client de este modulo).
DEDUP_KEY_PREFIX = "dedup:"

# scoring:agent_key:{sha256_hex(key)} (STRING JSON, ver app.scoring.auth,
# RF 2.3 Iteracion 2 Prerequisito 3) vive bajo el mismo prefijo scoring: --
# misma razon que los de arriba: sin excluirlo, list_uids() lo trata como uid
# fantasma y load_state() revienta con WRONGTYPE. Definido aca (no en
# auth.py) para que auth.py pueda importarlo sin generar un import circular
# (auth.py ya importa get_redis_client de este modulo), mismo criterio que
# DEDUP_KEY_PREFIX/dedup_service arriba.
AGENT_KEY_PREFIX = "agent_key:"

# scoring:iam_cache:{uid} (STRING JSON, ver app.scoring.iam_service) vive bajo
# el mismo prefijo scoring: -- misma razon que los de arriba: sin excluirlo,
# list_uids() lo trata como uid fantasma y load_state() revienta con
# WRONGTYPE. Definido aca (no en iam_service.py) por el mismo motivo que
# DEDUP_KEY_PREFIX/AGENT_KEY_PREFIX: evitar import circular.
IAM_CACHE_KEY_PREFIX = "iam_cache:"

# scoring:iam_keycloak_token:{client_id} (STRING JSON, ver
# app.scoring.iam_providers.KeycloakIAMProvider) vive bajo el mismo prefijo
# scoring: -- cache separado del rol/departamento (TTL derivado del
# expires_in real del token, no el TTL fijo de IAM_CACHE_TTL_SECONDS). Misma
# razon que los de arriba: sin excluirlo, list_uids() lo trata como uid
# fantasma y load_state() revienta con WRONGTYPE. Definido aca (no en
# iam_providers.py) por el mismo motivo que IAM_CACHE_KEY_PREFIX: evitar
# import circular.
IAM_KEYCLOAK_TOKEN_KEY_PREFIX = "iam_keycloak_token:"

# scoring:session:{sha256_hex(token)} (STRING JSON {role, expira_epoch}, ver
# app.scoring.auth.crear_sesion): token de sesion del dashboard. Misma razon
# que los de arriba para excluirlo de list_uids().
SESSION_KEY_PREFIX = "session:"
# Umbral por cuantil movil (umbral_movil_service.py): lista global de scores de dias cerrados, no es un uid.
UMBRAL_MOVIL_KEY_PREFIX = "umbral_movil:"


def list_uids() -> list[str]:
    """Uids con estado conocido (SET UIDS_KEY, mantenido por update_state/save_state/reset_state)."""
    return list(get_redis_client().smembers(UIDS_KEY))


def registrar_uids_existentes() -> int:
    """Al arrancar: suma al SET los uids de estados escritos antes de que existiera (idempotente)."""
    uids = _scan_uids()
    if uids:
        get_redis_client().sadd(UIDS_KEY, *uids)
    return len(uids)


def _scan_uids() -> list[str]:
    """Uids con estado conocido, via SCAN (nunca KEYS) sobre scoring:*. Solo para registrar_uids_existentes."""
    prefix = "scoring:"
    uids = []
    # count=1000: el default de SCAN (10 claves por viaje) recorre las claves de dedup y
    # sesion de a poco, y contra Redis remoto eso son segundos por GET /usuarios.
    for key in get_redis_client().scan_iter(match=f"{prefix}*", count=1000):
        suffix = key[len(prefix):]
        if suffix.startswith(CONFIG_KEY_PREFIX):
            continue
        if suffix.endswith(EVENTOS_KEY_SUFFIX):
            continue
        if suffix.endswith(NOTIF_COOLDOWN_KEY_SUFFIX):
            continue
        if suffix.startswith(DEDUP_KEY_PREFIX):
            continue
        if suffix.startswith(AGENT_KEY_PREFIX):
            continue
        if suffix.startswith(IAM_CACHE_KEY_PREFIX):
            continue
        if suffix.startswith(IAM_KEYCLOAK_TOKEN_KEY_PREFIX):
            continue
        if suffix.startswith(SESSION_KEY_PREFIX):
            continue
        if suffix.startswith(UMBRAL_MOVIL_KEY_PREFIX):
            continue
        if suffix.startswith(LOGIN_FAIL_KEY_PREFIX):
            continue
        uids.append(suffix)
    return uids


def _deserialize_baseline(data: dict | None) -> PersonalBaselineState:
    """Tolerante a blobs viejos sin esta key (campo agregado despues del
    rollout inicial, mismo criterio que last_day_score/last_risk_score_
    hibrido mas abajo) y a features desconocidas (protege contra drift
    futuro de ISOFOREST_FEATURE_COLS/LSTM_SEQUENCE_FEATURES sin crashear)."""
    state = PersonalBaselineState()
    if data:
        # Se conservan todas las columnas del blob (no solo las de v1): con
        # feature set v2 las columnas propias (n_share_events) tienen que
        # sobrevivir el round-trip. Los servicios solo leen las del set activo.
        for campo in ("iso", "lstm", "anchor_iso", "anchor_lstm"):
            destino = getattr(state, campo)
            for col, stat in data.get(campo, {}).items():
                destino[col] = WelfordStat(**stat)
        state.anchor_date = data.get("anchor_date")
    return state


def _deserialize(raw: str | None) -> UserScoringState:
    if raw is None:
        return UserScoringState()
    data = json.loads(raw)
    return UserScoringState(
        continuity=ContinuityState(**data["continuity"]),
        lstm=LstmState(**data["lstm"]),
        iso_day=IsoDayState(**data["iso_day"]),
        hybrid_anchor=HybridAnchorState(**data["hybrid_anchor"]),
        personal_baseline=_deserialize_baseline(data.get("personal_baseline")),
        total_events=data["total_events"],
        last_day_score=data.get("last_day_score"),
        last_risk_score_hibrido=data.get("last_risk_score_hibrido"),
        last_nivel_sugerido=data.get("last_nivel_sugerido"),
        last_cobertura=data.get("last_cobertura"),
        last_accion_sugerida=data.get("last_accion_sugerida"),
        last_accion_id=data.get("last_accion_id"),
        last_explicacion=data.get("last_explicacion"),
        last_motivo=data.get("last_motivo"),
        last_role=data.get("last_role"),
        last_department=data.get("last_department"),
        last_iam_nivel=data.get("last_iam_nivel"),
        last_event_epoch=data.get("last_event_epoch"),
        last_confirmacion_accion_id=data.get("last_confirmacion_accion_id"),
        last_confirmacion_estado=data.get("last_confirmacion_estado"),
        last_confirmacion_timestamp=data.get("last_confirmacion_timestamp"),
        last_confirmacion_detalle=data.get("last_confirmacion_detalle", []),
        markov=data.get("markov"),
        novedad=data.get("novedad"),
        iso_dias=data.get("iso_dias", []),
        cola=data.get("cola"),
        ubicacion=data.get("ubicacion"),
        linea_base=data.get("linea_base"),
        exposicion=data.get("exposicion"),
    )


def load_state(uid: str) -> UserScoringState:
    return _deserialize(get_redis_client().get(_redis_key(uid)))


def load_states(uids: list[str]) -> list[UserScoringState]:
    """Estados de varios uids en un solo viaje a Redis (MGET)."""
    if not uids:
        return []
    return [_deserialize(raw) for raw in get_redis_client().mget([_redis_key(uid) for uid in uids])]


def save_state(uid: str, state: UserScoringState) -> None:
    get_redis_client().set(_redis_key(uid), json.dumps(asdict(state)))
    get_redis_client().sadd(UIDS_KEY, uid)


def reset_state(uid: str) -> None:
    get_redis_client().delete(_redis_key(uid))
    get_redis_client().srem(UIDS_KEY, uid)


def _eventos_key(uid: str) -> str:
    return f"scoring:{uid}:eventos"


def push_recent_event(uid: str, entry: dict, max_len: int | None = None) -> None:
    """RF-09: registro acotado de los últimos `max_len` eventos evaluados de
    `uid`, aditivo a `scoring:{uid}` (que solo guarda el último snapshot).
    Un pipeline sin transaccion (un solo viaje de red): a diferencia de
    `update_state()`, no hay lectura-antes-de-escribir que proteger — LPUSH
    es atómico por sí solo y el LTRIM solo acota el tamaño.

    `max_len=None` (el caso real, ver hybrid_service.py) resuelve el limite
    configurado en caliente (`config_store.get_eventos_recientes_limite`,
    default 30) en el momento de la escritura, sin cachear un valor viejo.
    Import local para evitar ciclo: config_store ya importa get_redis_client
    de este modulo."""
    if max_len is None:
        from app.scoring.config_store import get_eventos_recientes_limite

        max_len = get_eventos_recientes_limite()

    key = _eventos_key(uid)
    pipe = get_redis_client().pipeline(transaction=False)
    pipe.lpush(key, json.dumps(entry))
    pipe.ltrim(key, 0, max_len - 1)
    pipe.execute()


def list_recent_events(uid: str) -> list[dict]:
    """LPUSH inserta en la cabeza, asi que LRANGE 0 -1 ya devuelve
    mas-reciente-primero sin necesidad de ordenar en Python."""
    return [json.loads(raw) for raw in get_redis_client().lrange(_eventos_key(uid), 0, -1)]


def delete_recent_events(uid: str) -> None:
    get_redis_client().delete(_eventos_key(uid))


def _notif_cooldown_key(uid: str) -> str:
    return f"scoring:{uid}{NOTIF_COOLDOWN_KEY_SUFFIX}"


def notif_cooldown_activo(uid: str) -> bool:
    """Epoch-en-valor en vez de TTL nativo: el stand-in en memoria
    (_InMemoryRedis) no soporta expire/ttl, y esto funciona igual contra
    ambos clientes."""
    raw = get_redis_client().get(_notif_cooldown_key(uid))
    return raw is not None and time.time() < float(raw)


def marcar_notif_cooldown(uid: str, segundos: int) -> None:
    get_redis_client().set(_notif_cooldown_key(uid), str(time.time() + segundos))


def delete_notif_cooldown(uid: str) -> None:
    get_redis_client().delete(_notif_cooldown_key(uid))


def update_state(
    uid: str,
    mutate_fn: Callable[[UserScoringState], UserScoringState],
    max_retries: int = 20,
) -> UserScoringState:
    """Lee, muta y persiste el estado de `uid` como una transacción
    optimista (WATCH/MULTI/EXEC): si otro evento del mismo uid escribe el
    estado entre el GET y el SET, reintenta desde el GET. `mutate_fn` debe
    ser puro respecto a I/O externo (se puede reintentar sin efectos
    secundarios).

    `max_retries=20` y el backoff con jitter entre reintentos (en vez del
    valor original de 5, sin espera) responden a un gap encontrado contra
    Upstash real: cada vuelta del loop paga latencia de red real (a
    diferencia del stand-in en memoria, donde `watch()` es un no-op
    instantáneo que nunca lanza `WatchError`), así que bajo concurrencia
    alta el loop agotaba los reintentos antes de poder converger — ver
    `docs/api/dependencias_upstash_supabase.md`."""
    client = get_redis_client()
    key = _redis_key(uid)
    for intento in range(max_retries):
        pipe = client.pipeline(transaction=True)
        try:
            pipe.watch(key)
            state = _deserialize(pipe.get(key))
            new_state = mutate_fn(state)
            pipe.multi()
            pipe.set(key, json.dumps(asdict(new_state)))
            pipe.sadd(UIDS_KEY, uid)
            pipe.execute()
            return new_state
        except redis.WatchError:
            time.sleep(random.uniform(0.005, 0.02) * (intento + 1))
            continue
        finally:
            pipe.reset()
    raise RuntimeError(f"No se pudo actualizar scoring:{uid} tras {max_retries} intentos concurrentes")

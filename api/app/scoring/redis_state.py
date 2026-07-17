"""Estado por usuario en Redis.

Se usa un único key JSON por uid (`scoring:{uid}`): se lee el estado completo
al empezar a procesar un evento y se escribe de vuelta al terminar. Es
suficiente para el volumen de esta fase y evita coordinar transacciones
Redis campo por campo; el único caso no cubierto es que el mismo uid mande
dos eventos en paralelo exactamente al mismo tiempo (fuera de alcance aquí).
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field

import redis

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None


class _InMemoryRedis:
    """Stand-in mínimo (get/set/ping) para entornos sin Redis/Docker
    disponibles, activado con SCORING_FAKE_REDIS=1. Producción siempre usa
    el `redis.Redis` real (ya provisto por docker-compose)."""

    def __init__(self) -> None:
        self._store: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self._store.get(key)

    def set(self, key: str, value: str) -> None:
        self._store[key] = value

    def delete(self, key: str) -> None:
        self._store.pop(key, None)

    def ping(self) -> bool:
        return True

    def scan_iter(self, match: str | None = None):
        prefix = match[:-1] if match and match.endswith("*") else match
        for key in list(self._store.keys()):
            if prefix is None or key.startswith(prefix):
                yield key


_redis_client: redis.Redis | _InMemoryRedis | None = None


def get_redis_client() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        if os.getenv("SCORING_FAKE_REDIS") == "1":
            _redis_client = _InMemoryRedis()
        else:
            _redis_client = redis.Redis(
                host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB, password=REDIS_PASSWORD,
                decode_responses=True, socket_connect_timeout=5,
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


@dataclass
class HybridAnchorState:
    """Último día CERRADO cuyo score decaído ya quedó persistido (ver
    hybrid_service.py para el porqué de no actualizar esto en cada evento)."""
    date: str | None = None
    score: float | None = None


@dataclass
class UserScoringState:
    continuity: ContinuityState = field(default_factory=ContinuityState)
    lstm: LstmState = field(default_factory=LstmState)
    iso_day: IsoDayState = field(default_factory=IsoDayState)
    hybrid_anchor: HybridAnchorState = field(default_factory=HybridAnchorState)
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


def _redis_key(uid: str) -> str:
    return f"scoring:{uid}"


CONFIG_KEY_SUFFIX = "config:umbrales"


def list_uids() -> list[str]:
    """Uids con estado conocido, via SCAN (nunca KEYS) sobre scoring:*."""
    prefix = "scoring:"
    uids = []
    for key in get_redis_client().scan_iter(match=f"{prefix}*"):
        suffix = key[len(prefix):]
        if suffix == CONFIG_KEY_SUFFIX:
            continue
        uids.append(suffix)
    return uids


def load_state(uid: str) -> UserScoringState:
    raw = get_redis_client().get(_redis_key(uid))
    if raw is None:
        return UserScoringState()
    data = json.loads(raw)
    return UserScoringState(
        continuity=ContinuityState(**data["continuity"]),
        lstm=LstmState(**data["lstm"]),
        iso_day=IsoDayState(**data["iso_day"]),
        hybrid_anchor=HybridAnchorState(**data["hybrid_anchor"]),
        total_events=data["total_events"],
        last_day_score=data.get("last_day_score"),
        last_risk_score_hibrido=data.get("last_risk_score_hibrido"),
        last_nivel_sugerido=data.get("last_nivel_sugerido"),
        last_cobertura=data.get("last_cobertura"),
        last_accion_sugerida=data.get("last_accion_sugerida"),
    )


def save_state(uid: str, state: UserScoringState) -> None:
    get_redis_client().set(_redis_key(uid), json.dumps(asdict(state)))


def reset_state(uid: str) -> None:
    get_redis_client().delete(_redis_key(uid))

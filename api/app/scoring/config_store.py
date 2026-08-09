"""Configuración editable en caliente, persistida en Redis.

Umbrales de `nivel_sugerido` (PUT /config/umbrales): `w_iso`,
`vida_media_dias` y la regla de piso quedan fijos (no fueron pedidos como
configurables) y se leen siempre de `config_score_hibrido.json` a través de
`artifacts.config`. Los rangos de `umbrales` y el mapeo nivel->accion_id
(PUT /config/acciones) se pueden sobreescribir, con fallback a sus defaults
de módulo.

Periodicidad de reentrenamiento (PUT /config/reentrenamiento): ATENCIÓN,
este valor persiste la preferencia pero NO dispara nada. El reentrenamiento
sigue siendo manual (notebooks `scripts/Fase4_forest.ipynb` y
`scripts/Fase5_autoencoders.ipynb`) porque no existe en el repositorio un
pipeline de entrenamiento reutilizable que la API pueda invocar. Su default
vive acá y no en `config_score_hibrido.json` porque ese JSON no tiene la clave.

Email de notificacion (PUT /config/notificaciones): destino de accion_id=
'notificar_admin'. Sin default de negocio (a diferencia de umbrales/acciones/
reentrenamiento) — None si nunca se configuro. El envio real vive en
`app.scoring.notifications`, no acá.

Limite de eventos recientes (PUT /config/eventos): cuantos eventos como maximo
guarda `scoring:{uid}:eventos` (LPUSH+LTRIM, ver `redis_state.push_recent_event`).
Cambiar este valor solo afecta el proximo LTRIM — no trunca ni extiende
retroactivamente lo ya persistido para un uid.
"""
from __future__ import annotations

import json
import re

from app.scoring.artifacts import Artifacts
from app.scoring.redis_state import get_redis_client

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

UMBRALES_REDIS_KEY = "scoring:config:umbrales"
NIVEL_ORDEN = ["bajo", "medio", "alto", "critico"]

REENTRENAMIENTO_REDIS_KEY = "scoring:config:reentrenamiento"
PERIODO_REENTRENAMIENTO_DEFAULT_DIAS = 30
PERIODO_REENTRENAMIENTO_MIN_DIAS = 1
PERIODO_REENTRENAMIENTO_MAX_DIAS = 365


def get_umbrales(artifacts: Artifacts) -> dict[str, tuple[float, float]]:
    raw = get_redis_client().get(UMBRALES_REDIS_KEY)
    data = json.loads(raw) if raw else artifacts.config["umbrales"]
    return {nivel: (float(rango[0]), float(rango[1])) for nivel, rango in data.items()}


def set_umbrales(umbrales: dict[str, tuple[float, float]]) -> None:
    _validate_umbrales(umbrales)
    get_redis_client().set(UMBRALES_REDIS_KEY, json.dumps({nivel: list(rango) for nivel, rango in umbrales.items()}))


def _validate_umbrales(umbrales: dict[str, tuple[float, float]]) -> None:
    if set(umbrales.keys()) != set(NIVEL_ORDEN):
        raise ValueError(f"umbrales debe tener exactamente los niveles {NIVEL_ORDEN}")

    ordered = [umbrales[nivel] for nivel in NIVEL_ORDEN]
    if ordered[0][0] != 0.0:
        raise ValueError("el umbral de 'bajo' debe empezar en 0.0")
    for low, high in ordered:
        if low >= high:
            raise ValueError(f"rango invalido: [{low}, {high})")
    for (_, high), (next_low, _) in zip(ordered, ordered[1:]):
        if high != next_low:
            raise ValueError(f"los rangos deben ser contiguos, sin huecos ni solapes ({high} != {next_low})")
    if ordered[-1][1] < 100.0:
        raise ValueError("el umbral de 'critico' debe cubrir hasta >=100.0")


ACCIONES_REDIS_KEY = "scoring:config:acciones"
ACCIONES_VALIDAS = (
    "alertar",
    "terminar_procesos",
    "denegar_carpeta",
    "terminar_y_denegar",
    "suspender_proceso",
    "notificar_admin",
)
ACCIONES_DEFAULT = {
    "bajo": "alertar",
    "medio": "alertar",
    "alto": "terminar_procesos",
    "critico": "terminar_y_denegar",
}


def get_acciones() -> dict[str, str]:
    raw = get_redis_client().get(ACCIONES_REDIS_KEY)
    return json.loads(raw) if raw else dict(ACCIONES_DEFAULT)


def set_acciones(acciones: dict[str, str]) -> None:
    _validate_acciones(acciones)
    get_redis_client().set(ACCIONES_REDIS_KEY, json.dumps(acciones))


def _validate_acciones(acciones: dict[str, str]) -> None:
    if set(acciones.keys()) != set(NIVEL_ORDEN):
        raise ValueError(f"acciones debe tener exactamente los niveles {NIVEL_ORDEN}")
    for nivel, accion_id in acciones.items():
        if accion_id not in ACCIONES_VALIDAS:
            raise ValueError(
                f"accion_id invalida para nivel {nivel!r}: {accion_id!r} (validas: {ACCIONES_VALIDAS})"
            )


def get_periodo_reentrenamiento() -> int:
    raw = get_redis_client().get(REENTRENAMIENTO_REDIS_KEY)
    if raw is None:
        return PERIODO_REENTRENAMIENTO_DEFAULT_DIAS
    return int(json.loads(raw)["periodo_dias"])


def set_periodo_reentrenamiento(dias: int) -> None:
    _validate_periodo_reentrenamiento(dias)
    get_redis_client().set(REENTRENAMIENTO_REDIS_KEY, json.dumps({"periodo_dias": dias}))


def _validate_periodo_reentrenamiento(dias: int) -> None:
    if not PERIODO_REENTRENAMIENTO_MIN_DIAS <= dias <= PERIODO_REENTRENAMIENTO_MAX_DIAS:
        raise ValueError(
            f"periodo_dias debe estar entre {PERIODO_REENTRENAMIENTO_MIN_DIAS} y "
            f"{PERIODO_REENTRENAMIENTO_MAX_DIAS} dias (recibido: {dias})"
        )


EMAIL_ADMIN_REDIS_KEY = "scoring:config:email_admin"


def get_email_admin() -> str | None:
    raw = get_redis_client().get(EMAIL_ADMIN_REDIS_KEY)
    if raw is None:
        return None
    return json.loads(raw)["email_admin"]


def set_email_admin(email: str) -> None:
    _validate_email_admin(email)
    get_redis_client().set(EMAIL_ADMIN_REDIS_KEY, json.dumps({"email_admin": email}))


def clear_email_admin() -> None:
    get_redis_client().delete(EMAIL_ADMIN_REDIS_KEY)


def _validate_email_admin(email: str) -> None:
    if not _EMAIL_RE.match(email):
        raise ValueError(f"email_admin no tiene formato de email valido: {email!r}")


EVENTOS_RECIENTES_REDIS_KEY = "scoring:config:eventos_recientes"
EVENTOS_RECIENTES_LIMITE_DEFAULT = 30
EVENTOS_RECIENTES_LIMITE_MIN = 1
EVENTOS_RECIENTES_LIMITE_MAX = 200


def get_eventos_recientes_limite() -> int:
    raw = get_redis_client().get(EVENTOS_RECIENTES_REDIS_KEY)
    if raw is None:
        return EVENTOS_RECIENTES_LIMITE_DEFAULT
    return int(json.loads(raw)["limite"])


def set_eventos_recientes_limite(limite: int) -> None:
    _validate_eventos_recientes_limite(limite)
    get_redis_client().set(EVENTOS_RECIENTES_REDIS_KEY, json.dumps({"limite": limite}))


def _validate_eventos_recientes_limite(limite: int) -> None:
    if not EVENTOS_RECIENTES_LIMITE_MIN <= limite <= EVENTOS_RECIENTES_LIMITE_MAX:
        raise ValueError(
            f"limite debe estar entre {EVENTOS_RECIENTES_LIMITE_MIN} y "
            f"{EVENTOS_RECIENTES_LIMITE_MAX} (recibido: {limite})"
        )

"""Eje 3 (b), ver docs/general/diagnostico_rnf13_hu15_iam_20260831.md: la API
(nunca el agente) resuelve rol/departamento de un uid consultando un IAM.
Desde el refactor a patron adaptador (HU-16, ver CLAUDE.md), este modulo NO
sabe como hablarle a ningun IAM en particular -- eso vive en
`iam_providers.py` (`IAMProvider`, seleccionado via `IAM_PROVIDER`). Este
modulo es solo la capa compartida: cache Redis + fail-safe, envolviendo a
cualquier provider.

Mismo criterio best-effort que `notifications.py`: cualquier falla del
provider (timeout, conexion, uid no encontrado, respuesta rara) devuelve
(None, None) y nunca levanta -- esto nunca debe bloquear ni degradar
POST /eventos. `role` no es feature de ningun modelo (confirmado por grep en
features.py/isoforest_service.py/lstm_service.py/hybrid_service.py) -- es
enriquecimiento de contexto puro.

Cache epoch-en-valor (mismo patron que dedup_service.py: _InMemoryRedis no
soporta expire/ttl nativo) para no pegarle al IAM en cada evento de un uid
activo. Solo se cachean respuestas exitosas -- un fallo no se cachea, para
no enmascarar una recuperacion del provider.
"""
from __future__ import annotations

import json
import logging
import time

from app.scoring.iam_providers import get_iam_provider
from app.scoring.redis_state import IAM_CACHE_KEY_PREFIX, get_redis_client

logger = logging.getLogger("app.scoring.iam_service")

# Rol/departamento cambian poco -- evita una llamada HTTP por evento para un
# uid activo, y sigue siendo corto para que un dataset.json editado a mano
# durante una demo se refleje sin reiniciar nada del lado API.
IAM_CACHE_TTL_SECONDS = 1800


def _cache_key(uid: str) -> str:
    return f"scoring:{IAM_CACHE_KEY_PREFIX}{uid}"


def _get_cached(uid: str) -> tuple[str | None, str | None] | None:
    raw = get_redis_client().get(_cache_key(uid))
    if raw is None:
        return None
    data = json.loads(raw)
    if time.time() >= data["expires_at"]:
        return None
    return data["role"], data["department"]


def _store_cached(uid: str, role: str | None, department: str | None) -> None:
    payload = json.dumps({"expires_at": time.time() + IAM_CACHE_TTL_SECONDS, "role": role, "department": department})
    get_redis_client().set(_cache_key(uid), payload)


def resolver_rol_departamento(uid: str) -> tuple[str | None, str | None]:
    cached = _get_cached(uid)
    if cached is not None:
        return cached

    try:
        role, department = get_iam_provider().resolve(uid)
    except Exception as exc:
        logger.warning("iam_service: fallo consultando IAM provider uid=%r: %s", uid, exc)
        return None, None

    _store_cached(uid, role, department)
    return role, department

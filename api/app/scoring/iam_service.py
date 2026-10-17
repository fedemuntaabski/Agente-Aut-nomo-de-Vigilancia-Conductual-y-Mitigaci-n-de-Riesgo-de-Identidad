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
activo. Las fallas tambien se cachean, como (None, None), pero con un TTL
corto (IAM_FAIL_CACHE_TTL, default 60 s): con el provider caido, cada evento
pagaba el timeout; con un TTL corto, una recuperacion se nota en <=60 s.

IAM_PROVIDER=none (default, ver iam_providers.py): devuelve (None, None) sin
tocar cache ni provider.
"""
from __future__ import annotations

import json
import logging
import os
import time

from app.scoring import iam_providers
from app.scoring.iam_providers import get_iam_provider
from app.scoring.redis_state import IAM_CACHE_KEY_PREFIX, get_redis_client

logger = logging.getLogger("app.scoring.iam_service")

# Rol/departamento cambian poco -- evita una llamada HTTP por evento para un
# uid activo, y sigue siendo corto para que un dataset.json editado a mano
# durante una demo se refleje sin reiniciar nada del lado API.
IAM_CACHE_TTL_SECONDS = 1800
IAM_FAIL_CACHE_TTL_SECONDS = int(os.getenv("IAM_FAIL_CACHE_TTL", "60"))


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


def _store_cached(uid: str, role: str | None, department: str | None, ttl: float = IAM_CACHE_TTL_SECONDS) -> None:
    payload = json.dumps({"expires_at": time.time() + ttl, "role": role, "department": department})
    get_redis_client().set(_cache_key(uid), payload)


def resolver_rol_departamento(uid: str) -> tuple[str | None, str | None]:
    if not iam_providers.iam_habilitado():
        return None, None

    cached = _get_cached(uid)
    if cached is not None:
        return cached

    try:
        role, department = get_iam_provider().resolve(uid)
    except Exception as exc:
        logger.warning("iam_service: fallo consultando IAM provider uid=%r: %s", uid, exc)
        _store_cached(uid, None, None, IAM_FAIL_CACHE_TTL_SECONDS)
        return None, None

    _store_cached(uid, role, department)
    return role, department


# UEBA -> IAM: niveles en los que, ademas de escribir ueba_risk_level, se
# cierran las sesiones del usuario en el IAM. Sin evidencia empirica propia,
# mismo criterio de transparencia que el resto de constantes de este modulo.
NIVELES_REVOCAN_SESION = frozenset({"critico"})


def _sync_fail_key(uid: str) -> str:
    return f"scoring:{IAM_CACHE_KEY_PREFIX}sync_fail:{uid}"


def sincronizar_riesgo_iam(uid: str, nivel: str | None) -> bool:
    """Devuelve el nivel al IAM. True solo si quedo escrito en el IAM; False
    si no hay IAM, el IAM no conoce al uid o fallo -- el caller no marca el
    nivel como sincronizado (lo que muestra el dashboard es real) y vuelve a
    intentar en un evento posterior. Nunca levanta.

    Una falla (excepcion: IAM caido, timeout) se recuerda IAM_FAIL_CACHE_TTL
    por uid, igual que en resolver_rol_departamento: corre dentro de
    POST /eventos, y sin esto cada evento pagaba el timeout entero (~1 s
    medido, 2026-10-17). "uid desconocido" (False sin excepcion) no se cachea.
    ponytail: sin cache de "uid desconocido", agregarlo si hay muchos uids
    fuera del IAM."""
    if not iam_providers.iam_habilitado() or nivel is None:
        return False
    client = get_redis_client()
    raw = client.get(_sync_fail_key(uid))
    if raw is not None and time.time() < json.loads(raw)["expires_at"]:
        return False
    try:
        return bool(get_iam_provider().aplicar_riesgo(uid, nivel, nivel in NIVELES_REVOCAN_SESION))
    except Exception as exc:
        logger.warning("iam_service: fallo aplicando riesgo en IAM uid=%r nivel=%r: %s", uid, nivel, exc)
        client.set(_sync_fail_key(uid), json.dumps({"expires_at": time.time() + IAM_FAIL_CACHE_TTL_SECONDS}))
        return False

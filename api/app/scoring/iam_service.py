"""Eje 3 (b), ver docs/general/diagnostico_rnf13_hu15_iam_20260831.md: la API
(nunca el agente) resuelve rol/departamento de un uid consultando un IAM --
hoy `iam_mock/` (proceso propio, sin Docker), pensado para ser intercambiable
por un IdP real sin tocar el resto del pipeline (ver CLAUDE.md).

Mismo criterio best-effort que `notifications.py`: cualquier falla (timeout,
conexion, uid no encontrado, respuesta rara) devuelve (None, None) y nunca
levanta -- esto nunca debe bloquear ni degradar POST /eventos. `role` no es
feature de ningun modelo (confirmado por grep en features.py/isoforest_
service.py/lstm_service.py/hybrid_service.py) -- es enriquecimiento de
contexto puro.

Cache epoch-en-valor (mismo patron que dedup_service.py: _InMemoryRedis no
soporta expire/ttl nativo) para no pegarle al IAM en cada evento de un uid
activo. Solo se cachean respuestas exitosas -- un fallo no se cachea, para
no enmascarar una recuperacion del mock/IdP.
"""
from __future__ import annotations

import json
import logging
import os
import time

import requests

from app.scoring.redis_state import IAM_CACHE_KEY_PREFIX, get_redis_client

logger = logging.getLogger("app.scoring.iam_service")

IAM_MOCK_URL = os.getenv("IAM_MOCK_URL", "http://localhost:8002")
# Corto porque vive en el camino de scoring en caliente (no en notificaciones,
# donde SMTP_TIMEOUT_SEC/GEMINI_TIMEOUT_SEC pueden ser mas generosos) -- pero
# sigue siendo un mock local, no un tercero real.
IAM_TIMEOUT_SEC = 1.5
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
        resp = requests.get(f"{IAM_MOCK_URL}/Users/{uid}", timeout=IAM_TIMEOUT_SEC)
    except requests.RequestException as exc:
        logger.warning("iam_service: fallo de red consultando mock IAM uid=%r: %s", uid, exc)
        return None, None

    if resp.status_code != 200:
        logger.info("iam_service: uid=%r no resuelto por el mock IAM (status=%s)", uid, resp.status_code)
        return None, None

    try:
        data = resp.json()
        role = data.get("role")
        department = data.get("department")
    except (ValueError, AttributeError) as exc:
        logger.warning("iam_service: respuesta invalida del mock IAM uid=%r: %s", uid, exc)
        return None, None

    _store_cached(uid, role, department)
    return role, department

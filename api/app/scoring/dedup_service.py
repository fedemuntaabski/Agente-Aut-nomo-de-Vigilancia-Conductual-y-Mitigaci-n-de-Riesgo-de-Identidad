"""Deduplicacion server-side de POST /eventos (ver
docs/general/diagnostico_idempotencia_api.md, seccion 3, Opcion B).

Sin cambio de contrato: el hash se calcula sobre campos ya existentes del
evento (uid, time, type, params, location, role, isLocalIP) -- excluye `id`
(contador in-process del agente, se reinicia en cada arranque, no sirve para
identificar) y `uidType` (constante "name" siempre). Un duplicado exacto de
estos 7 campos devuelve la misma respuesta cacheada sin reprocesar.

Epoch-en-valor en vez de TTL nativo de Redis, mismo patron que
notif_cooldown_activo/marcar_notif_cooldown (redis_state.py): el stand-in en
memoria (_InMemoryRedis) no soporta expire/ttl, y esto funciona igual contra
ambos clientes.
"""
from __future__ import annotations

import hashlib
import json
import time

from app.scoring.redis_state import DEDUP_KEY_PREFIX, get_redis_client

# 6h = 2x DEFAULT_BUFFER_TTL_HOURS del agente (agent/config.py), margen para
# cubrir el peor caso de un evento reintentado justo antes de que venza su
# propio TTL de buffer.
DEDUP_TTL_SECONDS = 6 * 3600

CAMPOS_HASH = ("uid", "time", "type", "params", "location", "role", "isLocalIP")


def _dedup_key(hash_hex: str) -> str:
    return f"scoring:{DEDUP_KEY_PREFIX}{hash_hex}"


def compute_event_hash(event: dict) -> str:
    canonical = json.dumps({k: event.get(k) for k in CAMPOS_HASH}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def get_cached_response(hash_hex: str) -> dict | None:
    raw = get_redis_client().get(_dedup_key(hash_hex))
    if raw is None:
        return None
    data = json.loads(raw)
    if time.time() >= data["expires_at"]:
        return None
    return data["response"]


def store_response(hash_hex: str, response: dict) -> None:
    payload = json.dumps({"expires_at": time.time() + DEDUP_TTL_SECONDS, "response": response})
    # `ex`: TTL nativo en Redis real (sin esto las claves nunca se borraban).
    # El epoch-en-valor sigue siendo la verdad para el stand-in en memoria.
    get_redis_client().set(_dedup_key(hash_hex), payload, ex=DEDUP_TTL_SECONDS + 60)

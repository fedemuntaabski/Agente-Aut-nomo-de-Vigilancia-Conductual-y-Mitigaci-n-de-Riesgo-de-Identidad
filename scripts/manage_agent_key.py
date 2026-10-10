"""scripts/manage_agent_key.py

Aprovisionamiento de keys por-agente (RF 2.3, Iteracion 2, Prerequisito 3).
Herramienta CLI, no endpoint admin -- mismo criterio que
scripts/backfill_hash_chain.py / scripts/verify_hash_chain.py: scripts/ no
importa api/, conexion propia a Postgres y Redis.

Redis (scoring:agent_key:{sha256_hex(key)} -> JSON {agent_id, uids, enabled,
created_at, label}) es la unica fuente de verdad para el lookup en caliente
que hace app.scoring.auth.require_agent_key -- este script solo escribe ahi
y loguea el alta/revocacion en la tabla Postgres historial_agent_keys
(migracion 008_create_historial_agent_keys.sql). La key en claro nunca se
persiste, solo su hash; se imprime UNA sola vez al darla de alta para que el
operador la copie a la env var SCORING_AGENT_KEY del host correspondiente
(esa env var sigue existiendo del lado agente, agent/config.py, pero ahora
guarda una key individual por host en vez de la global compartida).

`--uid` (obligatorio, repetible) fija los usuarios vigilados para los que la
key puede mandar eventos y confirmaciones: la API rechaza con 403 un evento
con otro `params.agent_id` u otro `uid` (C2 §2). Las keys dadas de alta antes
de esto no tienen `uids` y la API las rechaza: hay que volver a darlas de alta.

Uso:
    python scripts/manage_agent_key.py alta <agent_id> --uid U [--uid U2] [--label L] [--actor A]
    python scripts/manage_agent_key.py revocar <agent_id> [--actor A]
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

import redis
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool

REPO_DIR = Path(__file__).resolve().parent.parent
load_dotenv(REPO_DIR / ".env")
SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL")
# 127.0.0.1, no "localhost" (Windows resuelve localhost lento, ver CLAUDE.md)
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
AGENT_KEY_REDIS_PREFIX = "scoring:agent_key:"


def get_engine() -> Engine:
    """Conexion minima de un solo uso. No reutiliza history_store.get_engine()
    (scripts/ no importa api/) -- mismo criterio que backfill_hash_chain.py."""
    if not SUPABASE_DB_URL:
        raise RuntimeError("SUPABASE_DB_URL no configurada (.env)")
    return create_engine(SUPABASE_DB_URL, poolclass=NullPool, connect_args={"connect_timeout": 10})


def get_redis() -> redis.Redis:
    """Conexion propia a Redis -- no reutiliza app.scoring.redis_state.
    get_redis_client() (scripts/ no importa api/), mismo REDIS_URL/default
    que ese modulo."""
    return redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=5)


def _log_historial(agent_id: str, key_hash: str, accion: str, actor: str | None) -> None:
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO historial_agent_keys (agent_id, key_hash, accion, actor) "
                "VALUES (:agent_id, :key_hash, :accion, :actor)"
            ),
            {"agent_id": agent_id, "key_hash": key_hash, "accion": accion, "actor": actor},
        )
    engine.dispose()


def alta(agent_id: str, uids: list[str], label: str | None, actor: str | None) -> None:
    raw_key = secrets.token_urlsafe(32)
    key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    entry = {
        "agent_id": agent_id,
        "uids": uids,
        "enabled": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "label": label,
    }

    r = get_redis()
    r.set(f"{AGENT_KEY_REDIS_PREFIX}{key_hash}", json.dumps(entry))

    _log_historial(agent_id, key_hash, "alta", actor or getpass.getuser())

    print(f"Agent key provisionada para agent_id={agent_id!r}, uids={uids!r}.")
    print(f"key_hash={key_hash}")
    print()
    print("KEY EN CLARO (se muestra una sola vez, no se puede recuperar despues):")
    print(f"  {raw_key}")
    print()
    print(f"Copiar a la env var SCORING_AGENT_KEY del host de agent_id={agent_id!r}.")


def revocar(agent_id: str, actor: str | None) -> None:
    r = get_redis()
    matches = []
    for redis_key in r.scan_iter(match=f"{AGENT_KEY_REDIS_PREFIX}*"):
        raw = r.get(redis_key)
        if not raw:
            continue
        entry = json.loads(raw)
        if entry.get("agent_id") == agent_id and entry.get("enabled"):
            matches.append((redis_key, entry))

    if not matches:
        print(f"No se encontro ninguna agent key HABILITADA para agent_id={agent_id!r}.")
        sys.exit(1)

    for redis_key, entry in matches:
        entry["enabled"] = False
        r.set(redis_key, json.dumps(entry))
        key_hash = redis_key[len(AGENT_KEY_REDIS_PREFIX):]
        _log_historial(agent_id, key_hash, "revocacion", actor or getpass.getuser())
        print(f"Revocada: agent_id={agent_id!r} key_hash={key_hash}")

    print(f"{len(matches)} key(s) revocada(s) para agent_id={agent_id!r}.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="comando", required=True)

    p_alta = sub.add_parser("alta", help="Provisionar una nueva agent key")
    p_alta.add_argument("agent_id")
    p_alta.add_argument("--uid", action="append", required=True, dest="uids",
                        help="uid vigilado que la key puede reportar (repetible)")
    p_alta.add_argument("--label", default=None)
    p_alta.add_argument("--actor", default=None)

    p_revocar = sub.add_parser("revocar", help="Revocar la(s) agent key(s) habilitada(s) de un agent_id")
    p_revocar.add_argument("agent_id")
    p_revocar.add_argument("--actor", default=None)

    args = parser.parse_args(argv)
    if args.comando == "alta":
        alta(args.agent_id, args.uids, args.label, args.actor)
    elif args.comando == "revocar":
        revocar(args.agent_id, args.actor)


if __name__ == "__main__":
    main()

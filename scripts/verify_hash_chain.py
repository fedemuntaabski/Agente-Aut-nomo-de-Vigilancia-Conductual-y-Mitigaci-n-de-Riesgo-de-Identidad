"""scripts/verify_hash_chain.py

Recorre eventos_crudos por uid, id ASC, recalcula la cadena hash completa
de forma independiente (mismo algoritmo exacto que el trigger
eventos_crudos_hash_chain() y que scripts/backfill_hash_chain.py) y la
compara contra row_hash/prev_hash almacenados. Herramienta de
auditoria/diagnostico -- no un endpoint de la API (ver
docs/general/relevamiento_hash_chain.md, seccion 6).

Ante la primera discrepancia de un uid, TODO lo que sigue en esa cadena
(por id ASC) se reporta "no verificable" -- no se asume que el resto de la
cadena despues de una ruptura sigue siendo valido.

Exit code no-cero si se encuentra al menos una discrepancia en cualquier
uid (utilizable en un chequeo automatizado).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.pool import NullPool

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backfill_hash_chain import GENESIS_HASH, compute_row_hash  # noqa: E402

REPO_DIR = Path(__file__).resolve().parent.parent
load_dotenv(REPO_DIR / ".env")
SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL")


def get_engine() -> Engine:
    if not SUPABASE_DB_URL:
        raise RuntimeError("SUPABASE_DB_URL no configurada (.env)")
    return create_engine(SUPABASE_DB_URL, poolclass=NullPool, connect_args={"connect_timeout": 10})


def verify_uid(conn: Connection, uid: str) -> list[str]:
    rows = conn.execute(
        text(
            """
            SELECT id, ts::text AS ts_text, tipo_evento, payload::text AS payload_text,
                   created_at::text AS created_at_text, row_hash, prev_hash
            FROM eventos_crudos
            WHERE uid = :uid
            ORDER BY id ASC
            """
        ),
        {"uid": uid},
    ).mappings().all()

    errors: list[str] = []
    prev_hash = GENESIS_HASH
    broken = False
    for row in rows:
        if broken:
            errors.append(f"{uid} id={row['id']}: no verificable (posterior a una ruptura)")
            continue

        expected_prev = prev_hash
        expected_row_hash = compute_row_hash(
            row["id"], row["created_at_text"], uid, row["ts_text"], row["tipo_evento"],
            row["payload_text"], expected_prev,
        )
        if row["prev_hash"] != expected_prev or row["row_hash"] != expected_row_hash:
            errors.append(
                f"{uid} id={row['id']}: RUPTURA -- prev_hash almacenado={row['prev_hash']!r} "
                f"esperado={expected_prev!r}; row_hash almacenado={row['row_hash']!r} "
                f"esperado={expected_row_hash!r}"
            )
            broken = True
            continue
        prev_hash = row["row_hash"]
    return errors


def main() -> None:
    engine = get_engine()
    all_errors: list[str] = []
    with engine.connect() as conn:
        uids = [r[0] for r in conn.execute(text("SELECT DISTINCT uid FROM eventos_crudos ORDER BY uid")).all()]
        for uid in uids:
            errors = verify_uid(conn, uid)
            status = "OK" if not errors else "FALLO"
            print(f"[{status}] {uid}")
            for e in errors:
                print(f"    {e}")
            all_errors.extend(errors)
    engine.dispose()

    print()
    if all_errors:
        print(f"FALLO: {len(all_errors)} discrepancia(s) en {len(uids)} uid(s) revisado(s)")
        sys.exit(1)
    print(f"Verificacion OK: cadena hash intacta en los {len(uids)} uid(s).")


if __name__ == "__main__":
    main()

"""scripts/backfill_hash_chain.py

One-time backfill: calcula row_hash/prev_hash retroactivo para las filas de
eventos_crudos insertadas antes de que existiera el trigger
trg_eventos_crudos_hash_chain (migracion
api/app/scoring/sql/007_add_hash_chain_eventos_crudos.sql). Mismo algoritmo
exacto que el trigger (mismo orden de campos, mismo delimitador '|', mismo
hash genesis) -- debe dar el mismo resultado que si esas filas se hubieran
insertado con el trigger activo desde el principio.

Idempotente: recalcula la cadena completa de cada uid desde el hash
genesis en cada corrida y sobreescribe row_hash/prev_hash -- correrlo dos
veces da el mismo resultado. UPDATE de filas existentes no dispara el
trigger BEFORE INSERT (Postgres nunca dispara triggers BEFORE INSERT en un
UPDATE) -- sin conflicto con el trigger ya instalado, no hace falta
deshabilitarlo.

Ver docs/general/relevamiento_hash_chain.md (diseno) y
docs/general/hash_chain_eventos_crudos_implementacion.md (resultado real de
esta corrida).
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.pool import NullPool

REPO_DIR = Path(__file__).resolve().parent.parent
load_dotenv(REPO_DIR / ".env")
SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL")

# Debe coincidir con repeat('0', 64) en el trigger (007_add_hash_chain_
# eventos_crudos.sql) y con GENESIS_HASH de scripts/verify_hash_chain.py.
GENESIS_HASH = "0" * 64


def get_engine() -> Engine:
    """Conexion minima de un solo uso. No reutiliza history_store.get_engine()
    (scripts/ no importa api/) -- mismo criterio que export_clue_combinado.py."""
    if not SUPABASE_DB_URL:
        raise RuntimeError("SUPABASE_DB_URL no configurada (.env)")
    return create_engine(SUPABASE_DB_URL, poolclass=NullPool, connect_args={"connect_timeout": 10})


def compute_row_hash(
    id_: int,
    created_at_text: str,
    uid: str,
    ts_text: str,
    tipo_evento: str,
    payload_text: str,
    prev_hash: str,
) -> str:
    """Mismo algoritmo que eventos_crudos_hash_chain() (trigger plpgsql):
    sha256(id | created_at | uid | ts | tipo_evento | payload::text | prev_hash).
    ts_text/created_at_text deben venir de un cast ::text hecho del lado SQL
    (nunca reformateados con datetime de Python), para garantizar el mismo
    string que ve el trigger."""
    joined = "|".join([str(id_), created_at_text, uid, ts_text, tipo_evento, payload_text, prev_hash])
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


def backfill_uid(conn: Connection, uid: str) -> tuple[int, str]:
    rows = conn.execute(
        text(
            """
            SELECT id, ts::text AS ts_text, tipo_evento, payload::text AS payload_text,
                   created_at::text AS created_at_text
            FROM eventos_crudos
            WHERE uid = :uid
            ORDER BY id ASC
            """
        ),
        {"uid": uid},
    ).mappings().all()

    prev_hash = GENESIS_HASH
    for row in rows:
        row_hash = compute_row_hash(
            row["id"], row["created_at_text"], uid, row["ts_text"], row["tipo_evento"],
            row["payload_text"], prev_hash,
        )
        conn.execute(
            text("UPDATE eventos_crudos SET row_hash = :rh, prev_hash = :ph WHERE id = :id"),
            {"rh": row_hash, "ph": prev_hash, "id": row["id"]},
        )
        prev_hash = row_hash
    return len(rows), prev_hash


def main() -> None:
    engine = get_engine()
    with engine.begin() as conn:
        uids = [r[0] for r in conn.execute(text("SELECT DISTINCT uid FROM eventos_crudos ORDER BY uid")).all()]
        print(f"Backfill de {len(uids)} uid(s)...")
        total_filas = 0
        for uid in uids:
            count, final_hash = backfill_uid(conn, uid)
            total_filas += count
            print(f"  {uid}: {count} fila(s), hash final={final_hash}")
    engine.dispose()
    print(f"Backfill completo. {total_filas} fila(s) actualizadas en {len(uids)} uid(s).")


if __name__ == "__main__":
    main()

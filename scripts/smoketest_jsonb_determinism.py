"""scripts/smoketest_jsonb_determinism.py

Smoke test de un solo uso (rama feature/hash-chain-eventos-crudos, ver
docs/general/relevamiento_hash_chain.md, seccion 4): confirma que
`payload::text` leido de `eventos_crudos` es bit-identico para el mismo
contenido logico insertado con dos ordenes de keys distintos en el dict
Python. El diseno del hash chain depende de este supuesto (`payload` es
JSONB, Postgres normaliza el orden de keys al almacenar -- si esto fuera
falso, el hash divergiria entre trigger/backfill/verify sin que hubiera
edicion real de datos).

Corre dentro de una transaccion que SIEMPRE hace rollback: no persiste
ninguna fila en `eventos_crudos` (tabla real que alimenta el pipeline de
reentrenamiento via export_clue_combinado.py -- no se debe contaminar con
datos de prueba).
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

REPO_DIR = Path(__file__).resolve().parent.parent
load_dotenv(REPO_DIR / ".env")
SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL")

TEST_UID = "smoketest-jsonbdet-nunca-persistido"


def main() -> None:
    if not SUPABASE_DB_URL:
        raise RuntimeError("SUPABASE_DB_URL no configurada (.env)")

    payload_a = {"path": "C:/demo/x.txt", "process": "notepad.exe", "z": 1, "a": 2}
    payload_b = {"a": 2, "z": 1, "process": "notepad.exe", "path": "C:/demo/x.txt"}
    assert json.dumps(payload_a) != json.dumps(payload_b), (
        "las dos serializaciones Python ya eran iguales -- ajustar el payload de prueba"
    )

    engine = create_engine(SUPABASE_DB_URL, poolclass=NullPool, connect_args={"connect_timeout": 10})
    now = datetime.now(timezone.utc)

    with engine.connect() as conn:
        conn.execute(
            text(
                "INSERT INTO eventos_crudos (uid, ts, tipo_evento, payload) "
                "VALUES (:uid, :ts, 'smoketest', :payload)"
            ),
            {"uid": TEST_UID, "ts": now, "payload": json.dumps(payload_a)},
        )
        conn.execute(
            text(
                "INSERT INTO eventos_crudos (uid, ts, tipo_evento, payload) "
                "VALUES (:uid, :ts, 'smoketest', :payload)"
            ),
            {"uid": TEST_UID, "ts": now, "payload": json.dumps(payload_b)},
        )
        rows = conn.execute(
            text("SELECT payload::text FROM eventos_crudos WHERE uid = :uid ORDER BY id"),
            {"uid": TEST_UID},
        ).all()
        conn.rollback()  # nunca persiste -- ver docstring del modulo

    engine.dispose()

    assert len(rows) == 2, f"esperaba 2 filas dentro de la transaccion, obtuve {len(rows)}"
    text_a, text_b = rows[0][0], rows[1][0]
    print(f"payload::text (orden A): {text_a}")
    print(f"payload::text (orden B): {text_b}")

    if text_a == text_b:
        print("OK: payload::text es bit-identico independientemente del orden de keys en Python.")
    else:
        print("FALLO: payload::text DIFIERE segun el orden de keys -- el supuesto del hash chain es FALSO.")
        sys.exit(1)


if __name__ == "__main__":
    main()

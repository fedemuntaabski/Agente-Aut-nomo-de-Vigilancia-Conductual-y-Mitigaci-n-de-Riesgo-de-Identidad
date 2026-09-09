"""Microbenchmark aislado del trigger de hash chain sobre eventos_crudos
(migracion 007, ver docs/general/relevamiento_hash_chain.md).

Mide el overhead que agrega trg_eventos_crudos_hash_chain (pg_advisory_xact_lock
+ SELECT indexado + digest sha256) INSERT-por-INSERT, contra Postgres local, sin
pasar por la API ni por RTT de red hacia Supabase -- aisla el hallazgo 1.1 del
diagnostico de pool_size/max_overflow (docs/general/preguntas_abiertas_migracion_
aws_20260905.md).

No toca history_store.py ni el pool. No corre contra Supabase real -- guardrail
explicito abajo.

Uso (contra un Postgres de prueba local, con 005 y 007 ya aplicadas):
    SUPABASE_DB_URL="postgresql://postgres:test@localhost:5433/postgres" \
        python scripts/ensayo_trigger_hash_chain.py --n 200
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
import uuid
from datetime import datetime, timezone

from sqlalchemy import create_engine, text

SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL")

TRIGGER_NAME = "trg_eventos_crudos_hash_chain"


def _guardrail(url: str) -> None:
    """No correr esto por error contra Supabase real: DISABLE TRIGGER +
    TRUNCATE en una tabla de produccion seria destructivo."""
    if "supabase.co" in url:
        sys.exit(
            "SUPABASE_DB_URL apunta a supabase.co -- este script hace DISABLE "
            "TRIGGER y TRUNCATE sobre eventos_crudos, nunca contra produccion. "
            "Apuntalo a un Postgres de prueba local (ver plan de la sesion)."
        )


def _insertar_lote(conn, n: int, uid: str) -> list[float]:
    tiempos: list[float] = []
    for i in range(n):
        payload = {"id": i, "type": "file_written", "params": {"path": f"bench_{i}.dat"}}
        inicio = time.perf_counter()
        conn.execute(
            text(
                """
                INSERT INTO eventos_crudos (uid, ts, tipo_evento, payload)
                VALUES (:uid, :ts, :tipo_evento, :payload)
                """
            ),
            {
                "uid": uid,
                "ts": datetime.now(timezone.utc),
                "tipo_evento": "file_written",
                "payload": json.dumps(payload),
            },
        )
        tiempos.append((time.perf_counter() - inicio) * 1000)  # ms
    return tiempos


def _resumen(tiempos: list[float]) -> dict[str, float]:
    ordenados = sorted(tiempos)
    p95_idx = max(0, int(len(ordenados) * 0.95) - 1)
    return {
        "n": len(tiempos),
        "mean_ms": statistics.mean(tiempos),
        "p50_ms": statistics.median(tiempos),
        "p95_ms": ordenados[p95_idx],
        "max_ms": max(tiempos),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=200, help="inserts por fase (trigger off / trigger on)")
    args = parser.parse_args()

    if not SUPABASE_DB_URL:
        sys.exit("SUPABASE_DB_URL no esta seteada -- apuntala al Postgres de prueba local.")
    _guardrail(SUPABASE_DB_URL)

    engine = create_engine(SUPABASE_DB_URL, pool_size=1, max_overflow=0, connect_args={"connect_timeout": 3})
    uid_test = f"bench-trigger-{uuid.uuid4().hex[:8]}"

    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE eventos_crudos DISABLE TRIGGER {TRIGGER_NAME}"))
    print(f"Fase A (trigger OFF): insertando {args.n} filas, uid={uid_test}...")
    with engine.begin() as conn:
        tiempos_off = _insertar_lote(conn, args.n, uid_test)

    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE eventos_crudos ENABLE TRIGGER {TRIGGER_NAME}"))
    print(f"Fase B (trigger ON): insertando {args.n} filas, uid={uid_test}...")
    with engine.begin() as conn:
        tiempos_on = _insertar_lote(conn, args.n, uid_test)

    with engine.begin() as conn:
        conn.execute(text("DELETE FROM eventos_crudos WHERE uid = :uid"), {"uid": uid_test})

    resumen_off = _resumen(tiempos_off)
    resumen_on = _resumen(tiempos_on)
    delta_mean = resumen_on["mean_ms"] - resumen_off["mean_ms"]
    delta_p95 = resumen_on["p95_ms"] - resumen_off["p95_ms"]

    print("\n--- Fase A: trigger OFF ---")
    print(resumen_off)
    print("\n--- Fase B: trigger ON ---")
    print(resumen_on)
    print(f"\nOverhead del trigger -- mean: {delta_mean:.3f} ms, p95: {delta_p95:.3f} ms")

    resultado = {
        "n": args.n,
        "trigger_off": resumen_off,
        "trigger_on": resumen_on,
        "overhead_mean_ms": delta_mean,
        "overhead_p95_ms": delta_p95,
    }
    out_dir = os.getenv("ENSAYO_OUT_DIR", ".")
    out_path = os.path.join(out_dir, "ensayo_trigger_hash_chain_resultado.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(resultado, f, indent=2)
    print(f"\nResultado guardado en {os.path.abspath(out_path)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

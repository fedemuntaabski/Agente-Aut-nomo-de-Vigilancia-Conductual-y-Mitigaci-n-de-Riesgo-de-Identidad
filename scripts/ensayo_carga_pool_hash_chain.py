"""Ensayo de carga sobre el pool Postgres de history_store.py (pool_size=2,
max_overflow=3, history_store.py:51-57) con el trigger de hash chain activo
(migracion 007).

Precedente: scripts/ensayo_concurrencia_redis.py mide contencion de Redis
(RNF-07) contra el MISMO uid. Este script mide agotamiento del pool de
Postgres -- por eso usa un uid DISTINTO por request (el lock del trigger es
per-uid, compartir uid mediria contencion del lock, no del pool).

Dato de diseno importante: write_evento_crudo() (history_store.py:411-425)
traga excepciones -- si el pool se agota, el request NO falla con 5xx, el
worker HTTP queda bloqueado hasta pool_timeout (default SQLAlchemy 30s, no
overrideado en get_engine()) y el evento se procesa igual sin persistir en
eventos_crudos. La senal real de saturacion es latencia trepando + el
contador errores_postgres_total (expuesto en GET /health), no el status code.

Requiere la API ya corriendo (uvicorn app.scoring.main:app --port 8001, un
solo proceso, sin --workers -- asi corre hoy) contra un Postgres de PRUEBA
con 005+007 aplicadas. No corre nada contra Supabase real.

Uso:
    SCORING_ADMIN_KEY=... python scripts/ensayo_carga_pool_hash_chain.py \
        --niveles 1,2,3,5,8,12,20
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import statistics
import sys
import time
import uuid
from datetime import datetime, timezone

import requests

# 127.0.0.1, no "localhost" (Windows resuelve localhost lento, ver CLAUDE.md)
API_URL = os.getenv("SCORING_API_URL", "http://127.0.0.1:8001")
ADMIN_KEY = os.getenv("SCORING_ADMIN_KEY")
if not ADMIN_KEY:
    sys.exit("SCORING_ADMIN_KEY no esta seteada -- este script necesita la key de admin real, no hay fallback.")

HEADERS = {"X-API-Key": ADMIN_KEY}


def disparar_evento(run_id: str, nivel: int, idx: int) -> tuple[float, int | str]:
    uid = f"carga-pool-{run_id}-{nivel}-{idx}"
    payload = {
        "id": idx,
        "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "uid": uid,
        "uidType": "name",
        "type": "file_written",
        "params": {"path": f"carga_pool_{idx}.dat"},
        "isLocalIP": True,
    }
    inicio = time.perf_counter()
    try:
        with requests.Session() as session:
            resp = session.post(f"{API_URL}/eventos", json=payload, headers=HEADERS, timeout=35)
            latencia_ms = (time.perf_counter() - inicio) * 1000
            return latencia_ms, resp.status_code
    except requests.RequestException as exc:
        latencia_ms = (time.perf_counter() - inicio) * 1000
        return latencia_ms, f"EXC:{exc.__class__.__name__}"


def leer_errores_postgres() -> int | None:
    try:
        resp = requests.get(f"{API_URL}/health", headers=HEADERS, timeout=10)
        resp.raise_for_status()
        return resp.json().get("errores_postgres_total")
    except requests.RequestException:
        return None


def _resumen_latencias(latencias: list[float]) -> dict[str, float]:
    ordenadas = sorted(latencias)
    p95_idx = max(0, int(len(ordenadas) * 0.95) - 1)
    return {
        "mean_ms": statistics.mean(latencias),
        "p50_ms": statistics.median(latencias),
        "p95_ms": ordenadas[p95_idx],
        "max_ms": max(latencias),
    }


def correr_nivel(run_id: str, nivel: int) -> dict:
    errores_antes = leer_errores_postgres()
    resultados: list[tuple[float, int | str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=nivel) as pool:
        futures = [pool.submit(disparar_evento, run_id, nivel, i) for i in range(nivel)]
        for fut in concurrent.futures.as_completed(futures):
            resultados.append(fut.result())
    errores_despues = leer_errores_postgres()

    latencias = [lat for lat, _ in resultados]
    fallidos = [(lat, s) for lat, s in resultados if s != 200]
    delta_errores = None
    if errores_antes is not None and errores_despues is not None:
        delta_errores = errores_despues - errores_antes

    resumen = _resumen_latencias(latencias)
    fila = {
        "nivel": nivel,
        "n": nivel,
        "ok": nivel - len(fallidos),
        "fallidos": len(fallidos),
        **resumen,
        "delta_errores_postgres_total": delta_errores,
    }
    print(
        f"nivel={nivel:>3}  ok={fila['ok']:>3}/{nivel:<3}  "
        f"mean={resumen['mean_ms']:>7.1f}ms  p50={resumen['p50_ms']:>7.1f}ms  "
        f"p95={resumen['p95_ms']:>7.1f}ms  max={resumen['max_ms']:>7.1f}ms  "
        f"delta_errores_postgres={delta_errores}"
    )
    return fila


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--niveles", default="1,2,3,5,8,12,20", help="niveles de concurrencia, separados por coma")
    args = parser.parse_args()

    niveles = [int(n) for n in args.niveles.split(",")]
    run_id = uuid.uuid4().hex[:8]

    print(f"run_id={run_id}  API={API_URL}  niveles={niveles}\n")

    filas: list[dict] = []
    saturaciones_consecutivas = 0
    for nivel in niveles:
        fila = correr_nivel(run_id, nivel)
        filas.append(fila)

        saturado = (fila["delta_errores_postgres_total"] or 0) > 0 or fila["p95_ms"] >= 25000
        if saturado:
            saturaciones_consecutivas += 1
        else:
            saturaciones_consecutivas = 0

        if saturaciones_consecutivas >= 3:
            print(f"\nCorte anticipado: 3 niveles consecutivos con senal de saturacion (desde nivel={nivel}).")
            break

    out_dir = os.getenv("ENSAYO_OUT_DIR", ".")
    out_path = os.path.join(out_dir, "ensayo_carga_pool_hash_chain_resultado.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"run_id": run_id, "niveles": filas}, f, indent=2)
    print(f"\nResultado guardado en {os.path.abspath(out_path)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

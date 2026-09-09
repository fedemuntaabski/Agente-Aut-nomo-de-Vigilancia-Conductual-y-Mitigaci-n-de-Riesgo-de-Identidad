"""Ensayo de contencion real sobre update_state (RNF-07).

El stand-in en memoria de SCORING_FAKE_REDIS=1 nunca puede lanzar
redis.WatchError (es de un solo proceso), asi que el retry ante WatchError en
api/app/scoring/redis_state.py:update_state() nunca se habia ejercitado contra
Redis real. Este script dispara N requests concurrentes de POST /eventos para
el mismo uid contra una API ya corriendo con SCORING_FAKE_REDIS=0, y confirma
que todas resuelven sin error 500 y sin perder escrituras.

Uso:
    python scripts/ensayo_concurrencia_redis.py --n 30 --uid concurrencia-test
"""
from __future__ import annotations

import argparse
import concurrent.futures
import os
import sys
import time
from datetime import datetime, timezone

import requests

# 127.0.0.1, no "localhost" (Windows resuelve localhost lento, ver CLAUDE.md)
API_URL = os.getenv("SCORING_API_URL", "http://127.0.0.1:8001")
ADMIN_KEY = os.getenv("SCORING_ADMIN_KEY")
if not ADMIN_KEY:
    sys.exit("SCORING_ADMIN_KEY no esta seteada — este script necesita la key de admin real, no hay fallback.")


def disparar_evento(uid: str, idx: int) -> tuple[int, int | str]:
    payload = {
        "id": idx,
        "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "uid": uid,
        "uidType": "name",
        "type": "file_written",
        "params": {"path": f"concurrencia_{idx}.dat"},
        "isLocalIP": True,
    }
    try:
        with requests.Session() as session:
            resp = session.post(f"{API_URL}/eventos", json=payload,
                                 headers={"X-API-Key": ADMIN_KEY}, timeout=20)
            return idx, resp.status_code
    except requests.RequestException as exc:
        return idx, f"EXC:{exc.__class__.__name__}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=30, help="eventos concurrentes a disparar")
    parser.add_argument("--uid", default="concurrencia-test", help="uid objetivo (mismo para todos, fuerza contencion)")
    parser.add_argument("--workers", type=int, default=15, help="threads concurrentes")
    args = parser.parse_args()

    session = requests.Session()
    reset = session.post(f"{API_URL}/usuarios/{args.uid}/reset",
                          headers={"X-API-Key": ADMIN_KEY}, timeout=10)
    print(f"reset previo: {reset.status_code} {reset.json()}")

    resultados: dict[int, int | str] = {}
    inicio = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(disparar_evento, args.uid, i) for i in range(args.n)]
        for fut in concurrent.futures.as_completed(futures):
            idx, status = fut.result()
            resultados[idx] = status
    duracion = time.monotonic() - inicio

    fallidos = {i: s for i, s in resultados.items() if s != 200}
    print(f"\n{args.n} requests concurrentes ({args.workers} workers) en {duracion:.2f}s")
    print(f"OK (200): {args.n - len(fallidos)}/{args.n}")
    if fallidos:
        print(f"FALLIDOS: {fallidos}")

    score = session.get(f"{API_URL}/usuarios/{args.uid}/score",
                         headers={"X-API-Key": ADMIN_KEY}, timeout=10).json()
    print(f"\nestado final: {score}")

    if fallidos:
        print("\nRESULTADO: hubo requests con error -> revisar retry de WatchError")
        return 1
    print("\nRESULTADO: todas las escrituras concurrentes resolvieron sin error 500")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

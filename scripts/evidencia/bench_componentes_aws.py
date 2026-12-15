"""Tiempo de ida y vuelta a Redis (Upstash) y a Postgres (Supabase), solo lectura.

Se corre en la EC2 (lee REDIS_URL y SUPABASE_DB_URL de /etc/scoring/config.env) y
en la PC (lee .env de la raiz) para comparar. No escribe en ningun servicio y no
imprime credenciales: solo el host de cada servicio.

    python bench_componentes_aws.py --env /etc/scoring/config.env --n 50
    python scripts/evidencia/bench_componentes_aws.py --env .env --n 50 --out salida.json
"""
from __future__ import annotations

import argparse
import json
import platform
import socket
import statistics
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import psycopg2
import redis


def leer_env(ruta: str) -> dict[str, str]:
    out = {}
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            k, v = linea.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def pct(sorted_ms: list[float], q: float) -> float:
    return sorted_ms[min(len(sorted_ms) - 1, max(0, int(round(q / 100 * len(sorted_ms) + 0.5)) - 1))]


def medir(fn, n: int, warmup: int = 5) -> dict:
    for _ in range(warmup):
        fn()
    ms = []
    for _ in range(n):
        t0 = time.perf_counter()
        fn()
        ms.append((time.perf_counter() - t0) * 1000)
    s = sorted(ms)
    return {"n": n, "media": round(statistics.fmean(s), 1), "p50": round(pct(s, 50), 1),
            "p95": round(pct(s, 95), 1), "max": round(s[-1], 1), "min": round(s[0], 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", required=True)
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    env = leer_env(a.env)
    redis_url, pg_url = env["REDIS_URL"], env["SUPABASE_DB_URL"]
    r_host, r_port = urlparse(redis_url).hostname, urlparse(redis_url).port or 6379
    p_host, p_port = urlparse(pg_url).hostname, urlparse(pg_url).port or 5432

    def tcp(host, port):
        def f():
            s = socket.create_connection((host, port), timeout=10)
            s.close()
        return f

    r = redis.Redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=10)
    clave = "scoring:config:umbrales"
    pg = psycopg2.connect(pg_url, connect_timeout=10)
    pg.autocommit = True
    cur = pg.cursor()

    def pg_select1():
        cur.execute("SELECT 1")
        cur.fetchone()

    def pg_count():
        cur.execute("SELECT COUNT(*) FROM eventos_crudos")
        cur.fetchone()

    def pg_nueva():
        c = psycopg2.connect(pg_url, connect_timeout=10)
        c.autocommit = True
        k = c.cursor()
        k.execute("SELECT 1")
        k.fetchone()
        c.close()

    def redis_nueva():
        x = redis.Redis.from_url(redis_url, socket_connect_timeout=10)
        x.ping()
        x.close()

    resultado = {
        "condiciones": {
            "inicio_utc": datetime.now(timezone.utc).isoformat(), "host_ejecucion": platform.node(),
            "so": platform.platform(), "python": platform.python_version(),
            "redis_host": r_host, "postgres_host": p_host, "n": a.n,
            "redis_clave_get": clave, "redis_existe_clave": bool(r.exists(clave)),
        },
        "tcp_connect_ms": {"redis": medir(tcp(r_host, r_port), a.n), "postgres": medir(tcp(p_host, p_port), a.n)},
        "redis_ms": {
            "ping_conexion_reutilizada": medir(r.ping, a.n),
            "get_conexion_reutilizada": medir(lambda: r.get(clave), a.n),
            "conexion_nueva_mas_ping": medir(redis_nueva, a.n),
        },
        "postgres_ms": {
            "select1_conexion_reutilizada": medir(pg_select1, a.n),
            "count_eventos_crudos_reutilizada": medir(pg_count, a.n),
            "conexion_nueva_mas_select1": medir(pg_nueva, a.n),
        },
    }
    pg.close()
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(resultado, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    main()

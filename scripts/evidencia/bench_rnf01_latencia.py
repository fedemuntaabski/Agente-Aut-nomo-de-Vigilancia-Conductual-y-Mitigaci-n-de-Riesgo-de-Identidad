"""RNF-01: latencia extremo a extremo de POST /eventos (HTTP real, 127.0.0.1).

Por defecto levanta su propia API (uvicorn :8001, Redis fake, sin Postgres:
SUPABASE_DB_URL vacia -> eventos_crudos es best-effort y no escribe nada).
Con --no-spawn usa una API ya corriendo (keys por env SCORING_ADMIN_KEY).
--redis-real NO fuerza Redis fake: usa el REDIS_URL del .env. Solo si se pasa
explicitamente.

    python scripts/evidencia/bench_rnf01_latencia.py --camino iso --out scripts/evidencia/bench_rnf01_resultado_iso_20261115.json
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psutil
import requests

REPO = Path(__file__).resolve().parents[2]
BENCH_KEY = "bench-rnf01-key"  # solo para la API spawneada, efimera

# Mezcla realista: tipos del agente (agent/collectors.py:60-68), file_* domina.
TIPOS = [
    ("file_written", 40), ("file_created", 20), ("file_deleted", 8), ("file_renamed", 7),
    ("app_enabled", 8), ("app_disabled", 8),
    ("public_share_accessed", 4), ("login_successful", 3), ("logout_occured", 2),
]


def _params(tipo: str, rng: random.Random) -> dict:
    p = {"agent_id": "bench-agent"}
    if tipo.startswith("file_"):
        # contrato del agente (collectors.py): solo el nombre y la etiqueta de la carpeta vigilada
        p.update(file=f"f{rng.randint(1, 500)}.txt", carpeta="docs")
    elif tipo.startswith("app_"):
        p.update(process=rng.choice(["notepad.exe", "winword.exe", "code.exe"]),
                 categoria="app_vigilada")
    return p


def pct(sorted_ms: list[float], q: float) -> float:
    return sorted_ms[min(len(sorted_ms) - 1, max(0, int(round(q / 100 * len(sorted_ms) + 0.5)) - 1))]


def spawn_api(port: int, redis_real: bool, camino: str) -> subprocess.Popen:
    env = {**os.environ,
           "SCORING_TERCER_MODELO": camino,  # explicito: si no, la API toma el del .env local
           "SCORING_DISABLE_TIME_WINDOW": "1",
           "SUPABASE_DB_URL": "",  # nada a Postgres real
           "SCORING_ADMIN_KEY": BENCH_KEY, "SCORING_API_KEY": BENCH_KEY,
           "SCORING_DISABLE_SCHEDULER": "1"}  # sin reentrenamiento durante la medicion
    if not redis_real:
        env["SCORING_FAKE_REDIS"] = "1"
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.scoring.main:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=REPO / "api", env=env)


def wait_ready(base: str, proc: subprocess.Popen | None, timeout=180) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if proc and proc.poll() is not None:
            raise RuntimeError("uvicorn murio al arrancar")
        try:
            if requests.get(f"{base}/health/ready", timeout=2).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(1)
    raise RuntimeError("API no quedo ready")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8001")
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--warmup", type=int, default=50)
    ap.add_argument("--uids", type=int, default=5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--no-spawn", action="store_true")
    ap.add_argument("--redis-real", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--camino", choices=("iso", "markov", "lstm"), default="iso",
                    help="SCORING_TERCER_MODELO de la API spawneada (default: iso, el camino por defecto)")
    a = ap.parse_args()

    port = int(a.base_url.rsplit(":", 1)[1])
    proc = None if a.no_spawn else spawn_api(port, a.redis_real, a.camino)
    key = os.getenv("SCORING_ADMIN_KEY", "") if a.no_spawn else BENCH_KEY
    s = requests.Session()
    if key:
        s.headers["X-API-Key"] = key
    uids = [f"bench-{i}" for i in range(a.uids)]
    rng = random.Random(a.seed)
    tipos, pesos = zip(*TIPOS)
    lat, errores, idx_lat = [], [], []
    result: dict = {}
    try:
        wait_ready(a.base_url, proc)
        health = s.get(f"{a.base_url}/health", timeout=10).json()
        t_base = datetime.now(timezone.utc) - timedelta(minutes=30)
        for i in range(a.warmup + a.n):
            tipo = rng.choices(tipos, pesos)[0]
            ev = {"id": i, "uid": uids[i % len(uids)], "uidType": "name", "type": tipo,
                  "time": (t_base + timedelta(seconds=i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "params": _params(tipo, rng), "location": {"countryCode": "AR"},
                  "role": None, "isLocalIP": True}
            t0 = time.perf_counter()
            r = s.post(f"{a.base_url}/eventos", json=ev, timeout=30)
            ms = (time.perf_counter() - t0) * 1000
            if i < a.warmup:
                continue
            if r.ok:
                lat.append(ms)
                idx_lat.append((round(ms, 1), i - a.warmup, tipo))
            else:
                errores.append((r.status_code, r.text[:120]))
        total_s = sum(lat) / 1000
        m = s.get(f"{a.base_url}/health/metrics", timeout=10).json()
        sl = sorted(lat)
        result = {
            "condiciones": {
                "so": platform.platform(), "python": platform.python_version(),
                "cpu": platform.processor(), "nucleos_logicos": psutil.cpu_count(),
                "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
                "redis": "real" if a.redis_real else "fake (in-memory)",
                "camino": "no fijado (--no-spawn)" if a.no_spawn else a.camino,
                "fecha": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                "n": a.n, "warmup": a.warmup, "uids": a.uids, "seed": a.seed,
                "health": health,
            },
            "cliente_e2e_ms": {
                "ok": len(lat), "errores": len(errores),
                "media": round(statistics.fmean(sl), 2), "p50": round(pct(sl, 50), 2),
                "p95": round(pct(sl, 95), 2), "p99": round(pct(sl, 99), 2),
                "max": round(sl[-1], 2), "min": round(sl[0], 2),
                "throughput_ev_s": round(len(lat) / total_s, 1) if total_s else None,
            } if sl else None,
            "errores_detalle": errores[:5],
            "5_mas_lentos_(ms, idx_medicion, tipo)": sorted(idx_lat, reverse=True)[:5],
            # deque maxlen=100 en hybrid_service: solo las ultimas 100 muestras
            "api_health_metrics_ultimas_100": m,
        }
    finally:
        borrados = 0
        for u in uids:
            try:
                borrados += s.delete(f"{a.base_url}/usuarios/{u}", timeout=10).status_code == 204
            except requests.RequestException:
                pass
        # DELETE /usuarios llama a delete_historial (Postgres): sin SUPABASE_DB_URL da 500.
        # Con --spawn el Redis fake muere con el proceso, asi que no queda nada igual.
        result["uids_borrados"] = f"{borrados}/{len(uids)}" + (
            "" if borrados == len(uids) or not proc else " (DELETE exige Postgres; Redis fake descartado al matar el proceso)")
        if proc:
            proc.terminate()
            try:
                proc.wait(15)
            except subprocess.TimeoutExpired:
                proc.kill()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if a.out:
        Path(a.out).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Latencia extremo a extremo de POST /eventos contra la API desplegada en AWS.

Mismo metodo que bench_rnf01_latencia.py (una sesion HTTP, perf_counter por
request, n medidos tras un calentamiento), pero con eventos reales: las primeras
lineas de data/clue.json de un mismo uid (tipo, params y location tal cual). Solo
cambian `uid` (se usa uno de prueba, `test-*`, que el export de reentrenamiento
filtra), `params.agent_id` y `time` (se re-estampa a "ahora": la API rechaza
eventos de mas de 90 dias y esa ventana no se desactiva en la EC2).

Variables de entorno: SCORING_AGENT_KEY (key del agente, alta con
manage_agent_key.py para --uid y --agent-id) y, opcional, SCORING_ADMIN_KEY (para
leer /health/metrics).

    python scripts/evidencia/bench_aws_latencia.py --base-url https://<ip>.sslip.io/api \
        --out scripts/evidencia/bench_aws_resultado.json
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_rnf01_latencia import pct  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


def eventos_reales(clue: Path, cantidad: int) -> list[dict]:
    """Primeros `cantidad` eventos del primer uid de clue.json (JSONL)."""
    out, uid0 = [], None
    with open(clue, encoding="utf-8") as f:
        for linea in f:
            ev = json.loads(linea)
            uid0 = uid0 or ev["uid"]
            if ev["uid"] == uid0:
                out.append(ev)
                if len(out) == cantidad:
                    break
    if len(out) < cantidad:
        raise SystemExit(f"clue.json solo aporta {len(out)} eventos del uid {uid0}, se piden {cantidad}")
    return out


def resumen(ms: list[float]) -> dict:
    s = sorted(ms)
    return {"n": len(s), "media": round(statistics.fmean(s), 1), "p50": round(pct(s, 50), 1),
            "p95": round(pct(s, 95), 1), "p99": round(pct(s, 99), 1), "max": round(s[-1], 1), "min": round(s[0], 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--warmup", type=int, default=20)
    ap.add_argument("--uid", default="test-aws-lat-1")
    ap.add_argument("--agent-id", default="aws-lat-agent")
    ap.add_argument("--clue", default=str(REPO / "data" / "clue.json"))
    ap.add_argument("--rtt-n", type=int, default=20)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    agente_key = os.environ["SCORING_AGENT_KEY"]
    admin_key = os.environ.get("SCORING_ADMIN_KEY", "")
    base = a.base_url.rstrip("/")
    reales = eventos_reales(Path(a.clue), a.n + a.warmup)

    sesion = requests.Session()
    rtt = []
    for _ in range(a.rtt_n):  # viaje de red sin scoring: separa red de computo
        t0 = time.perf_counter()
        sesion.get(f"{base}/health", timeout=30)
        rtt.append((time.perf_counter() - t0) * 1000)
    antes = sesion.get(f"{base}/health", timeout=30).json()

    sesion.headers["X-API-Key"] = agente_key
    t_base = datetime.now(timezone.utc) - timedelta(minutes=30)
    lat, errores, tipos = [], [], {}
    t_ini = datetime.now(timezone.utc)
    for i, real in enumerate(reales):
        ev = {"id": i, "uid": a.uid, "uidType": real["uidType"], "type": real["type"],
              "time": (t_base + timedelta(seconds=i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "params": {**real.get("params", {}), "agent_id": a.agent_id},
              "location": real.get("location"), "role": None, "isLocalIP": real.get("isLocalIP")}
        t0 = time.perf_counter()
        r = sesion.post(f"{base}/eventos", json=ev, timeout=60)
        ms = (time.perf_counter() - t0) * 1000
        if i < a.warmup:
            if not r.ok:
                errores.append((r.status_code, r.text[:120]))
            continue
        if r.ok:
            lat.append(ms)
            tipos[real["type"]] = tipos.get(real["type"], 0) + 1
        else:
            errores.append((r.status_code, r.text[:120]))
    t_fin = datetime.now(timezone.utc)

    despues = sesion.get(f"{base}/health", timeout=30).json()
    metrics = None
    if admin_key:
        m = sesion.get(f"{base}/health/metrics", headers={"X-API-Key": admin_key}, timeout=30)
        metrics = m.json() if m.ok else {"status": m.status_code}

    resultado = {
        "condiciones": {
            "base_url": base, "inicio_utc": t_ini.isoformat(), "fin_utc": t_fin.isoformat(),
            "cliente": {"so": platform.platform(), "python": platform.python_version()},
            "uid": a.uid, "agent_id": a.agent_id, "n": a.n, "warmup": a.warmup,
            "fuente": "primeros eventos del primer uid de data/clue.json, time re-estampado",
            "tipos_medidos": tipos,
        },
        "rtt_get_health_ms": resumen(rtt),
        "post_eventos_e2e_ms": resumen(lat) if lat else None,
        "errores": errores,
        "eventos_crudos_antes_despues": [antes.get("total_eventos_crudos"), despues.get("total_eventos_crudos")],
        "health_metrics": metrics,
    }
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    if a.out:
        Path(a.out).write_text(json.dumps(resultado, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

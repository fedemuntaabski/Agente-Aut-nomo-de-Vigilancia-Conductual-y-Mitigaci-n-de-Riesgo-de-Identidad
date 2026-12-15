"""RNF-02: consumo del agente (CPU %, RSS MB, hilos) muestreado con psutil.

    # con el agente corriendo (python -m agent.main --dry-run-enforcement):
    python scripts/evidencia/bench_rnf02_agente.py --name agent.main --duration 1800 --csv rnf02.csv

CPU % normalizado por nucleos logicos (0-100 = % de la maquina entera).
Ctrl+C corta y igual imprime el resumen.
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
import time
from datetime import datetime

import psutil


def find_proc(a) -> psutil.Process:
    if a.pid:
        return psutil.Process(a.pid)
    needle = a.name.lower()
    me = psutil.Process().pid
    hits = []
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        cmd = " ".join(p.info["cmdline"] or []).lower()
        if p.pid != me and needle in cmd and "bench_rnf02" not in cmd:
            hits.append(p)
    if len(hits) != 1:
        sys.exit(f"se esperaba 1 proceso con '{a.name}' en cmdline, hay {len(hits)}: "
                 f"{[(p.pid, ' '.join(p.info['cmdline'] or [])[:80]) for p in hits]}. Usa --pid.")
    return hits[0]


def resumen(rows: list[tuple]) -> None:
    for i, nombre in ((1, "CPU % (norm.)"), (2, "RSS MB"), (3, "hilos")):
        v = sorted(r[i] for r in rows)
        p95 = v[min(len(v) - 1, -(-95 * len(v) // 100) - 1)]
        print(f"{nombre:14} media={statistics.fmean(v):8.2f}  p95={p95:8.2f}  max={v[-1]:8.2f}")
    print(f"muestras={len(rows)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--pid", type=int)
    g.add_argument("--name", help="substring de la cmdline, ej. agent.main")
    ap.add_argument("--duration", type=int, default=1800, help="segundos (default 30 min)")
    ap.add_argument("--interval", type=float, default=5)
    ap.add_argument("--csv", default="rnf02_agente.csv")
    a = ap.parse_args()

    p = find_proc(a)
    n = psutil.cpu_count()
    print(f"midiendo pid={p.pid} {' '.join(p.cmdline())[:100]} durante {a.duration}s")
    p.cpu_percent(None)  # primer valor es 0.0 siempre: se descarta
    rows: list[tuple] = []
    t_end = time.time() + a.duration
    try:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["ts", "cpu_pct_norm", "rss_mb", "hilos"])
            while time.time() < t_end:
                time.sleep(a.interval)
                try:
                    row = (p.cpu_percent(None) / n, p.memory_info().rss / 2**20, p.num_threads())
                except psutil.NoSuchProcess:
                    print("el proceso termino")
                    break
                rows.append((datetime.now().isoformat(timespec="seconds"), *row))
                w.writerow(rows[-1])
                f.flush()
    except KeyboardInterrupt:
        pass
    if rows:
        resumen(rows)
    print(f"CSV: {a.csv}")


if __name__ == "__main__":
    main()

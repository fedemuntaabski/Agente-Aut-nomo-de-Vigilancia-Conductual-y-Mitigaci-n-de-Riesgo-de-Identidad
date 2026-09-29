"""Descompone la latencia base de ~3.1s de POST /eventos (ver docs/general/
ensayo_pool_hash_chain_20260909.md) en sus componentes: inferencia IsoForest,
inferencia LSTM, round-trip Redis (WATCH/MULTI/EXEC de update_state()), y
llamada a IAM. Microbenchmarks directos, en proceso, sin pasar por el
request HTTP completo -- mismo criterio que ensayo_trigger_hash_chain.py.

No toca Postgres (ningun componente medido aca lo usa). Requiere:
- Redis local de PRUEBA corriendo (REDIS_URL apuntado a el, nunca a Upstash real).
- iam_mock/ corriendo en IAM_MOCK_URL (default http://127.0.0.1:8002).

Uso:
    REDIS_URL="redis://127.0.0.1:6380/0" python scripts/ensayo_latencia_componentes_pipeline.py
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "api"))

# 127.0.0.1, no "localhost" (Windows resuelve localhost lento, ver CLAUDE.md)
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
if "upstash.io" in REDIS_URL:
    sys.exit(
        "REDIS_URL apunta a upstash.io -- este script hace escrituras de prueba "
        "contra Redis, nunca contra el Redis real de produccion. Apuntalo a un "
        "Redis de prueba local (ver plan de la sesion)."
    )
# Este ensayo mide el mock IAM: desde la auditoria v7 el default de la API es
# "none" (get_iam_provider() levantaria ValueError en bench_iam).
os.environ.setdefault("IAM_PROVIDER", "mock")

from app.scoring.artifacts import load_artifacts  # noqa: E402
from app.scoring.features import compute_lstm_event_features, location_country, parse_event_time  # noqa: E402
from app.scoring.iam_providers import get_iam_provider  # noqa: E402
from app.scoring.isoforest_service import score_isoforest, update_daily_aggregate  # noqa: E402
from app.scoring.lstm_service import compute_lstm_user_risk, update_lstm_buffer  # noqa: E402
from app.scoring.redis_state import ContinuityState, IsoDayState, LstmState, update_state  # noqa: E402

JSONL_PATH = REPO_ROOT / "reports" / "score_hibrido" / "regresion_fase7" / "big-maroon-lynx-radiocontroller.jsonl"
N_WARMUP_EVENTS = 3000
N_BENCH = 200


def _resumen(tiempos_ms: list[float]) -> dict[str, float]:
    ordenados = sorted(tiempos_ms)
    p95_idx = max(0, int(len(ordenados) * 0.95) - 1)
    return {
        "n": len(tiempos_ms),
        "mean_ms": statistics.mean(tiempos_ms),
        "p50_ms": statistics.median(tiempos_ms),
        "p95_ms": ordenados[p95_idx],
        "max_ms": max(tiempos_ms),
    }


def cargar_eventos_reales(n: int) -> list[dict]:
    eventos = []
    with open(JSONL_PATH, "r", encoding="utf-8") as f:
        for i, linea in enumerate(f):
            if i >= n:
                break
            eventos.append(json.loads(linea))
    return eventos


def warmup(eventos: list[dict], artifacts) -> tuple[dict, "LstmState", list[float], list[float]]:
    """Reproduce eventos reales, en memoria, contra iso_day/lstm/continuity
    locales (sin Redis, sin HTTP) -- mismo mecanismo que hybrid_service._mutate,
    pero sin el resto del pipeline. Devuelve el feature_dict final de IsoForest,
    el LstmState final (maduro), y los tiempos de update_lstm_buffer separados
    en caso normal vs. caso de cierre de chunk (Keras)."""
    iso_day = IsoDayState()
    lstm = LstmState()
    continuity = ContinuityState()
    feature_dict: dict = {}
    tiempos_lstm_normal: list[float] = []
    tiempos_lstm_chunk: list[float] = []

    for event in eventos:
        event_time = parse_event_time(event)
        event_date = event_time.date().isoformat()
        country = location_country(event)
        last_time = None if continuity.last_time is None else __import__("datetime").datetime.fromisoformat(continuity.last_time)

        lstm_features = compute_lstm_event_features(
            event_time, event["type"], country,
            last_time, continuity.last_country, continuity.last_type,
            artifacts.type_encoding,
        )

        inicio = time.perf_counter()
        lstm, chunk_result = update_lstm_buffer(lstm, lstm_features, artifacts)
        dur_ms = (time.perf_counter() - inicio) * 1000
        if chunk_result.completed:
            tiempos_lstm_chunk.append(dur_ms)
        else:
            tiempos_lstm_normal.append(dur_ms)

        continuity = ContinuityState(last_time=event_time.isoformat(), last_country=country, last_type=event["type"])
        iso_day, feature_dict = update_daily_aggregate(iso_day, event, event_date)

    return feature_dict, lstm, tiempos_lstm_normal, tiempos_lstm_chunk


def bench_isoforest(feature_dict: dict, artifacts) -> list[float]:
    tiempos = []
    for _ in range(N_BENCH):
        inicio = time.perf_counter()
        score_isoforest(feature_dict, artifacts)
        tiempos.append((time.perf_counter() - inicio) * 1000)
    return tiempos


def bench_lstm_user_risk(lstm_state: "LstmState", artifacts) -> list[float]:
    tiempos = []
    for _ in range(N_BENCH):
        inicio = time.perf_counter()
        compute_lstm_user_risk(lstm_state, artifacts)
        tiempos.append((time.perf_counter() - inicio) * 1000)
    return tiempos


def bench_redis(n: int) -> list[float]:
    uid_bench = f"bench-redis-{uuid.uuid4().hex[:8]}"
    tiempos = []
    for _ in range(n):
        inicio = time.perf_counter()
        update_state(uid_bench, lambda s: s)
        tiempos.append((time.perf_counter() - inicio) * 1000)
    return tiempos


def bench_iam(n: int, uid: str) -> list[float]:
    provider = get_iam_provider()
    tiempos = []
    for _ in range(n):
        inicio = time.perf_counter()
        provider.resolve(uid)
        tiempos.append((time.perf_counter() - inicio) * 1000)
    return tiempos


def main() -> int:
    print("Cargando artifacts...")
    artifacts = load_artifacts()

    print(f"Cargando {N_WARMUP_EVENTS} eventos reales de {JSONL_PATH.name}...")
    eventos = cargar_eventos_reales(N_WARMUP_EVENTS)
    print(f"  {len(eventos)} eventos cargados.")

    print("Warmup: reproduciendo eventos reales en memoria (iso_day/lstm/continuity)...")
    feature_dict, lstm_maduro, tiempos_lstm_normal, tiempos_lstm_chunk = warmup(eventos, artifacts)
    print(f"  chunks_completed final: {lstm_maduro.chunks_completed}  (cierres de chunk medidos: {len(tiempos_lstm_chunk)})")

    print(f"\nBench 1/4 -- IsoForest (score_isoforest), n={N_BENCH}...")
    tiempos_iso = bench_isoforest(feature_dict, artifacts)

    print(f"Bench 2/4 -- LSTM (compute_lstm_user_risk), n={N_BENCH}...")
    tiempos_lstm_user_risk = bench_lstm_user_risk(lstm_maduro, artifacts)

    print(f"Bench 3/4 -- Redis (update_state no-op), n={N_BENCH}...")
    tiempos_redis = bench_redis(N_BENCH)

    print(f"Bench 4/4 -- IAM (provider.resolve), n={N_BENCH}...")
    tiempos_iam = bench_iam(N_BENCH, "test-uid")

    resultado = {
        "isoforest_score_isoforest": _resumen(tiempos_iso),
        "lstm_compute_lstm_user_risk": _resumen(tiempos_lstm_user_risk),
        "lstm_update_buffer_normal": _resumen(tiempos_lstm_normal) if tiempos_lstm_normal else None,
        "lstm_update_buffer_chunk_cierre": _resumen(tiempos_lstm_chunk) if tiempos_lstm_chunk else None,
        "redis_update_state": _resumen(tiempos_redis),
        "iam_resolve": _resumen(tiempos_iam),
    }

    print("\n--- Resultados (ms) ---")
    for nombre, r in resultado.items():
        print(f"{nombre}: {r}")

    out_dir = os.getenv("ENSAYO_OUT_DIR", ".")
    out_path = os.path.join(out_dir, "ensayo_latencia_componentes_pipeline_resultado.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(resultado, f, indent=2)
    print(f"\nResultado guardado en {os.path.abspath(out_path)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

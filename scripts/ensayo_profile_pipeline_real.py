"""Sesion 3 de descomposicion de latencia (ver docs/general/
ensayo_latencia_componentes_pipeline_20260909.md y _2_20260909.md): esas dos
sesiones midieron 12 componentes por microbenchmark aislado y explicaron solo
~1043ms de los ~3119ms reales (33.4%). La sesion 2 concluyo que no quedan
candidatos nombrados por lectura de codigo sin medir. Esta sesion deja de
hipotetizar componentes y perfila la request real de punta a punta con
cProfile (stdlib, timer wall-clock por default -- no CPU-only, asi que si
captura tiempo bloqueado en I/O real de sockets).

py-spy no esta instalado (`pip show py-spy` -> not found) -- instalarlo suma
una dependencia nueva de peso, evitado por filosofia #11 del repo.

Gotcha tecnico: post_evento (api/app/scoring/routes.py) es `def` sync, no
`async def`. Bajo ASGI real (uvicorn o TestClient), Starlette corre los path
operations sync en un hilo aparte (threadpool) -- cProfile.Profile() habilitado
en el hilo llamador NO sigue otros hilos automaticamente, asi que perfilar via
TestClient.post(...) daria un profile vacio/enganoso del trabajo real.

Resolucion: se llama la funcion real directo en Python --
`from app.scoring.routes import post_evento` -- mismo objeto de funcion que
FastAPI registra, mismo codigo de negocio (process_event, write_evento_crudo,
IsoForest, LSTM, IAM, dedup, etc), sin pasar por la capa ASGI/threadpool. Sigue
siendo "el handler real, no un stub". El overhead ASGI/threadpool en si ya se
midio en la sesion 2 (~3.28ms, rama admin-key) -- despreciable frente al gap
de ~2076ms. Se omite Depends(require_agent_key) (dependencia declarativa de
FastAPI, no parametro de la funcion) -- auth ya descartada como causa por la
sesion 2.

Requiere: mismo entorno descartable que ensayo_pool_hash_chain_20260909.md --
Postgres 16 Docker (5433, migraciones 001+005+007), Redis 7 Docker (6380),
iam_mock/ real corriendo en 8002. IAM_MOCK_URL NUNCA se exporta -- queda en su
default http://localhost:8002 (iam_providers.py:40), la rama lenta a proposito.
"""
from __future__ import annotations

import cProfile
import io
import os
import pstats
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "api"))

# 127.0.0.1, no "localhost" (Windows resuelve localhost lento, ver CLAUDE.md)
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
if "upstash.io" in REDIS_URL:
    sys.exit(
        "REDIS_URL apunta a upstash.io -- este script hace escrituras de prueba "
        "contra Redis, nunca contra el Redis real de produccion."
    )
SUPABASE_DB_URL = os.getenv("SUPABASE_DB_URL", "")
if "supabase.co" in SUPABASE_DB_URL:
    sys.exit(
        "SUPABASE_DB_URL apunta a supabase.co -- este script hace escrituras de "
        "prueba, nunca contra Postgres real."
    )
if "IAM_MOCK_URL" in os.environ:
    sys.exit(
        "IAM_MOCK_URL esta seteada en el entorno -- esta sesion necesita el "
        "default (localhost) para reproducir la rama lenta tal cual esta hoy. "
        "Desexportala antes de correr este script."
    )
# Este ensayo mide el mock IAM: desde la auditoria v7 el default de la API es
# "none" (iam_service no llamaria a ningun provider y la rama IAM no se mediria).
os.environ.setdefault("IAM_PROVIDER", "mock")

from app.scoring.artifacts import load_artifacts  # noqa: E402
from app.scoring.routes import post_evento  # noqa: E402
from app.scoring.schemas import EventoIn  # noqa: E402


def evento_fresco(run_id: str) -> dict:
    """Mismo shape que disparar_evento() en ensayo_carga_pool_hash_chain.py --
    uid nunca visto (en_aprendizaje, sin PersonalBaselineState maduro), mismo
    escenario que produjo los ~3119ms documentados."""
    uid = f"profile-real-{run_id}"
    return {
        "id": 1,
        "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "uid": uid,
        "uidType": "name",
        "type": "file_written",
        "params": {"path": "profile_pipeline.dat"},
        "isLocalIP": True,
    }


def correr_una_llamada(payload: dict) -> tuple[float, cProfile.Profile]:
    evento = EventoIn(**payload)
    profiler = cProfile.Profile()
    inicio = time.perf_counter()
    profiler.enable()
    post_evento(evento)
    profiler.disable()
    wall_ms = (time.perf_counter() - inicio) * 1000
    return wall_ms, profiler


def main() -> int:
    print("Cargando artifacts (real, load_artifacts())...")
    load_artifacts()

    run_id = uuid.uuid4().hex[:8]

    print("\n=== Corrida 1 (post-cold-start de artifacts) ===")
    payload1 = evento_fresco(run_id + "-a")
    wall_ms_1, profiler1 = correr_una_llamada(payload1)
    print(f"Wall time corrida 1: {wall_ms_1:.1f} ms")

    print("\n=== Corrida 2 (verificacion, uid distinto) ===")
    payload2 = evento_fresco(run_id + "-b")
    wall_ms_2, profiler2 = correr_una_llamada(payload2)
    print(f"Wall time corrida 2: {wall_ms_2:.1f} ms")

    # Se reporta la corrida cuyo wall-time este mas cerca de los ~3119ms
    # documentados en ensayo_pool_hash_chain_20260909.md (nivel de
    # concurrencia=1) -- confirma fidelidad antes de confiar en el desglose.
    objetivo = 3119.0
    if abs(wall_ms_1 - objetivo) <= abs(wall_ms_2 - objetivo):
        elegido, profiler, wall_ms, etiqueta = payload1, profiler1, wall_ms_1, "corrida 1"
    else:
        elegido, profiler, wall_ms, etiqueta = payload2, profiler2, wall_ms_2, "corrida 2"

    print(f"\nSe reporta {etiqueta} (wall={wall_ms:.1f} ms, objetivo ref={objetivo} ms) "
          f"-- uid={elegido['uid']}")

    stream = io.StringIO()
    stats = pstats.Stats(profiler, stream=stream).sort_stats("cumulative")
    stats.print_stats(50)

    out_dir = os.getenv("ENSAYO_OUT_DIR", ".")
    txt_path = os.path.join(out_dir, "ensayo_profile_pipeline_real_resultado.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(f"wall_ms_corrida_1={wall_ms_1:.1f}\n")
        f.write(f"wall_ms_corrida_2={wall_ms_2:.1f}\n")
        f.write(f"reportada={etiqueta}\n\n")
        f.write(stream.getvalue())
    print(f"\nOutput completo (top 50, cumulative) guardado en {os.path.abspath(txt_path)}")

    prof_path = os.path.join(out_dir, "ensayo_profile_pipeline_real.prof")
    profiler.dump_stats(prof_path)
    print(f".prof crudo guardado en {os.path.abspath(prof_path)} (inspeccion posterior con snakeviz/gprof2dot si hiciera falta)")

    print("\n--- Top 50 por tiempo acumulado ---")
    print(stream.getvalue())

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

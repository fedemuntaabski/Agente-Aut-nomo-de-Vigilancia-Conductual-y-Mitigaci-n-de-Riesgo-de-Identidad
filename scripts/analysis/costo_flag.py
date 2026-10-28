"""G7 del segundo /goal: latencia de process_event y pico de RAM con y sin SCORING_TERCER_MODELO=markov.

FakeRedis, sin Postgres, sin IAM. Un proceso por configuracion (el flag se lee al cargar artefactos):
  off           v1 (LSTM)
  markov        flag Markov con cache del perfil
  markov_nocache flag Markov sin cache (markov_service.CACHE_MAX = 0, como antes de G7)
Carga: U uids x D dias x E eventos por dia (eventos dentro de los ultimos 30 dias). Mide ms por evento de los dias
con perfil (>= 4.o dia) y el pico de tracemalloc. Salida: data/sandbox/20261028b/g7/costo_<config>_<U>.json

    python scripts/analysis/costo_flag.py CONFIG U [D] [E]
"""
import json
import os
import sys
import time
import tracemalloc
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
config, U = sys.argv[1], int(sys.argv[2])
D = int(sys.argv[3]) if len(sys.argv) > 3 else 6
E = int(sys.argv[4]) if len(sys.argv) > 4 else 20
os.environ.update(SCORING_FAKE_REDIS="1", SUPABASE_DB_URL="", IAM_PROVIDER="none", SCORING_DISABLE_SCHEDULER="1")
if config.startswith("markov"):
    os.environ["SCORING_TERCER_MODELO"] = "markov"
    os.environ["SCORING_MARKOV_REFERENCE"] = str(RAIZ / "data/sandbox/20261028/f2/models/score_hibrido/markov_reference.json")
sys.path.insert(0, str(RAIZ / "api"))
from app.scoring import markov_service  # noqa: E402
from app.scoring.artifacts import get_artifacts, load_artifacts  # noqa: E402
from app.scoring import hybrid_service as hs  # noqa: E402
from app.scoring.hybrid_service import process_event  # noqa: E402

# sin Postgres: las escrituras best-effort loguean un traceback por evento y ensuciarian la latencia
hs.write_evento_crudo = hs.write_closed_day = hs.write_drift_alerts = lambda *a, **k: None

if config == "markov_nocache":
    markov_service.CACHE_MAX = 0
load_artifacts()
art = get_artifacts()
TIPOS = ["file_accessed", "file_written", "login_successful", "file_downloaded", "file_uploaded"]
base = datetime.now(timezone.utc).replace(hour=8, minute=0, second=0, microsecond=0) - timedelta(days=D + 1)
tracemalloc.start()
lat = []
for d in range(D):
    for e in range(E):
        for u in range(U):
            ev = {"id": 0, "time": (base + timedelta(days=d, minutes=e * 7)).isoformat().replace("+00:00", "Z"),
                  "uid": f"costo-{u}", "uidType": "username", "type": TIPOS[(e + u + d) % len(TIPOS)], "params": {},
                  "location": {"countryCode": "AR"}}
            t0 = time.perf_counter()
            process_event(ev["uid"], ev, art)
            if d >= 3:
                lat.append((time.perf_counter() - t0) * 1000)
_, pico = tracemalloc.get_traced_memory()
lat.sort()
res = {"config": config, "uids": U, "dias": D, "eventos_por_dia": E, "eventos_medidos": len(lat),
       "ms_media": round(sum(lat) / len(lat), 3), "ms_p50": round(lat[len(lat) // 2], 3),
       "ms_p95": round(lat[int(len(lat) * 0.95)], 3), "pico_tracemalloc_mb": round(pico / 2**20, 1)}
out = RAIZ / "data/sandbox/20261028b/g7"
out.mkdir(parents=True, exist_ok=True)
(out / f"costo_{config}_{U}.json").write_text(json.dumps(res, indent=1))
print(json.dumps(res))

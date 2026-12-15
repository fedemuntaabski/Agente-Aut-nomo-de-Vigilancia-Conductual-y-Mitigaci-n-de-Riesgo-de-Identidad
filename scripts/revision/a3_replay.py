"""A3: replay en proceso de una secuencia real por hybrid_service.process_event, para comparar local contra la EC2.

Sin red: Redis en memoria, sin Postgres, sin SMTP, sin IAM. Las variables del modelo (SCORING_*) se toman de
--flags (JSON); el resto del entorno se limpia para que local y EC2 corran con lo mismo. --config siembra en el
Redis en memoria las claves scoring:config:* leidas de la instancia (umbrales y acciones vivas).

    python a3_replay.py eventos.jsonl.gz salida.json [--flags flags.json] [--config config.json]

Salida: versiones, hashes de artefactos, flags, y por evento risk_score_hibrido, nivel, accion, piso y motivo,
con un sha256 del bloque de resultados para comparar en una linea.
"""
import argparse
import logging
import warnings
import gzip
import hashlib
import json
import os
import platform
import re
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("eventos")
ap.add_argument("salida")
ap.add_argument("--flags", default=None)
ap.add_argument("--config", default=None)
args = ap.parse_args()

MODELO = re.compile(r"^SCORING_(CALIBRACION_SIEMPRE|COLA_CUENTA|CRITICO_DOS_SENALES|DECAY_SIN_DILUIR|DETECTOR_EXPOSICION|DETECTOR_NOVEDAD|"
                    r"ISO_CALIBRACION|MARKOV_REFERENCE|NOVEDAD_DECAIDA|PAIS_NUEVO_NIVEL|PISO_MARKOV|PUERTA_LINEA_BASE|"
                    r"TERCER_MODELO|UMBRAL_MOVIL|ZONA_HORARIA)$")
LIMPIAR = re.compile(r"^(SCORING_|IAM_|SMTP_|GEMINI|KEYCLOAK|ENTRA|SUPABASE|REDIS_URL|NOTIF_)")
repo_root = os.environ.get("SCORING_REPO_ROOT") or str(Path(__file__).resolve().parents[2])
for k in [k for k in os.environ if LIMPIAR.match(k)]:
    del os.environ[k]
flags = json.loads(Path(args.flags).read_text(encoding="utf-8")) if args.flags else {}
assert all(MODELO.match(k) for k in flags), f"flags fuera de la lista del modelo: {flags}"
os.environ.update(flags)
os.environ.update({"SCORING_REPO_ROOT": repo_root, "SCORING_FAKE_REDIS": "1", "SUPABASE_DB_URL": "", "SMTP_HOST": "",
                   "IAM_PROVIDER": "none", "SCORING_DISABLE_SCHEDULER": "1", "SCORING_DISABLE_TIME_WINDOW": "1"})
sys.path.insert(0, str(Path(repo_root) / "api"))
logging.disable(logging.CRITICAL)  # sin Postgres, cada evento loguea el intento fallido de persistir
warnings.filterwarnings("ignore")

from app.scoring import hybrid_service  # noqa: E402
from app.scoring.artifacts import ARTIFACT_PATHS, load_artifacts  # noqa: E402
from app.scoring.redis_state import get_redis_client  # noqa: E402

import joblib, numpy, pandas, scipy, sklearn  # noqa: E401,E402

config = json.loads(Path(args.config).read_text(encoding="utf-8")) if args.config else {}
r = get_redis_client()
for k, v in config.items():
    if v is not None:
        r.set(k, v)
a = load_artifacts()
rutas = dict(ARTIFACT_PATHS)
cal = Path(repo_root) / "models/score_hibrido/iso_calibracion.json"
if cal.exists():
    rutas["iso_calibracion"] = cal
artefactos = {k: hashlib.sha256(Path(p).read_bytes()).hexdigest() for k, p in sorted(rutas.items()) if Path(p).exists()}

res = []
with gzip.open(args.eventos, "rt", encoding="utf-8") as f:
    for linea in f:
        e = json.loads(linea)
        e.setdefault("location", None); e.setdefault("role", None); e.setdefault("isLocalIP", None)
        o = hybrid_service.process_event(e["uid"], e, a)
        s = o.get("risk_score_hibrido")
        res.append([e["id"], None if s is None else round(float(s), 9), o.get("nivel_sugerido"), o.get("accion_id"),
                    bool(o.get("regla_piso_aplicada")), o.get("motivo")])
blob = json.dumps(res, ensure_ascii=False, separators=(",", ":"))
salida = {
    "entorno": {"python": platform.python_version(), "plataforma": platform.platform(), "numpy": numpy.__version__,
                "pandas": pandas.__version__, "scipy": scipy.__version__, "sklearn": sklearn.__version__,
                "joblib": joblib.__version__},
    "artefactos": artefactos,
    "flags_efectivas": {k: os.environ[k] for k in sorted(os.environ) if MODELO.match(k)},
    "config_sembrada": sorted(k for k, v in config.items() if v is not None),
    "n_eventos": len(res),
    "niveles": {n: sum(1 for x in res if x[2] == n) for n in sorted({str(x[2]) for x in res})},
    "sha256_resultados": hashlib.sha256(blob.encode()).hexdigest(),
    "resultados": res,
}
Path(args.salida).write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in salida.items() if k != "resultados"}, ensure_ascii=False))

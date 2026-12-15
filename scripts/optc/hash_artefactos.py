"""SHA-256 de los 9 artefactos de produccion -> JSON. Uso: hash_artefactos.py SALIDA.json"""
import json, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "api"), str(REPO / "scripts" / "benchmark")]
from app.scoring.artifacts import ARTIFACT_PATHS  # noqa: E402
import integridad_artefactos as I  # noqa: E402

h = I.hashes(dict(ARTIFACT_PATHS))
Path(sys.argv[1]).write_text(json.dumps(h, indent=1), encoding="utf-8")
print(len(h), "artefactos")

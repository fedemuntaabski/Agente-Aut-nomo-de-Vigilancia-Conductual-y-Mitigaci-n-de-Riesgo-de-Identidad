"""A2: compara los artefactos de una release bajada de S3 (manifest.json) con los del disco local.

    python scripts/revision/a2_integridad_release.py data/sandbox/20261207/aws/release
"""
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
rel = Path(sys.argv[1])
m = json.loads((rel / "manifest.json").read_text(encoding="utf-8-sig"))
print("release", m["release"], "commit", m["commit"])
distintos = 0
for a in m["artefactos"]:
    p = REPO / a["ruta"]
    loc = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "FALTA"
    en_tar = hashlib.sha256((rel / a["ruta"]).read_bytes()).hexdigest() if (rel / a["ruta"]).exists() else "FALTA"
    ok = loc == a["sha256"] == en_tar
    distintos += not ok
    print(f"{'IGUAL   ' if ok else 'DISTINTO'} {a['ruta']}  manifest={a['sha256'][:12]} tar={en_tar[:12]} local={loc[:12]}")
print("distintos:", distintos)

"""Fase 5: el gate RF-21 (metricas_service.evaluar_gate) corre con el default nuevo (D1, D5, 3d) y compara candidato
contra vigente con la misma puerta: candidato = vigente = la raiz del repo (debe promover con delta 0).

    python scripts/implementacion/gate_vigente_vs_vigente.py
"""
import asyncio
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
os.environ.setdefault("SCORING_FAKE_REDIS", "1")
sys.path.insert(0, str(REPO / "api"))
from app.scoring import metricas_service as ms  # noqa: E402

print("precondicion:", ms.precondicion(REPO))
r = asyncio.run(ms.evaluar_gate(REPO, REPO))
out = REPO / "reports/implementacion_20261208/gate_vigente_vs_vigente.json"
out.write_text(json.dumps(r, indent=1, default=str), encoding="utf-8")
print(json.dumps(r, indent=1, default=str)[:3000])

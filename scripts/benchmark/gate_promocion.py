"""Corre el gate de promocion de RF-21 (metricas_service.evaluar_gate) entre dos
raices de artefactos, sin pipeline, sin hot-swap y sin Postgres: puntua las dos
con puntuar.py sobre el benchmark DEV y muestra la decision.

    python scripts/benchmark/gate_promocion.py --candidato artifacts_v2 --vigente .
"""
from __future__ import annotations

import os

for _k, _v in {"SCORING_FAKE_REDIS": "1", "SUPABASE_DB_URL": "", "SMTP_HOST": "", "IAM_PROVIDER": "none",
               "SCORING_DISABLE_SCHEDULER": "1"}.items():
    os.environ[_k] = _v

import argparse  # noqa: E402
import asyncio  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "api"))

from app.scoring import metricas_service  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidato", type=Path, required=True)
    ap.add_argument("--vigente", type=Path, default=REPO)
    args = ap.parse_args()
    r = asyncio.run(metricas_service.evaluar_gate(args.candidato.resolve(), args.vigente.resolve()))
    print(json.dumps(r, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()

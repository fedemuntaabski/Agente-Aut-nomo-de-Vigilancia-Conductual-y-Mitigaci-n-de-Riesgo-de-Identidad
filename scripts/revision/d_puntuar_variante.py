"""D2 y D5: puntuar.py del camino iso con una variante aplicada por monkeypatch (el default no se toca).

  --variante d2   excluye del agregado los (uid, fecha, tipo) de data/sandbox/20261207/d/d2_exclusiones.parquet
  --variante d5   percentil ISO con rango medio del bloque de empates (empate: |ref - q| <= 1e-9)

    python scripts/revision/d_puntuar_variante.py --variante d5 --tag rev_d5
"""
import argparse
import os
import sys
from pathlib import Path

for k in ("SCORING_TERCER_MODELO", "SCORING_DETECTOR_NOVEDAD", "SCORING_PAIS_NUEVO_NIVEL"):
    os.environ[k] = ""
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/benchmark"))
import puntuar  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--variante", choices=["d2", "d5"], required=True)
ap.add_argument("--tag", required=True)
ap.add_argument("--artifacts-dir", default=None)
ap.add_argument("--exclusiones", default=str(REPO / "data/sandbox/20261207/d/d2_exclusiones.parquet"), help="solo d2")
a = ap.parse_args()
TOL = 1e-9


def rango_medio(raw_scores, train_reference, higher_is_riskier):
    ref = np.sort(train_reference if higher_is_riskier else -train_reference)
    q = np.asarray(raw_scores if higher_is_riskier else -raw_scores, float)
    izq = np.searchsorted(ref, q - TOL, side="left")
    der = np.searchsorted(ref, q + TOL, side="right")
    return 100.0 * (izq + der) / 2.0 / len(ref)


if a.variante == "d5":
    puntuar.score_common.to_risk_percentile = rango_medio
else:
    ex = pd.read_parquet(a.exclusiones)
    excl = set(zip(ex.uid, ex.date, ex.type))
    original = puntuar.agregados_diarios

    def agregados_sin_automatismo(g):
        if g.empty:
            return []
        uid = g["uid"].iat[0]
        clave = list(zip([uid] * len(g), g["time_str"].str[:10], g["type"]))
        keep = np.fromiter((k not in excl for k in clave), bool, len(clave))
        return original(g[keep]) if keep.any() else []

    puntuar.agregados_diarios = agregados_sin_automatismo
sys.argv = ["puntuar.py", "--run", "ampliado", "--tag", a.tag] + (["--artifacts-dir", a.artifacts_dir] if a.artifacts_dir else [])
puntuar.main()

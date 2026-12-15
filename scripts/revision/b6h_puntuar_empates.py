"""B6h: puntuar.py del vigente con el percentil ISO tomado del lado IZQUIERDO del bloque de empates de
iso_train_reference (np.searchsorted side="left"), en vez del derecho que usa produccion. Mide cuanto dependen los
niveles de los empates (la diferencia de un bit entre plataformas cae de un lado o del otro, ver A3).

    python scripts/revision/b6h_puntuar_empates.py     # -> data/benchmark/ampliado/scores_rev_vigente_empates_izq.parquet
"""
import os
import sys
from pathlib import Path

for k in ("SCORING_TERCER_MODELO", "SCORING_DETECTOR_NOVEDAD", "SCORING_PAIS_NUEVO_NIVEL"):
    os.environ[k] = ""
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/benchmark"))
import puntuar  # noqa: E402
import numpy as np  # noqa: E402


def izquierda(raw_scores, train_reference, higher_is_riskier):
    ref = np.sort(train_reference if higher_is_riskier else -train_reference)
    q = raw_scores if higher_is_riskier else -raw_scores
    return 100.0 * np.searchsorted(ref, q, side="left") / len(ref)


puntuar.score_common.to_risk_percentile = izquierda
sys.argv = ["puntuar.py", "--run", "ampliado", "--tag", "rev_vigente_empates_izq"]
puntuar.main()

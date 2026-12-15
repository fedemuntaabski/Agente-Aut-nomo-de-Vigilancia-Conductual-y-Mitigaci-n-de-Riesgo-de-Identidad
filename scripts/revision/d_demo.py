"""D, criterio 4 (demo): scripts/ensayo_demo_pep.py (guion de demo_exfil.py in-process, agente real, Redis en memoria,
enforcement simulado) con el camino iso explicito, para el vigente y para D5 (percentil con rango medio por monkeypatch).
D1 y D1b no se aplican con < 5 dias de historia y el guion ocurre en un solo dia: se verifica y se reporta.

    python scripts/revision/d_demo.py --variante vigente|d5 -- [argumentos de ensayo_demo_pep.py]
"""
import os
import sys
from pathlib import Path

for k in ("SCORING_TERCER_MODELO", "SCORING_DETECTOR_NOVEDAD", "SCORING_PAIS_NUEVO_NIVEL"):
    os.environ[k] = ""  # camino iso explicito: el .env local fija markov y load_dotenv no pisa variables existentes
os.environ["SCORING_FAKE_REDIS"] = "1"
REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "api"), str(REPO)]
variante = sys.argv[sys.argv.index("--variante") + 1]
resto = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
import ensayo_demo_pep as E  # noqa: E402  (importa app.scoring.main)
import numpy as np  # noqa: E402
from app.scoring.artifacts import score_common  # noqa: E402

if variante == "d5":
    def rango_medio(raw_scores, train_reference, higher_is_riskier):
        r = np.sort(train_reference if higher_is_riskier else -train_reference)
        q = np.asarray(raw_scores if higher_is_riskier else -raw_scores, float)
        return 100.0 * (np.searchsorted(r, q - 1e-9, "left") + np.searchsorted(r, q + 1e-9, "right")) / 2.0 / len(r)
    score_common.to_risk_percentile = rango_medio
print(f"== variante {variante}; camino TERCER_MODELO={os.environ['SCORING_TERCER_MODELO']!r}; argumentos {resto}")
sys.exit(E.main(resto))

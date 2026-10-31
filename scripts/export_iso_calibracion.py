"""Nudos de calibracion del camino `iso` (ISO + novedad, sin Markov) -> models/score_hibrido/iso_calibracion.json.

Cuantiles 0,80/0,95/0,99 de risk_score ISO en todos los dias reales de train: mismo procedimiento y misma fuente que los
nudos de export_markov_reference.py, sin el Markov. Evidencia: docs/revision_modelos_20261028/66_markov_retiro.md.

    python scripts/export_iso_calibracion.py            (desde scripts/ o la raiz; respeta PFI_OUTPUT_ROOT)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import _score_common as sc  # noqa: E402


def main():
    corte = pd.Timestamp(sc.CORTE_TEMPORAL).date()
    fuente = sc.OUTPUT_DATA_DIR / "isoforest_risk_full.parquet"  # la del pipeline en curso; si no, la del repo
    if not fuente.exists():
        fuente = sc.REPO_DIR / "data" / "processed" / "score_hibrido" / "isoforest_risk_full.parquet"
    iso = pd.read_parquet(fuente, columns=["date", "risk_score"])
    x = iso[pd.to_datetime(iso["date"]).dt.date <= corte]["risk_score"].to_numpy()
    nudos = [float(np.quantile(x, p)) for p in (0.80, 0.95, 0.99)]
    sc.OUTPUT_MODEL_DIR.mkdir(parents=True, exist_ok=True)
    p = sc.OUTPUT_MODEL_DIR / "iso_calibracion.json"
    p.write_text(json.dumps({"version": 1, "corte": str(corte), "n_dias_train": int(len(x)), "nudos": nudos}, indent=1), encoding="utf-8")
    print(f"iso_calibracion: {len(x)} dias, nudos {np.round(nudos, 2).tolist()} -> {p}")


if __name__ == "__main__":
    main()

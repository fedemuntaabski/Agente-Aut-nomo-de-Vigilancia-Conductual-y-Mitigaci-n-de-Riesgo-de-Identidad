"""D5: dependencia de la plataforma. Para cada dia DEV post-corte se perturba la decision_function en 1 ulp hacia
arriba y hacia abajo (lo que se vio entre Windows y Linux en A3) y se mide el Delta maximo del risk_iso con el
percentil vigente (lado derecho) y con el rango medio con tolerancia 1e-9 (D5).

    python scripts/revision/d5_plataforma.py
"""
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
ref = np.sort(-np.asarray(pickle.load(open(REPO / "models/score_hibrido/iso_train_reference.pkl", "rb"))))
raw = pd.read_parquet(REPO / "data/benchmark/ampliado/scores_rev_vigente.parquet").decision_function_raw.to_numpy()


def derecha(r):
    return 100.0 * np.searchsorted(ref, -r, side="right") / len(ref)


def medio(r):
    q = -r
    return 100.0 * (np.searchsorted(ref, q - 1e-9, "left") + np.searchsorted(ref, q + 1e-9, "right")) / 2.0 / len(ref)


for nombre, f in (("vigente (lado derecho)", derecha), ("D5 rango medio", medio)):
    base = f(raw)
    d = np.maximum(np.abs(f(np.nextafter(raw, np.inf)) - base), np.abs(f(np.nextafter(raw, -np.inf)) - base))
    print(f"{nombre}: max|delta risk_iso| ante 1 ulp = {d.max():.4f}; dias con delta > 0,01: {int((d > 0.01).sum())} de {len(d)}")

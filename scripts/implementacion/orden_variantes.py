"""3c: orden del score (PR-AUC y ROC-AUC de hibrido_decay) sobre la union de las dos rondas, sin ponderar y ponderado.

    python scripts/implementacion/orden_variantes.py --tag impl_d1d5 --tag impl_3c1 ...
"""
import argparse
import json
from pathlib import Path

import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

REPO = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument("--tag", action="append", required=True)
a = ap.parse_args()
u = pd.read_parquet(REPO / "data/sandbox/20261207/g/etiquetas_unidas.parquet")
u = u[~u.nsps][["uid", "date", "y", "peso_union"]]
filas = []
for tag in ["rev_vigente"] + a.tag:
    s = pd.read_parquet(REPO / f"data/benchmark/ampliado/scores_{tag}.parquet")[["uid", "date", "hibrido_decay", "risk_iso"]]
    d = u.merge(s, on=["uid", "date"], how="left").fillna({"hibrido_decay": 0.0, "risk_iso": 0.0})
    for col in ("hibrido_decay", "risk_iso"):
        filas.append({"variante": tag, "score": col, "n": len(d), "positivos": int(d.y.sum()),
                      "pr_auc": average_precision_score(d.y, d[col]), "roc_auc": roc_auc_score(d.y, d[col]),
                      "pr_auc_pond": average_precision_score(d.y, d[col], sample_weight=d.peso_union),
                      "roc_auc_pond": roc_auc_score(d.y, d[col], sample_weight=d.peso_union)})
t = pd.DataFrame(filas)
out = REPO / "reports/implementacion_20261208/orden_variantes.csv"
t.to_csv(out, index=False, float_format="%.4f", lineterminator="\n")
print(t.to_string(index=False, float_format=lambda x: f"{x:.4f}"))

"""Metricas de clasificacion a partir de etiquetas reales (matriz de confusion y tasas derivadas).

Las usa scripts/lanl/clasificacion_lanl.py (red team real de LANL 2015). La evaluacion por escenarios
construidos (S1-S7) se retiro el 29/10 (docs/revision_modelos_20261028/36_revision_escenarios.md).
"""
from __future__ import annotations

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score


def confusion(y, pred) -> dict:
    y, p = np.asarray(y, dtype=bool), np.asarray(pred, dtype=bool)
    return {"tp": int((y & p).sum()), "fp": int((~y & p).sum()), "tn": int((~y & ~p).sum()), "fn": int((y & ~p).sum())}


def tasas(c: dict) -> dict:
    """Metricas derivadas de la matriz; NaN (no 0) cuando el denominador es 0."""
    div = lambda a, b: a / b if b else float("nan")  # noqa: E731
    rec, esp = div(c["tp"], c["tp"] + c["fn"]), div(c["tn"], c["tn"] + c["fp"])
    return {"precision": div(c["tp"], c["tp"] + c["fp"]), "recall": rec, "f1": div(2 * c["tp"], 2 * c["tp"] + c["fp"] + c["fn"]),
            "especificidad": esp, "accuracy": div(c["tp"] + c["tn"], sum(c.values())),
            "balanced_accuracy": (rec + esp) / 2}


def calcular(y, score, pred) -> dict:
    d = tasas(confusion(y, pred))
    y = np.asarray(y, dtype=int)
    ambas = 0 < y.sum() < len(y)
    d["roc_auc"] = float(roc_auc_score(y, score)) if ambas else float("nan")
    d["pr_auc"] = float(average_precision_score(y, score)) if ambas else float("nan")
    return d

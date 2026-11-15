"""Verificacion B (b), sesion 2026-10-06: ¿alguna feature domina IsolationForest
como country_changed domina el error del LSTM?

Sobre data/feature/isoforest_features.parquet (ya escalado), split temporal p80
por date (mismo criterio que Fase4 c2). Para cada feature: se reemplaza en test
por su mediana de train y se mide (a) Spearman entre decision_function original
y la ablada sobre test, y (b) cuantas anomalias (predict == -1) desaparecen y
cuantas aparecen. Como en test casi ningun dia tiene mas de un pais (la
ablacion de n_distinct_countries no puede mover nada), se agrega una prueba de
sensibilidad: forzar n_distinct_countries = 2 (valor crudo) en todo test y
contar cuantos dias pasan a anomalos. Solo lectura.

Uso (desde la raiz del repo): python scripts/evidencia/ablacion_features_isoforest.py
"""
import pickle
import sys
from pathlib import Path

import joblib
import pandas as pd
from scipy.stats import spearmanr

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "api"))
from app.scoring.features import ISOFOREST_FEATURE_COLS as COLS  # noqa: E402  (sin tensorflow)


def main() -> None:
    model = joblib.load(REPO / "scripts" / "models" / "isolation_forest.joblib")
    df = pd.read_parquet(REPO / "data" / "feature" / "isoforest_features.parquet")
    corte = df["date"].quantile(0.8)
    train, test = df[df["date"] <= corte], df[df["date"] > corte]
    X = test[COLS].to_numpy()
    d0, a0 = model.decision_function(X), model.predict(X) == -1
    print(f"corte={corte}; train={len(train)} test={len(test)}; anomalias test originales={a0.sum()} ({a0.mean():.2%})")
    print("\n| feature | mediana train (escalada) | filas test != mediana | Spearman(orig, ablada) |"
          " anomalias que desaparecen | anomalias que aparecen | anomalias test tras ablar |")
    print("|---|---|---|---|---|---|---|")
    for i, col in enumerate(COLS):
        mediana = train[col].median()
        Xa = X.copy()
        Xa[:, i] = mediana
        d, a = model.decision_function(Xa), model.predict(Xa) == -1
        print(f"| {col} | {mediana:.4f} | {(X[:, i] != mediana).sum()} | {spearmanr(d0, d).statistic:.4f} | "
              f"{(a0 & ~a).sum()} de {a0.sum()} | {(~a0 & a).sum()} | {a.sum()} |")

    with open(REPO / "data" / "feature" / "scaler_isoforest.pkl", "rb") as f:
        scaler = pickle.load(f)
    i = COLS.index("n_distinct_countries")
    mean, scale = scaler.mean_[i], scaler.scale_[i]
    print(f"\nn_distinct_countries > 1: train {((train[COLS[i]] * scale + mean) > 1.5).sum()} de {len(train)} dias; "
          f"test {((X[:, i] * scale + mean) > 1.5).sum()} de {len(test)}")
    Xs = X.copy()
    Xs[:, i] = (2 - mean) / scale
    a = model.predict(Xs) == -1
    print(f"sensibilidad, n_distinct_countries=2 en todo test: anomalias {a0.sum()} -> {a.sum()} "
          f"({a.mean():.1%} de los dias de test)")


if __name__ == "__main__":
    main()

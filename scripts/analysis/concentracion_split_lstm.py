"""Revision de particion (17/10): concentracion de secuencias LSTM por usuario,
dispersion del error entre usuarios y solapamiento de usuarios entre los splits
de IsolationForest (temporal) y LSTM (por usuario).
Informe: docs/analysis/revision_particion_datos_20261017.md.

Solo lectura, sin TensorFlow ni DB. Artefactos vigentes (set 02/09).

    .venv/Scripts/python scripts/analysis/concentracion_split_lstm.py
"""
from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
SH = REPO / "data" / "processed" / "score_hibrido"
CORTE = pd.Timestamp("2021-08-02")


def gini(x: np.ndarray) -> float:
    x = np.sort(x)
    n = len(x)
    return float((2 * np.arange(1, n + 1) - n - 1) @ x / (n * x.sum()))


def concentracion(lstm: pd.DataFrame) -> None:
    print("\n== 1. Secuencias por usuario, por split ==")
    filas = []
    for split, g in lstm.groupby("split"):
        c = g.groupby("uid").size().sort_values(ascending=False).to_numpy()
        tot = c.sum()
        filas.append({
            "split": split, "usuarios": len(c), "secuencias": tot,
            "top1_%": 100 * c[:1].sum() / tot, "top5_%": 100 * c[:5].sum() / tot,
            "top10_%": 100 * c[:10].sum() / tot,
            "usuarios_50%": int(np.searchsorted(np.cumsum(c), tot / 2) + 1),
            "mediana": np.median(c), "p90": np.percentile(c, 90), "max": c.max(), "min": c.min(),
            "gini": gini(c), "n_efectivo(1/HHI)": 1 / ((c / tot) ** 2).sum(),
        })
    print(pd.DataFrame(filas).round(2).to_string(index=False))


def dispersion(lstm: pd.DataFrame, umbral: float) -> None:
    print(f"\n== 2. Error de reconstruccion entre usuarios (umbral p95 train = {umbral:.4f}) ==")
    filas = []
    for split, g in lstm.groupby("split"):
        pu = g.groupby("uid").agg(med=("reconstruction_error", "median"),
                                  tasa=("reconstruction_error", lambda e: (e > umbral).mean()),
                                  n=("reconstruction_error", "size"))
        filas.append({
            "split": split,
            "tasa_global_%": 100 * (g.reconstruction_error > umbral).mean(),
            "tasa_media_por_usuario_%": 100 * pu.tasa.mean(),
            "tasa_usuario_p10_%": 100 * pu.tasa.quantile(.1), "tasa_usuario_p50_%": 100 * pu.tasa.median(),
            "tasa_usuario_p90_%": 100 * pu.tasa.quantile(.9),
            "usuarios_tasa_0": int((pu.tasa == 0).sum()),
            "err_med_usuario_IQR": pu.med.quantile(.75) - pu.med.quantile(.25),
            "err_med_usuario_CV": pu.med.std() / pu.med.mean(),
        })
    print(pd.DataFrame(filas).round(3).to_string(index=False))

    print("\n-- Sensibilidad en test: tasa de anomalia sin los k usuarios con mas secuencias --")
    t = lstm[lstm.split == "test"]
    orden = t.groupby("uid").size().sort_values(ascending=False).index
    for k in (0, 1, 3, 5, 10):
        r = t[~t.uid.isin(orden[:k])]
        print(f"  sin top-{k:<2}: {r.uid.nunique():>2} usuarios, {len(r):>6} secuencias, "
              f"tasa {100 * (r.reconstruction_error > umbral).mean():.2f} %, "
              f"error medio {r.reconstruction_error.mean():.4f}")

    print("\n-- Bootstrap por usuario (1000) de la tasa de anomalia en test --")
    rng = np.random.default_rng(42)
    pu = t.groupby("uid").agg(a=("reconstruction_error", lambda e: (e > umbral).sum()), n=("reconstruction_error", "size"))
    print(f"  Spearman(secuencias del usuario, tasa del usuario) = "
          f"{pu.n.corr(pu.a / pu.n, method='spearman'):.3f}")
    for lim in (10, 50):
        chicos = pu[pu.n < lim]
        print(f"  usuarios con <{lim} secuencias: {len(chicos)}, tasa media {100 * (chicos.a / chicos.n).mean():.1f} %")
    a, n = pu.a.to_numpy(), pu.n.to_numpy()
    bs = [a[i].sum() / n[i].sum() for i in (rng.integers(0, len(a), len(a)) for _ in range(1000))]
    print(f"  tasa {100 * a.sum() / n.sum():.2f} %, IC95 por usuario [{100 * np.percentile(bs, 2.5):.2f}; "
          f"{100 * np.percentile(bs, 97.5):.2f}] %")


def solapamiento(lstm: pd.DataFrame) -> None:
    print("\n== 3. Solapamiento de usuarios ISO (temporal) vs LSTM (por usuario) ==")
    iso = pd.read_parquet(SH / "isoforest_risk_full.parquet", columns=["uid", "date"])
    iso["date"] = pd.to_datetime(iso.date)
    iso_train = set(iso.loc[iso.date <= CORTE, "uid"])
    iso_test = set(pd.read_parquet(REPO / "scripts/models/isoforest_test_results.parquet", columns=["uid"]).uid)
    lst = {s: set(g.uid) for s, g in lstm.groupby("split")}
    print(f"  ISO: {iso.uid.nunique()} usuarios en total, train {len(iso_train)}, test {len(iso_test)}, "
          f"train∩test {len(iso_train & iso_test)}")
    print(f"  LSTM: {sum(map(len, lst.values()))} usuarios (solo los que cierran >=1 secuencia de 50)")
    for s in ("train", "val", "test"):
        print(f"  ISO-test ∩ LSTM-{s:<5}: {len(iso_test & lst[s]):>3}")
    print(f"  ISO-test sin ninguna secuencia LSTM: {len(iso_test - set().union(*lst.values()))}")


def main() -> None:
    lstm = pd.read_parquet(SH / "lstm_risk_full.parquet", columns=["uid", "split", "reconstruction_error"])
    umbral = pickle.load(open(REPO / "scripts/models/lstm_threshold.pkl", "rb"))
    print(f"lstm_risk_full: {len(lstm)} secuencias, {lstm.uid.nunique()} usuarios")
    concentracion(lstm)
    dispersion(lstm, float(umbral))
    solapamiento(lstm)


if __name__ == "__main__":
    main()

"""D3: raiz de artefactos con un IF que no ve type_entropy, avg_hour ni off_hours_ratio.

Procedimiento de Fase4 (n_estimators=200, max_samples='auto', contamination=0,02, random_state=42) sobre los dias de
train (<= corte) de data/processed/score_hibrido/isoforest_risk_full.parquet, escalados con el scaler vigente. Las
3 columnas se fijan en 0 en el escalado de train: los arboles no pueden partir por una columna constante (igual que
n_distinct_countries), asi que en servicio esos valores no influyen. Se valida primero que el mismo procedimiento con
las 8 columnas reproduce el IF vigente.

    python scripts/revision/d3_raiz.py --out data/sandbox/20261207/d/raiz_d3
"""
import argparse
import json
import pickle
import shutil
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import _score_common as sc  # noqa: E402

COLS = ["n_events", "n_distinct_types", "n_distinct_countries", "n_file_events", "n_login_events", "avg_hour",
        "off_hours_ratio", "type_entropy"]
FUERA = ["avg_hour", "off_hours_ratio", "type_entropy"]
ap = argparse.ArgumentParser()
ap.add_argument("--out", type=Path, required=True)
ap.add_argument("--control", action="store_true", help="arma el control: mismo procedimiento con las 8 columnas")
a = ap.parse_args()

# Entrada exacta del entrenamiento del IF vigente (T4, 16/11): features ya escaladas, pais constante.
ENTRADA = REPO / "data/sandbox/20261116/t4c/sin_pais/data/feature/isoforest_features.parquet"
df = pd.read_parquet(ENTRADA).sort_values("date").reset_index(drop=True)  # igual que Fase4
mask = (df["date"] <= sc.corte_para(df["date"])).to_numpy()
Xtr = df.loc[mask, COLS].to_numpy()
Xtr[:, COLS.index("n_distinct_countries")] = 0.0  # el vigente no usa el pais en ningun nodo: se entreno constante
vig = joblib.load(REPO / "scripts/models/isolation_forest.joblib")
base = IsolationForest(n_estimators=200, max_samples="auto", contamination=0.02, random_state=42, n_jobs=-1).fit(Xtr)
Xall = df[COLS].to_numpy()
Xall[:, COLS.index("n_distinct_countries")] = 0.0
repro = float(np.abs(vig.decision_function(Xall) - base.decision_function(Xall)).max())
print(f"reproduccion del IF vigente (Fase4 sobre {ENTRADA.name}, {int(mask.sum())} dias de train): max|delta decision|={repro:.3e}")
# No reproduce exacto (el vigente salio del pipeline de reentrenamiento): por eso se arma tambien un CONTROL con el
# mismo procedimiento y las 8 columnas; D3 se compara contra el control (aisla el efecto de las 3 columnas) y contra el vigente.

Xtr3 = Xtr.copy()
if not a.control:
    Xtr3[:, [COLS.index(c) for c in FUERA]] = 0.0
m3 = IsolationForest(n_estimators=200, max_samples="auto", contamination=0.02, random_state=42, n_jobs=-1).fit(Xtr3)

# referencia y nudos: mismas filas que la referencia vigente (dias de train de Fase6; sus features YA estan escaladas)
f6 = pd.read_parquet(REPO / "data/processed/score_hibrido/isoforest_risk_full.parquet")
train = (pd.to_datetime(f6["date"]).dt.date <= pd.Timestamp(sc.CORTE_TEMPORAL).date()).to_numpy()
X3 = f6[COLS].to_numpy().copy()
X3[:, COLS.index("n_distinct_countries")] = Xtr[0, COLS.index("n_distinct_countries")]
if not a.control:
    X3[:, [COLS.index(c) for c in FUERA]] = 0.0
uso = dict.fromkeys(COLS, 0)
for est, feats in zip(m3.estimators_, m3.estimators_features_):
    f = est.tree_.feature
    for i in f[f >= 0]:
        uso[COLS[feats[i]]] += 1
assert uso["n_distinct_countries"] == 0 and (a.control or all(uso[c] == 0 for c in FUERA)), uso
raw = m3.decision_function(X3)
if a.control:
    vref = np.sort(np.asarray(pickle.load(open(REPO / "models/score_hibrido/iso_train_reference.pkl", "rb"))))
    assert np.abs(np.sort(raw[train]) - vref).max() < 1e-12, "el control no reproduce la referencia vigente"
ref = raw[train]
risk = sc.to_risk_percentile(raw, ref, higher_is_riskier=False)
nudos = [float(np.quantile(risk[train], p)) for p in (0.80, 0.95, 0.99)]

R = a.out
for rel in ["data/feature/scaler_isoforest.pkl", "data/feature/scaler_lstm.pkl", "data/feature/type_encoding.pkl",
            "scripts/models/lstm_threshold.pkl", "scripts/models/lstm_autoencoder.keras",
            "models/score_hibrido/lstm_user_mean_error_train_reference.pkl", "models/score_hibrido/config_score_hibrido.json"]:
    (R / rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO / rel, R / rel)
(R / "scripts/models").mkdir(parents=True, exist_ok=True)
joblib.dump(m3, R / "scripts/models/isolation_forest.joblib")
with open(R / "models/score_hibrido/iso_train_reference.pkl", "wb") as f:
    pickle.dump(ref, f)
(R / "models/score_hibrido/iso_calibracion.json").write_text(json.dumps(
    {"version": 1, "corte": sc.CORTE_TEMPORAL, "n_dias_train": int(train.sum()), "nudos": nudos}, indent=1), encoding="utf-8")
(R / "resumen_d3.json").write_text(json.dumps({"reproduccion_max_delta": repro, "uso_features": uso, "nudos": nudos,
                                               "dias_train": int(train.sum())}, indent=1), encoding="utf-8")
print(f"raiz {R}: uso de features {uso}; ref {len(ref)} dias; nudos {np.round(nudos, 3).tolist()}")

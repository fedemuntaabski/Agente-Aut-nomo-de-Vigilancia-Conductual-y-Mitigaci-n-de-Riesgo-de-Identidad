"""Auditoria de notebooks, punto 3: efecto del StandardScaler de IsolationForest v1 ajustado con todas las filas
(Fase3 celda 11) frente a uno ajustado solo con date <= 2021-08-02, con el mismo IsolationForest vigente.
Solo lectura. python scripts/evidencia/auditoria_fuga_scaler_iso.py"""
import pickle
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

REPO = Path(__file__).resolve().parents[2]
COLS = ["n_events", "n_distinct_types", "n_distinct_countries", "n_file_events", "n_login_events", "avg_hour",
        "off_hours_ratio", "type_entropy"]
S = pickle.load(open(REPO / "data/feature/scaler_isoforest.pkl", "rb"))
df = pd.read_parquet(REPO / "data/feature/isoforest_features.parquet")
r = pd.DataFrame(S.inverse_transform(df[COLS].values), columns=COLS)
d = pd.to_datetime(df["date"]).dt.date
corte = pd.Timestamp("2021-08-02").date()
S2 = StandardScaler().fit(r[d <= corte])
print("escala relativa train/todo - 1:", np.round(S2.scale_ / S.scale_ - 1, 3).tolist())
IF = joblib.load(REPO / "scripts/models/isolation_forest.joblib")
te = r[d > corte]
a = IF.predict(S.transform(te.values)) == -1
b = IF.predict(S2.transform(te.values)) == -1
print(f"test {len(te)} dias | anomalias scaler-todo {a.sum()} | scaler-train {b.sum()} | cambian {int((a != b).sum())}")

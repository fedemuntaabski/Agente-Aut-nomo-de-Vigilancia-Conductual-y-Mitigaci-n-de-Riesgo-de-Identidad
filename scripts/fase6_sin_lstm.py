"""Reemplaza a Fase6_score_hibrido.ipynb en el pipeline sin LSTM (sexto /goal, 53_reentrenamiento_sin_lstm.md): solo la
parte que el camino por defecto usa, celdas 2 y 4 sin cambios de criterio. Escribe isoforest_risk_full.parquet, que leen
export_train_references.py --solo-iso y export_markov_reference.py. No toca config_score_hibrido.json: su unico productor
sigue siendo Fase6.
"""
import os
import pickle

import joblib
import pandas as pd

import _score_common as sc

sc.OUTPUT_DATA_DIR.mkdir(parents=True, exist_ok=True)
profile = pd.read_csv(os.environ.get("PFI_USER_PROFILE") or sc.REPO_DIR / "data" / "user_profile_entropy.csv")
profile["categoria"] = sc.clasificar_usuarios(profile)
valid_uids = set(profile.loc[profile["categoria"] == "valid", "uid"])
low_activity_uids = set(profile.loc[profile["categoria"] == "low_activity", "uid"])
with open(sc.FEATURE_DIR / "sequence_uid_map.pkl", "rb") as f:
    sequence_uid_map = set(pickle.load(f))
assert sequence_uid_map <= valid_uids, "hay secuencias de uids que no son 'valid'"

iso_model = joblib.load(sc.ISOFOREST_MODEL_DIR / "isolation_forest.joblib")
feature_cols = list(sc.ISO_COLS_V2) if sc.FEATURE_SET == "v2" else [
    "n_events", "n_distinct_types", "n_distinct_countries",
    "n_file_events", "n_login_events", "avg_hour", "off_hours_ratio", "type_entropy",
]
df_iso = pd.read_parquet(sc.FEATURE_DIR / "isoforest_features.parquet")
df_iso = df_iso[df_iso["uid"].isin(valid_uids | low_activity_uids)].copy()
df_iso = df_iso.sort_values("date").reset_index(drop=True)
split_date = sc.corte_para(df_iso["date"])
train_mask = df_iso["date"] <= split_date
df_iso["decision_function_raw"] = iso_model.decision_function(df_iso[feature_cols].values)
df_iso["is_anomaly"] = iso_model.predict(df_iso[feature_cols].values) == -1
df_iso["risk_score"] = sc.to_risk_percentile(
    df_iso["decision_function_raw"].values, df_iso.loc[train_mask, "decision_function_raw"].values, higher_is_riskier=False
)
salida = sc.OUTPUT_DATA_DIR / "isoforest_risk_full.parquet"
df_iso.to_parquet(salida, index=False)
print(f"{len(df_iso)} filas, {df_iso['uid'].nunique()} uids, train hasta {split_date} -> {salida}")

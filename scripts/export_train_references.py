"""Extrae, sin reentrenar nada, las distribuciones de referencia de train que
`_score_common.to_risk_percentile` necesita para normalizar scores nuevos en
tiempo real. Ambas distribuciones ya existen implícitamente en los notebooks
de Fase 4/6, pero no estaban persistidas como artefacto independiente.

- IsoForest: decision_function_raw de los días con date <= split_date (mismo
  criterio de split temporal de Fase4_forest.ipynb cell 2, quantile 0.8).
- LSTM: error de reconstrucción medio por usuario, calculado únicamente sobre
  los usuarios del split 'train' (columna ya guardada en lstm_risk_full.parquet
  por Fase6_score_hibrido.ipynb), igual que el criterio de Fase 6 cell 07a4aaaa.

Corre como ultimo paso del pipeline de reentrenamiento (despues de Fase6, ver
api/app/scoring/reentrenamiento_scheduler.py). No escribe
config_score_hibrido.json: su unico productor es Fase6_score_hibrido.ipynb
(celda a4ba4b06), donde se definen W_ISO, VIDA_MEDIA_DIAS y el piso.
"""
import pickle
import sys

import pandas as pd

import _score_common as sc

SCORE_HIBRIDO_DATA_DIR = sc.OUTPUT_DATA_DIR  # data/processed/score_hibrido (bajo PFI_OUTPUT_ROOT)
OUTPUT_DIR = sc.OUTPUT_MODEL_DIR  # models/score_hibrido


def export_iso_train_reference() -> None:
    df = pd.read_parquet(SCORE_HIBRIDO_DATA_DIR / "isoforest_risk_full.parquet")
    split_date = sc.corte_para(df["date"])  # R-5: corte fijo (antes p80, igual con los datos actuales)
    train_reference = df.loc[df["date"] <= split_date, "decision_function_raw"].to_numpy()

    out_path = OUTPUT_DIR / "iso_train_reference.pkl"
    with open(out_path, "wb") as f:
        pickle.dump(train_reference, f)
    print(f"iso_train_reference: {len(train_reference)} valores (split_date={split_date}) -> {out_path}")


def export_lstm_user_mean_error_train_reference() -> None:
    df = pd.read_parquet(SCORE_HIBRIDO_DATA_DIR / "lstm_risk_full.parquet")
    train_df = df[df["split"] == "train"]
    user_mean_error_train = train_df.groupby("uid")["reconstruction_error"].mean().to_numpy()

    out_path = OUTPUT_DIR / "lstm_user_mean_error_train_reference.pkl"
    with open(out_path, "wb") as f:
        pickle.dump(user_mean_error_train, f)
    print(f"lstm_user_mean_error_train_reference: {len(user_mean_error_train)} usuarios -> {out_path}")


if __name__ == "__main__":
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    export_iso_train_reference()
    if "--solo-iso" not in sys.argv:  # pipeline sin LSTM
        export_lstm_user_mean_error_train_reference()

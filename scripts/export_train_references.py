"""Extrae, sin reentrenar nada, las distribuciones de referencia de train que
`_score_common.to_risk_percentile` necesita para normalizar scores nuevos en
tiempo real. Ambas distribuciones ya existen implícitamente en los notebooks
de Fase 4/6, pero no estaban persistidas como artefacto independiente.

- IsoForest: decision_function_raw de los días con date <= split_date (mismo
  criterio de split temporal de Fase4_forest.ipynb cell 2, quantile 0.8).
- LSTM: error de reconstrucción medio por usuario, calculado únicamente sobre
  los usuarios del split 'train' (columna ya guardada en lstm_risk_full.parquet
  por Fase6_score_hibrido.ipynb), igual que el criterio de Fase 6 cell 07a4aaaa.
"""
import json
import pickle

import pandas as pd

import _score_common as sc

SCORE_HIBRIDO_DATA_DIR = sc.REPO_DIR / "data" / "processed" / "score_hibrido"
OUTPUT_DIR = sc.OUTPUT_MODEL_DIR  # models/score_hibrido

# Valores fijados en Fase6_score_hibrido.ipynb (celdas W_ISO / VIDA_MEDIA_DIAS):
# no son reentrenables, son parametros de combinacion ya elegidos y auditados.
W_ISO = 0.5
VIDA_MEDIA_DIAS = 3.0


def export_iso_train_reference() -> None:
    df = pd.read_parquet(SCORE_HIBRIDO_DATA_DIR / "isoforest_risk_full.parquet")
    split_date = df["date"].quantile(0.8)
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


def export_config_score_hibrido() -> None:
    """Escribe config_score_hibrido.json con los parametros de combinacion ya
    fijados en Fase6_score_hibrido.ipynb. No reentrena ni recalcula nada."""
    config = {
        "w_iso": W_ISO,
        "lstm_agregacion": "mean_error_percentil_usuario",
        "vida_media_dias": VIDA_MEDIA_DIAS,
        "umbrales": {k: list(v) for k, v in sc.DEFAULT_THRESHOLDS.items()},
        "regla_piso": {
            "nivel_minimo": "alto",
            "condicion": (
                "is_anomaly_iso (IsoForest, por dia) OR is_anomaly_lstm_user "
                "(LSTM, por usuario)"
            ),
        },
    }
    out_path = OUTPUT_DIR / "config_score_hibrido.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    print(f"config_score_hibrido: w_iso={W_ISO}, vida_media_dias={VIDA_MEDIA_DIAS} -> {out_path}")


if __name__ == "__main__":
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    export_iso_train_reference()
    export_lstm_user_mean_error_train_reference()
    export_config_score_hibrido()

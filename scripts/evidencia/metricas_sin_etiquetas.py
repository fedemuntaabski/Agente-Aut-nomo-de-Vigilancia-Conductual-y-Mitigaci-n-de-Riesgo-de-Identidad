"""Metricas SIN etiquetas de IsoForest, LSTM y score hibrido sobre los
artefactos de test existentes (PFI75, informe dataset_metricas_pfi75.md).

CLUE-LDS no trae ground truth (docs/general/verificacion_is_anomaly_origen.md),
asi que precision/recall/F1/ROC-AUC/FPR/matriz de confusion NO son calculables:
`is_anomaly` en los parquets es la prediccion del modelo, no una etiqueta.
Este script reporta lo que si se puede medir: tasas de anomalia, distribucion
de score/error, acuerdo entre modelos y distribucion de niveles del hibrido
(pre-decay, umbrales y regla_piso vigentes de config_score_hibrido.json).

Solo lectura: no reentrena, no escribe nada, solo imprime a stdout.
Hibrido: unicamente uids presentes en AMBOS parquets de test (cobertura completa);
el LSTM va agregado por usuario (media del error -> percentil vs referencia de train).

Invocar con el interprete de .venv:
    .venv\\Scripts\\python.exe scripts\\analysis\\metricas_sin_etiquetas.py
"""
from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import _score_common as sc  # noqa: E402

MODELS = REPO_ROOT / "scripts" / "models"
HIBRIDO = REPO_ROOT / "models" / "score_hibrido"
LSTM_USER_PERCENTIL_PISO = 95.0  # Fase6, lstm_user_agg


def cuantiles(s: pd.Series) -> dict:
    return {k: round(float(v), 4) for k, v in
            {"media": s.mean(), "p50": s.quantile(.5), "p95": s.quantile(.95),
             "p99": s.quantile(.99), "max": s.max()}.items()}


def main() -> None:
    iso = pd.read_parquet(MODELS / "isoforest_test_results.parquet")
    lstm = pd.read_parquet(MODELS / "lstm_test_results.parquet")
    cfg = json.load(open(HIBRIDO / "config_score_hibrido.json", encoding="utf8"))
    iso_ref = pickle.load(open(HIBRIDO / "iso_train_reference.pkl", "rb"))
    lstm_user_ref = pickle.load(open(HIBRIDO / "lstm_user_mean_error_train_reference.pkl", "rb"))
    thr = pickle.load(open(MODELS / "lstm_threshold.pkl", "rb"))

    print("== IsoForest (test, temporal, 1 fila = uid-dia) ==")
    print(f"filas={len(iso)} uids={iso.uid.nunique()} anomalias={int(iso.is_anomaly.sum())} "
          f"({iso.is_anomaly.mean()*100:.2f}%)")
    print("anomaly_score:", cuantiles(iso.anomaly_score))
    # sklearn: score mas bajo = mas anomalo; se verifica empiricamente
    print("score medio anomalo vs normal:",
          round(iso.loc[iso.is_anomaly, "anomaly_score"].mean(), 4),
          round(iso.loc[~iso.is_anomaly, "anomaly_score"].mean(), 4))

    print("\n== LSTM (test, split por uid, 1 fila = secuencia de 50) ==")
    print(f"secuencias={len(lstm)} uids={lstm.uid.nunique()} umbral_p95_train={thr:.4f} "
          f"anomalias={int(lstm.is_anomaly.sum())} ({lstm.is_anomaly.mean()*100:.2f}%)")
    print("reconstruction_error:", cuantiles(lstm.reconstruction_error))

    # Hibrido pre-decay, solo uids con ambos modelos
    user = lstm.groupby("uid")["reconstruction_error"].mean().rename("mean_err").reset_index()
    user["lstm_risk_user"] = sc.to_risk_percentile(user.mean_err.values, lstm_user_ref, True)
    piso_lstm = np.percentile(lstm_user_ref_pct := sc.to_risk_percentile(lstm_user_ref, lstm_user_ref, True),
                              LSTM_USER_PERCENTIL_PISO)
    user["is_anomaly_lstm_user"] = user.lstm_risk_user > piso_lstm
    df = iso.merge(user, on="uid", how="inner")
    df["risk_iso"] = sc.to_risk_percentile(df.anomaly_score.values, iso_ref, higher_is_riskier=False)
    df["hibrido"] = sc.combine_weighted_average(df.risk_iso.values, df.lstm_risk_user.values, cfg["w_iso"])
    umbrales = {k: tuple(v) for k, v in cfg["umbrales"].items()}
    piso = cfg["regla_piso"]["nivel_minimo"]
    df["nivel_sin_piso"] = [sc.assign_nivel(s, umbrales) for s in df.hibrido]
    df["nivel"] = [sc.assign_nivel_con_piso(s, a, b, umbrales, piso)
                   for s, a, b in zip(df.hibrido, df.is_anomaly, df.is_anomaly_lstm_user)]

    print("\n== Hibrido (pre-decay, uids con IsoForest y LSTM en test) ==")
    print(f"uids={df.uid.nunique()} filas uid-dia={len(df)} w_iso={cfg['w_iso']} umbrales={cfg['umbrales']}")
    print("risk_iso:", cuantiles(df.risk_iso))
    print("lstm_risk_user:", cuantiles(df.lstm_risk_user))
    print("hibrido:", cuantiles(df.hibrido))
    print("niveles sin piso:", df.nivel_sin_piso.value_counts().reindex(sc.NIVEL_ORDEN, fill_value=0).to_dict())
    print("niveles con piso:", df.nivel.value_counts().reindex(sc.NIVEL_ORDEN, fill_value=0).to_dict())
    print(f"uids con is_anomaly_lstm_user: {int(df.drop_duplicates('uid').is_anomaly_lstm_user.sum())}")

    print("\n== Acuerdo IsoForest vs LSTM (por uid, test) ==")
    a = set(iso.loc[iso.is_anomaly, "uid"])
    b = set(lstm.loc[lstm.is_anomaly, "uid"])
    comunes = set(iso.uid) & set(lstm.uid)
    print(f"uids test IF={iso.uid.nunique()} LSTM={lstm.uid.nunique()} interseccion={len(comunes)}")
    print(f"uids con anomalia IF={len(a)} LSTM={len(b)} ambos={len(a & b)} "
          f"Jaccard={len(a & b) / max(len(a | b), 1):.3f}")
    print("(IF y LSTM usan splits distintos: temporal vs por uid; el acuerdo es solo indicativo)")


if __name__ == "__main__":
    main()

"""B6: chequeos de correccion del vigente (no de rendimiento).

 b) iso_calibracion.json se reproduce desde la fuente que usa export_iso_calibracion.py.
 c) fuga temporal: la referencia del IF y la calibracion salen solo de dias <= corte.
 d) n_distinct_countries: cuantos nodos de los arboles del IF la usan.
 i) sesgo entre entrenamiento y servicio: decision_function del pipeline (Fase6) contra la del servicio (puntuar.py,
    DailyAggregateAccumulator) en los dias post-corte DEV.
 j) que significa el camino sin calibrar (menos de 3 dias de historia): fraccion de dias de train >= alto.

    python scripts/revision/b6_correccion.py
"""
import json
import pickle
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import _score_common as sc  # noqa: E402

OUT = REPO / "reports/revision_modelos/b6"
OUT.mkdir(parents=True, exist_ok=True)
res = {}
corte = pd.Timestamp(sc.CORTE_TEMPORAL).date()
cal = json.loads((REPO / "models/score_hibrido/iso_calibracion.json").read_text(encoding="utf-8"))
f6 = pd.read_parquet(REPO / "data/processed/score_hibrido/isoforest_risk_full.parquet")
res["fase6_columnas"] = list(f6.columns)
f6["d"] = pd.to_datetime(f6["date"]).dt.date
x = f6.loc[f6.d <= corte, "risk_score"].to_numpy()
nudos = [float(np.quantile(x, p)) for p in (0.80, 0.95, 0.99)]
res["b_calibracion"] = {"json": cal["nudos"], "recalculado": nudos, "n_json": cal["n_dias_train"], "n_recalculado": int(len(x)),
                        "max_abs_diff": float(np.max(np.abs(np.array(nudos) - np.array(cal["nudos"]))))}
ref = np.asarray(pickle.load(open(REPO / "models/score_hibrido/iso_train_reference.pkl", "rb")))
res["c_fuga"] = {"len_iso_train_reference": int(len(ref)), "dias_fase6_hasta_corte": int((f6.d <= corte).sum()),
                 "dias_fase6_despues_del_corte": int((f6.d > corte).sum()), "fecha_max_fase6": str(f6.d.max()),
                 "referencia_igual_a_dias_de_train": bool(len(ref) == int((f6.d <= corte).sum()))}
if "decision_function_raw" in f6:
    tr = np.sort(f6.loc[f6.d <= corte, "decision_function_raw"].to_numpy())
    res["c_fuga"]["referencia_coincide_con_decision_de_train"] = bool(len(tr) == len(ref) and np.allclose(np.sort(ref), tr, atol=1e-6))
    res["c_fuga"]["max_diff_referencia_vs_train"] = float(np.max(np.abs(np.sort(ref) - tr))) if len(tr) == len(ref) else None
iforest = joblib.load(REPO / "scripts/models/isolation_forest.joblib")
cols = list(getattr(iforest, "feature_names_in_", [])) or ["n_events", "n_distinct_types", "n_distinct_countries", "n_file_events",
                                                           "n_login_events", "avg_hour", "off_hours_ratio", "type_entropy"]
uso = dict.fromkeys(cols, 0)
nodos = 0
for est, feats in zip(iforest.estimators_, iforest.estimators_features_):
    f = est.tree_.feature
    for i in f[f >= 0]:
        uso[cols[feats[i]]] += 1
    nodos += int((f >= 0).sum())
res["d_uso_features"] = {"nodos_internos": nodos, "por_feature": uso, "contamination": iforest.contamination,
                         "n_estimators": len(iforest.estimators_), "max_samples": int(iforest.max_samples_)}
vig = pd.read_parquet(REPO / "data/benchmark/ampliado/scores_rev_vigente.parquet")
j = vig.merge(f6[["uid", "date", "decision_function_raw"]].astype({"date": str}), on=["uid", "date"], suffixes=("", "_f6"))
dd = (j.decision_function_raw - j.decision_function_raw_f6).abs()
umbral = float(iforest.offset_)
res["i_sesgo_train_servicio"] = {"dias_cruzados": int(len(j)), "con_diff_gt_1e-9": int((dd > 1e-9).sum()),
                                 "con_diff_gt_1e-4": int((dd > 1e-4).sum()), "max_diff": float(dd.max()),
                                 "anom_iso_distinto": int(((j.decision_function_raw < 0) != (j.decision_function_raw_f6 < 0)).sum())}
peor = j.loc[dd.sort_values(ascending=False).index[:10], ["uid", "date", "n_events", "decision_function_raw", "decision_function_raw_f6"]]
peor.to_csv(OUT / "b6i_mayores_diferencias.csv", index=False)
rt = f6.loc[f6.d <= corte, "risk_score"]
res["j_sin_calibrar"] = {"fraccion_train_risk_ge_70": float((rt >= 70).mean()), "fraccion_train_risk_ge_90": float((rt >= 90).mean()),
                         "nota": "sin calibrar (menos de 3 dias de historia) el umbral 70 cae en el percentil 70 de train: ~30 % de los dias tipicos quedaria >= alto"}
(OUT / "b6_correccion.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
print(json.dumps(res, indent=1, ensure_ascii=False, default=str))
print(peor.to_string(index=False))

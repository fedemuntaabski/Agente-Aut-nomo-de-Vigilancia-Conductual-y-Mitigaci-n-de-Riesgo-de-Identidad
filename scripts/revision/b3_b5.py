"""B3 (por componente), B4 (ranking), B5 (carga y concentracion) y B6h (sensibilidad a empates del percentil ISO).

Sobre CLUE DEV post-corte (scores_rev_vigente / scores_rev_control_1111) y las etiquetas de la analista
(reports/matriz_confusion/etiquetas_finales.csv, sha verificado). Escribe CSV en reports/revision_modelos/b3_b5/.

    python scripts/revision/b3_b5.py
"""
import hashlib
import os
import sys
from pathlib import Path

for k, v in {"SCORING_FAKE_REDIS": "1", "SCORING_TERCER_MODELO": "", "SCORING_DETECTOR_NOVEDAD": "",
             "SCORING_PAIS_NUEVO_NIVEL": ""}.items():
    os.environ[k] = v
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "api"))
sys.path.insert(0, str(REPO / "scripts/benchmark"))
sys.path.insert(0, str(REPO / "reports/matriz_confusion"))
import puntuar  # noqa: E402  (importa artifacts antes que pandas)
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import average_precision_score, matthews_corrcoef, roc_auc_score  # noqa: E402

import matriz_confusion as mc  # noqa: E402

OUT = REPO / "reports/revision_modelos/b3_b5"
OUT.mkdir(parents=True, exist_ok=True)
B = REPO / "data/benchmark/ampliado"
A = ["alto", "critico"]
FIN = REPO / "reports/matriz_confusion/etiquetas_finales.csv"
assert hashlib.sha256(FIN.read_bytes()).hexdigest().startswith("cbb8e5cc"), "etiquetas_finales cambio"

vig = pd.read_parquet(B / "scores_rev_vigente.parquet")
ctl = pd.read_parquet(B / "scores_rev_control_1111.parquet")
clave = pd.read_csv(REPO / "docs/etiquetado/clave.csv")
fin = pd.read_csv(FIN)
lab = clave[["caso_id", "uid", "date", "usuario", "estrato", "peso"]].merge(fin, on="caso_id")
lab["y"] = lab.veredicto_final == "merece_revision"


def componente(d):
    al = d.nivel_decay.isin(A)
    piso = al & d.anom_iso & (d.hibrido_decay < 70)
    umbral = al & ~piso & (d.hibrido >= 70)
    return np.select([~al, piso, umbral], ["", "piso_anomalia_if", "umbral_del_dia"], "arrastre_decaimiento")


for d in (vig, ctl):
    d["alerta"] = d.nivel_decay.isin(A)
    d["componente"] = componente(d)
ctl.loc[ctl.get("novedad_alerta", False) & ~ctl.nivel_decay_sin_novedad.isin(A), "componente"] = "novedad_al_nivel"

filas = []
for nombre, d in (("vigente", vig), ("default_1111", ctl)):
    j = lab.merge(d[["uid", "date", "alerta", "componente", "hibrido_decay", "hibrido", "risk_iso"]], on=["uid", "date"])
    for comp, g in d[d.alerta].groupby("componente"):
        e = j[j.alerta & (j.componente == comp)]
        tp, n = int(e.y.sum()), len(e)
        lo, hi = mc.wilson(tp, n)
        filas.append({"modelo": nombre, "componente": comp, "alertas_dev": len(g), "alertas_etiquetadas": n, "TP": tp,
                      "FP": n - tp, "precision": tp / n if n else np.nan, "wilson_inf": lo, "wilson_sup": hi})
b3 = pd.DataFrame(filas)
b3.to_csv(OUT / "b3_componentes.csv", index=False, float_format="%.4f")

# B4: ranking y metricas de decision adicionales (MCC, balanced accuracy), sobre los 403
r4 = []
for nombre, d in (("vigente", vig), ("default_1111", ctl)):
    j = lab.merge(d[["uid", "date", "alerta", "hibrido_decay", "hibrido", "risk_iso"]], on=["uid", "date"])
    y, w = j.y.to_numpy(), j.peso.to_numpy()
    for col in ("hibrido_decay", "hibrido", "risk_iso"):
        for pond, sw in (("sin_ponderar", None), ("ponderada", w)):
            r4.append({"modelo": nombre, "score": col, "ponderacion": pond,
                       "pr_auc": average_precision_score(y, j[col], sample_weight=sw),
                       "roc_auc": roc_auc_score(y, j[col], sample_weight=sw), "prevalencia": np.average(y, weights=sw)})
    p = j.alerta.to_numpy()
    for pond, sw in (("sin_ponderar", None), ("ponderada", w)):
        tp, fp, fn, tn = mc.celdas(p, y, sw)
        rec, spe = tp / (tp + fn), tn / (tn + fp)
        r4.append({"modelo": nombre, "score": "alerta (decision)", "ponderacion": pond,
                   "mcc": matthews_corrcoef(y, p, sample_weight=sw), "balanced_accuracy": (rec + spe) / 2,
                   "fpr": fp / (fp + tn)})
b4 = pd.DataFrame(r4)
b4.to_csv(OUT / "b4_ranking.csv", index=False, float_format="%.4f")
# precision@K / recall@K global sobre la muestra (no hay etiquetas para un presupuesto por dia: ver informe)
k4 = []
for nombre, d in (("vigente", vig), ("default_1111", ctl)):
    j = lab.merge(d[["uid", "date", "hibrido_decay"]], on=["uid", "date"]).sort_values("hibrido_decay", ascending=False)
    for K in (10, 20, 50, 105, 163):
        top = j.head(K)
        k4.append({"modelo": nombre, "K": K, "TP_en_topK": int(top.y.sum()), "precision_at_K": top.y.mean(),
                   "recall_at_K": top.y.sum() / j.y.sum()})
pd.DataFrame(k4).to_csv(OUT / "b4_precision_at_k.csv", index=False, float_format="%.4f")

# B5: carga y concentracion en la poblacion DEV post-corte
r5 = []
for nombre, d in (("vigente", vig), ("default_1111", ctl)):
    al = d[d.alerta]
    por_u = al.uid.value_counts()
    sem = d.assign(sem=pd.to_datetime(d.date).dt.to_period("W")).groupby("sem").alerta.mean()
    r5.append({"modelo": nombre, "usuario_dias": len(d), "alertas": len(al), "alert_rate": len(al) / len(d),
               "alert_rate_p90_semanal": sem.quantile(0.9), "usuarios": d.uid.nunique(), "usuarios_con_alerta": len(por_u),
               "top5_user_share": por_u.head(5).sum() / len(al), "max_alertas_un_usuario": int(por_u.iloc[0]),
               "alertas_por_dia_con_alguna_mediana": al.groupby("date").size().median(),
               "dias_calendario_con_alguna_alerta": al.date.nunique(), "dias_calendario": d.date.nunique()})
b5 = pd.DataFrame(r5)
b5.to_csv(OUT / "b5_carga.csv", index=False, float_format="%.4f")

# B6h: empates en iso_train_reference (scripts/revision/b6h_puntuar_empates.py): mismo camino con side="left"
ref = np.sort(-np.asarray(pd.read_pickle(REPO / "models/score_hibrido/iso_train_reference.pkl")))
q = -vig.decision_function_raw.to_numpy()
emp = np.searchsorted(ref, q, side="right") - np.searchsorted(ref, q, side="left")
izq = pd.read_parquet(B / "scores_rev_vigente_empates_izq.parquet")
m = vig.merge(izq, on=["uid", "date"], suffixes=("", "_izq"), validate="1:1")
b6 = pd.DataFrame([{
    "usuario_dias": len(vig), "con_empate_ge2": int((emp >= 2).sum()), "con_empate_ge10": int((emp >= 10).sum()),
    "empate_max": int(emp.max()), "delta_risk_iso_max": float((m.risk_iso - m.risk_iso_izq).abs().max()),
    "delta_hibrido_decay_max": float((m.hibrido_decay - m.hibrido_decay_izq).abs().max()),
    "cambios_de_nivel": int((m.nivel_decay != m.nivel_decay_izq).sum()),
    "cambios_de_alerta": int((m.nivel_decay.isin(A) != m.nivel_decay_izq.isin(A)).sum())}])
b6.to_csv(OUT / "b6h_empates.csv", index=False, float_format="%.4f")
cambios = m[m.nivel_decay != m.nivel_decay_izq][["uid", "date", "hibrido_decay", "hibrido_decay_izq", "nivel_decay", "nivel_decay_izq"]]
cambios.to_csv(OUT / "b6h_cambios_de_nivel.csv", index=False, float_format="%.4f")

pd.set_option("display.width", 220)
for n, t in (("B3", b3), ("B4", b4), ("B4 @K", pd.DataFrame(k4)), ("B5", b5), ("B6h", b6)):
    print("==", n); print(t.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
print("cambios de nivel (B6h):"); print(cambios.head(20).to_string(index=False))

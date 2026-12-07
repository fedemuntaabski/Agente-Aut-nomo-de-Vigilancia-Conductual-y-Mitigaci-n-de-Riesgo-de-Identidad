"""D: evaluacion de las variantes con los criterios preregistrados (docs/revision_modelos_20261207/04_criterios.md).

Variantes: vigente, D1, D1b, D2, D3 (+ control reentrenado), D4, D5. D6 (techo supervisado) aparte. Escribe
reports/revision_modelos/d/ y data/sandbox/20261207/d/alertas_variantes.parquet (para la entrega 2).

    python scripts/revision/d_evaluar.py
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, matthews_corrcoef, roc_auc_score
from sklearn.preprocessing import StandardScaler

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "reports/matriz_confusion"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import matriz_confusion as mc  # noqa: E402
from linea_base import COLS as LB, linea_base  # noqa: E402

OUT = REPO / "reports/revision_modelos/d"
OUT.mkdir(parents=True, exist_ok=True)
SB = REPO / "data/sandbox/20261207/d"
B = REPO / "data/benchmark/ampliado"
A = ["alto", "critico"]
FIN = REPO / "reports/matriz_confusion/etiquetas_finales.csv"
assert hashlib.sha256(FIN.read_bytes()).hexdigest().startswith("cbb8e5cc")

vig = pd.read_parquet(B / "scores_rev_vigente.parquet")
base = vig[["uid", "date"]].copy()
base["vigente"] = vig.nivel_decay.isin(A)
lb = linea_base().rename(columns={"n_events": "n_events_lb"})
v = vig.merge(lb, on=["uid", "date"], how="left", validate="1:1")
print(f"linea base: {int(v.n_events_lb.notna().sum())}/{len(v)} dias DEV cubiertos; n_events igual al del agregado en "
      f"{int((v.n_events_lb == v.n_events).sum())}")
ne = "n_events_lb"
supera = np.zeros(len(v), bool)
for c in LB:
    val = v[ne] if c == "n_events" else v[c]
    supera |= (val > 2 * v[f"{c}_p90"]).fillna(False).to_numpy() | (val > v[f"{c}_max"]).fillna(False).to_numpy()
poca = (v.dias_previos < 5).to_numpy()
base["D1"] = base.vigente & (supera | poca)
extra = (~poca) & (((v.lecturas >= 100) & (v.lecturas > 5 * v.lecturas_p90)) | ((v.borrados >= 100) & (v.borrados > 5 * v.borrados_p90))).to_numpy()
base["D1b"] = base.D1 | (~base.vigente & extra)
base["D4"] = base.vigente & vig.nivel.isin(A)
for tag, col in (("rev_d2", "D2"), ("rev_d3", "D3"), ("rev_d3_control", "D3_control"), ("rev_d5", "D5")):
    s = pd.read_parquet(B / f"scores_{tag}.parquet")[["uid", "date", "nivel_decay"]]
    base = base.merge(s.rename(columns={"nivel_decay": "n"}), on=["uid", "date"], how="left")
    base[col] = base.pop("n").isin(A)  # dia sin eventos tras la exclusion (D2) = sin alerta
VARS = ["vigente", "D1", "D1b", "D2", "D3_control", "D3", "D4", "D5"]
base.to_parquet(SB / "alertas_variantes.parquet", index=False)

clave = pd.read_csv(REPO / "docs/etiquetado/clave.csv")
fin = pd.read_csv(FIN)
lab = clave[["caso_id", "uid", "date", "usuario", "peso"]].merge(fin, on="caso_id").merge(base, on=["uid", "date"])
lab["y"] = lab.veredicto_final == "merece_revision"
mapa = pd.read_csv(REPO / "data/sandbox/20261111/etiquetado/mapa_uid.csv")
u34 = mapa.set_index("usuario").uid["U34"]
casos_f1 = pd.read_csv(REPO / "data/sandbox/20261207/f1/casos.csv").merge(mapa, on="usuario")
etiq = set(zip(clave.uid, clave.date)) | set(zip(casos_f1.uid, casos_f1.fecha))
base["etiquetado_o_en_entrega1"] = [k in etiq for k in zip(base.uid, base.date)]
base["semana"] = pd.to_datetime(base.date).dt.to_period("W")

filas = []
ref = {}
for var in VARS:
    al = base[var]
    rate, p90 = al.mean(), base.groupby("semana")[var].mean().quantile(0.9)
    tp, fp, fn, tn = mc.celdas(lab[var], lab.y)
    tpw, fpw, fnw, tnw = mc.celdas(lab[var], lab.y, lab.peso)
    pr_lo, pr_hi = mc.wilson(tp, tp + fp)
    rc_lo, rc_hi = mc.wilson(tp, tp + fn)
    f = {"variante": var, "alertas_dev": int(al.sum()), "fpr_alto_dev": rate, "p90_semanal": p90,
         "alertas_U34": int(base.loc[base.uid == u34, var].sum()),
         "alertas_sin_etiqueta_ni_entrega1": int((al & ~base.etiquetado_o_en_entrega1).sum()),
         "TP": tp, "FP": fp, "FN": fn, "TN": tn, "precision": tp / (tp + fp) if tp + fp else np.nan, "precision_lo": pr_lo,
         "precision_hi": pr_hi, "recall": tp / (tp + fn), "recall_lo": rc_lo, "recall_hi": rc_hi,
         "f1": 2 * tp / (2 * tp + fp + fn), "mcc": matthews_corrcoef(lab.y, lab[var]),
         "precision_pond": tpw / (tpw + fpw) if tpw + fpw else np.nan, "recall_pond": tpw / (tpw + fnw),
         "mcc_pond": matthews_corrcoef(lab.y, lab[var], sample_weight=lab.peso)}
    if var == "vigente":
        ref = f
    f["crit1_gate"] = bool(rate <= ref["fpr_alto_dev"] + 0.01 and p90 <= ref["p90_semanal"] + 0.01)
    f["crit2_etiquetas"] = bool(tp >= 10 and fp <= 70)
    filas.append(f)
t = pd.DataFrame(filas)
t.to_csv(OUT / "d_variantes.csv", index=False, float_format="%.4f")
# Que TP pierde cada variante y que FP saca (por caso)
det = lab[["caso_id", "usuario", "date", "categoria_final", "y"] + VARS]
det[(det[VARS].nunique(axis=1) > 1)].to_csv(OUT / "d_casos_que_cambian.csv", index=False)

# D6: techo supervisado, regresion logistica leave-one-user-out
feats = ["n_events", "n_distinct_types", "n_file_events", "n_login_events", "avg_hour", "off_hours_ratio", "type_entropy", "risk_iso"]
X = lab.merge(vig[["uid", "date"] + feats], on=["uid", "date"]).merge(lb, on=["uid", "date"])
for c in LB:
    val = X["n_events"] if c == "n_events" else X[c]
    X[f"r_{c}"] = np.log1p(val) - np.log1p(X[f"{c}_p90"].fillna(0))
X["dias_previos_log"] = np.log1p(X.dias_previos)
cols = feats + [f"r_{c}" for c in LB] + ["dias_previos_log"]
p = np.zeros(len(X))
for u in X.usuario.unique():
    te = (X.usuario == u).to_numpy()
    if X.y[~te].nunique() < 2:
        p[te] = X.y[~te].mean()
        continue
    s = StandardScaler().fit(X.loc[~te, cols])
    m = LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000).fit(s.transform(X.loc[~te, cols]), X.y[~te])
    p[te] = m.predict_proba(s.transform(X.loc[te, cols]))[:, 1]
vs = X.merge(vig[["uid", "date", "hibrido_decay"]], on=["uid", "date"]).hibrido_decay
d6 = pd.DataFrame([
    {"score": "D6 logistica LOUO (fuera de muestra)", "pr_auc": average_precision_score(X.y, p), "roc_auc": roc_auc_score(X.y, p),
     "pr_auc_pond": average_precision_score(X.y, p, sample_weight=X.peso), "roc_auc_pond": roc_auc_score(X.y, p, sample_weight=X.peso)},
    {"score": "vigente hibrido_decay", "pr_auc": average_precision_score(X.y, vs), "roc_auc": roc_auc_score(X.y, vs),
     "pr_auc_pond": average_precision_score(X.y, vs, sample_weight=X.peso), "roc_auc_pond": roc_auc_score(X.y, vs, sample_weight=X.peso)}])
d6.to_csv(OUT / "d6_techo.csv", index=False, float_format="%.4f")
pd.set_option("display.width", 250)
print(t.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
print(d6.to_string(index=False, float_format=lambda x: f"{x:.4f}"))

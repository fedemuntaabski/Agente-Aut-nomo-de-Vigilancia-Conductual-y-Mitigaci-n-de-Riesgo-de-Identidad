"""Tablas adicionales a partir de salida/metricas_resumen.csv (solo lectura, sin recomputar modelos):
sensibilidad de la precision a la prevalencia, resumen unico y falsas alertas por dia.

    python scripts/analysis/metricas/tablas_adicionales.py
"""
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent / "salida"
R = pd.read_csv(OUT / "metricas_resumen.csv")
R = R[R.estrato == "todas"].set_index(["conjunto", "modelo"])
NOMBRE = {"iso": "IsolationForest", "lstm": "LSTM AE", "hibrido": "Híbrido v1", "hibrido_decay": "Híbrido v1 + decay"}
PREV = [0.005, 0.01, 0.05, 0.10, 0.31]
FORMULA = "precisión = r·p / (r·p + f·(1-p)), con r = recall, f = FPR (medidos en P_sin) y p = prevalencia."


def prec(r, f, p):
    d = r * p + f * (1 - p)
    return r * p / d if d else float("nan")


def tex(nombre, cab, filas, spec, nota=None):
    L = [rf"\begin{{tabular}}{{{spec}}}", r"\toprule", " & ".join(cab) + r" \\", r"\midrule"]
    L += [" & ".join(f) + r" \\" for f in filas] + [r"\bottomrule", r"\end{tabular}"]
    if nota:
        L += ["", rf"\par\smallskip{{\footnotesize {nota}}}"]
    (OUT / nombre).write_text("\n".join(L) + "\n", encoding="utf-8")


def pc(x):
    return f"{100 * x:.1f}\\,\\%"


def rng(x, lo, hi):
    return f"{x:.2f} [{lo:.2f}--{hi:.2f}]"


# 1. sensibilidad a prevalencia (IC: extremos de los IC bootstrap marginales de recall y FPR; conservador)
filas, csv = [], []
for c in (70, 90):
    for m in ("iso", "hibrido", "hibrido_decay"):
        x = R.loc[("P_sin", m)]
        r, f = x[f"recall_{c}"], x[f"fpr_{c}"]
        cel = []
        for p in PREV:
            v = prec(r, f, p)
            lo = prec(x[f"recall_{c}_lo"], x[f"fpr_{c}_hi"], p)
            hi = prec(x[f"recall_{c}_hi"], x[f"fpr_{c}_lo"], p)
            csv.append({"corte": c, "modelo": m, "prevalencia": p, "recall": r, "fpr": f, "precision": v,
                        "precision_lo": lo, "precision_hi": hi})
            cel.append(f"{pc(v)} [{pc(lo)}--{pc(hi)}]")
        filas.append([f"$\\geq${c}", NOMBRE[m]] + cel)
pd.DataFrame(csv).to_csv(OUT / "tab_sensibilidad_prevalencia.csv", index=False)
nota = ("Precisión = $r\\,p/(r\\,p+f\\,(1-p))$, con recall $r$ y FPR $f$ medidos en P\\_sin; $p$ = prevalencia. "
        "IC 95\\,\\%: extremos de los IC bootstrap de $r$ y $f$ (cota conservadora). "
        "Con $f=0$ medido la precisión es 100\\,\\% por muestra finita, no por ausencia de falsos positivos. "
        "31\\,\\% = prevalencia del benchmark.")
tex("tab_sensibilidad_prevalencia.tex", ["Corte", "Modelo"] + [pc(p) for p in PREV], filas, "llccccc", nota)

# 2. resumen unico (corte >=70)
filas, csv = [], []
for m in NOMBRE:
    fila, d = [NOMBRE[m]], {"modelo": m}
    for c in ("P_sin", "P_con", "S1_sin"):
        x = R.loc[(c, m)]
        for k in ("roc_auc", "recall_70", "fpr_70"):
            fila.append(rng(x[k], x[k + "_lo"], x[k + "_hi"]))
            d[f"{c}_{k}"] = x[k]
    filas.append(fila)
    csv.append(d)
pd.DataFrame(csv).to_csv(OUT / "tab_resumen_unico.csv", index=False)
cab = ["Modelo"] + [f"{k}" for _ in range(3) for k in ("ROC-AUC", "Recall", "FPR")]
tex("tab_resumen_unico.tex", cab, filas, "l" + "c" * 9,
    "Conjuntos, en orden: P\\_sin (S2+S3 sin país), P\\_con (con país), S1\\_sin (sustitución). Corte $\\geq$70; IC 95\\,\\% bootstrap sobre víctimas.")

# 3. falsas alertas por dia (orden de magnitud)
NU = [10, 50, 100]
filas, csv = [], []
for m in ("iso", "lstm", "hibrido", "hibrido_decay"):
    x = R.loc[("P_sin", m)]
    f, lo, hi = x["fpr_70"], x["fpr_70_lo"], x["fpr_70_hi"]
    filas.append([NOMBRE[m], f"{f:.2f}"] + [f"{f * n:.1f} [{lo * n:.1f}--{hi * n:.1f}]" for n in NU])
    csv += [{"modelo": m, "fpr": f, "usuarios": n, "falsas_alertas_dia": f * n, "lo": lo * n, "hi": hi * n} for n in NU]
pd.DataFrame(csv).to_csv(OUT / "tab_falsas_alertas_dia.csv", index=False)
tex("tab_falsas_alertas_dia.tex", ["Modelo", "FPR"] + [f"{n} usuarios" for n in NU], filas, "lcccc",
    "Falsas alertas esperadas por día = FPR $\\times$ usuarios, corte $\\geq$70, P\\_sin. Orden de magnitud: supone un score por usuario-día "
    "y días sin actividad maliciosa; el FPR sale de víctimas DEV de CLUE-LDS, no de telemetría del agente, y en línea el score se evalúa por evento.")

print(FORMULA)

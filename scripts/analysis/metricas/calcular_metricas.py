"""Metricas de clasificacion (matriz de confusion, P/R/F1, ROC/PR) de los modelos v1 sobre el
benchmark etiquetado DEV (data/benchmark/ampliado/, scores_v1.parquet). Solo lectura.

Etiqueta (verdad de referencia, sintetica): positivo = usuario-dia de un mundo con eventos inyectados
(S1 sustitucion de cuenta, S2 exfiltracion, S3 fuera de horario); negativo = dias limpios de test de las
mismas victimas. Nunca se usa salida de un modelo como etiqueta.

Conjuntos:  P_sin  = S2_k2/k5/k10 + S3 sin pais (primarios del gate RF-21; principal)
            P_con  = ídem con pais inyectado;  S1_sin = sustitucion de cuenta sin pais
            P_sin_fuera_train = P_sin sin victimas in-sample del LSTM v1
Estratos de cobertura LSTM: todas / completa (chunks_cum>=1) / parcial (chunks_cum==0).
IC 95% por bootstrap remuestreando victimas (misma unidad que scripts/benchmark/metricas.py).

    python scripts/analysis/metricas/calcular_metricas.py [--n-boot 1000] [--seed 42]
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts" / "benchmark"))
from metricas import columnas  # noqa: E402  (reusa la definicion de score/alertas del benchmark)

RUN = REPO / "data" / "benchmark" / "ampliado"
OUT = Path(__file__).resolve().parent / "salida"
MODELOS = ["iso", "lstm", "hibrido", "hibrido_decay"]
NOMBRE = {"iso": "IsolationForest", "lstm": "LSTM AE", "hibrido": "Híbrido v1", "hibrido_decay": "Híbrido v1 + decay"}
PRIM = ["S2_k2", "S2_k5", "S2_k10", "S3"]
ESTRATOS = {"todas": None, "completa": True, "parcial": False}
TASAS = ["precision", "recall", "f1", "especificidad", "fpr", "accuracy", "bal_acc"]


def div(a, b):
    return a / b if b else np.nan


def conf(y, a):
    p = y == 1
    return int((a & p).sum()), int((a & ~p).sum()), int((~a & p).sum()), int((~a & ~p).sum())


def tasas(tp, fp, fn, tn):
    pr, rc, es = div(tp, tp + fp), div(tp, tp + fn), div(tn, tn + fp)
    return {"precision": pr, "recall": rc, "f1": div(2 * pr * rc, pr + rc) if pr == pr and rc == rc else np.nan,
            "especificidad": es, "fpr": 1 - es, "accuracy": div(tp + tn, tp + fp + fn + tn), "bal_acc": (rc + es) / 2}


def calcular(y, sc, a70, a90, con_conteos=True):
    d = {}
    if y.min() != y.max():
        d["roc_auc"], d["pr_auc"] = roc_auc_score(y, sc), average_precision_score(y, sc)
    else:
        d["roc_auc"] = d["pr_auc"] = np.nan
    for c, a in ((70, a70), (90, a90)):
        tp, fp, fn, tn = conf(y, a)
        if con_conteos:
            d |= {f"tp_{c}": tp, f"fp_{c}": fp, f"fn_{c}": fn, f"tn_{c}": tn}
        d |= {f"{k}_{c}": v for k, v in tasas(tp, fp, fn, tn).items()}
    return d


class Conjunto:
    """indices de positivos/negativos por victima de un conjunto."""

    def __init__(self, s, victimas, pos_mask):
        self.victimas = victimas
        v = s["uid"].isin(victimas)
        self.pos = {u: g.index.to_numpy() for u, g in s[v & pos_mask].groupby("uid")}
        self.neg = {u: g.index.to_numpy() for u, g in s[v & (s["world_id"] == -1) & s["victima"]].groupby("uid")}
        self.vacio = np.array([], dtype=int)

    def idx(self, vs):
        ip = np.concatenate([self.pos.get(u, self.vacio) for u in vs])
        ineg = np.concatenate([self.neg.get(u, self.vacio) for u in vs])
        return np.concatenate([ip, ineg]), np.r_[np.ones(len(ip), int), np.zeros(len(ineg), int)]


def filas_estrato(s, ii, y, cob):
    """{(estrato, modelo): metricas} sobre las filas ii."""
    out = {}
    for est, flag in ESTRATOS.items():
        m = np.ones(len(ii), bool) if flag is None else (cob[ii] == flag)
        for mod in MODELOS:
            if est == "parcial" and mod == "lstm":
                continue  # sin chunk cerrado el LSTM no aporta (risk=0 forzado): no hay modelo que evaluar
            jj, yy = ii[m], y[m]
            out[(est, mod)] = calcular(yy, s[f"score_{mod}"].to_numpy()[jj], s[f"a70_{mod}"].to_numpy()[jj],
                                       s[f"a90_{mod}"].to_numpy()[jj], con_conteos=False) if len(yy) else None
    return out


def evaluar(s, cj, cob, n_boot, rng):
    ii, y = cj.idx(cj.victimas)
    punto = {}
    for est, flag in ESTRATOS.items():
        m = np.ones(len(ii), bool) if flag is None else (cob[ii] == flag)
        for mod in MODELOS:
            if est == "parcial" and mod == "lstm" or not m.any():
                continue
            jj, yy = ii[m], y[m]
            punto[(est, mod)] = calcular(yy, s[f"score_{mod}"].to_numpy()[jj], s[f"a70_{mod}"].to_numpy()[jj],
                                         s[f"a90_{mod}"].to_numpy()[jj]) | {"n_pos": int(yy.sum()), "n_neg": int((yy == 0).sum())}
    reps = {k: [] for k in punto}
    for _ in range(n_boot):
        vs = rng.choice(cj.victimas, size=len(cj.victimas), replace=True)
        bi, by = cj.idx(vs)
        for k, v in filas_estrato(s, bi, by, cob).items():
            if v is not None and k in reps:
                reps[k].append(v)
    filas = []
    for (est, mod), d in punto.items():
        r = pd.DataFrame(reps[(est, mod)])
        fila = {"estrato": est, "modelo": mod, **d}
        for c in r.columns:
            fila[f"{c}_lo"], fila[f"{c}_hi"] = r[c].quantile(0.025), r[c].quantile(0.975)
        filas.append(fila)
    return pd.DataFrame(filas)


def por_escenario(s, victimas):
    filas = []
    neg = s[(s["world_id"] == -1) & s["victima"] & s["uid"].isin(victimas)].index.to_numpy()
    for (esc, pais), g in s[(s["world_id"] >= 0) & s["uid"].isin(victimas)].groupby(["escenario", "pais"]):
        ii = np.r_[g.index.to_numpy(), neg]
        y = np.r_[np.ones(len(g), int), np.zeros(len(neg), int)]
        for mod in MODELOS:
            filas.append({"escenario": esc, "pais": pais, "modelo": mod, "n_pos": len(g), "n_neg": len(neg),
                          **calcular(y, s[f"score_{mod}"].to_numpy()[ii], s[f"a70_{mod}"].to_numpy()[ii],
                                     s[f"a90_{mod}"].to_numpy()[ii])})
    return pd.DataFrame(filas)


# ---------- figuras ----------
def estilo():
    import matplotlib as mpl
    mpl.use("pdf")
    mpl.rcParams.update({"pdf.fonttype": 42, "font.family": "serif", "font.size": 9, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.25, "legend.frameon": False})


def fig_matrices(res, corte, nombre, titulo):
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 4, figsize=(11, 3.1))
    for ax, mod in zip(axs, MODELOS):
        r = res[(res.estrato == "todas") & (res.modelo == mod)].iloc[0]
        m = np.array([[r[f"tn_{corte}"], r[f"fp_{corte}"]], [r[f"fn_{corte}"], r[f"tp_{corte}"]]])
        pct = m / m.sum(axis=1, keepdims=True)
        ax.imshow(pct, cmap="Blues", vmin=0, vmax=1)
        ax.grid(False)
        for i in range(2):
            for j in range(2):
                ax.text(j, i, f"{m[i, j]:,}\n({pct[i, j]:.0%})".replace(",", "."), ha="center", va="center",
                        color="white" if pct[i, j] > 0.5 else "black")
        ax.set_xticks([0, 1], ["normal", "riesgoso"])
        ax.set_yticks([0, 1], ["normal", "riesgoso"])
        ax.set_xlabel("Predicho")
        ax.set_title(NOMBRE[mod], fontsize=9)
        ax.spines[:].set_visible(False)
    axs[0].set_ylabel("Real (etiqueta del benchmark)")
    fig.suptitle(titulo, fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / nombre)
    plt.close(fig)


def fig_curvas(s, cj, res, cob, nombre_roc, nombre_pr, titulo):
    import matplotlib.pyplot as plt
    ii, y = cj.idx(cj.victimas)
    fr, ax = plt.subplots(figsize=(4.2, 4))
    fp_, ap = plt.subplots(figsize=(4.2, 4))
    for mod, col in zip(MODELOS, ["#4c72b0", "#dd8452", "#2a2a2a", "#8c8c8c"]):
        sc = s[f"score_{mod}"].to_numpy()[ii]
        r = res[(res.estrato == "todas") & (res.modelo == mod)].iloc[0]
        f, t, _ = roc_curve(y, sc)
        ax.plot(f, t, color=col, lw=1.4, label=f"{NOMBRE[mod]} (AUC {r.roc_auc:.2f})")
        ax.plot(r.fpr_70, r.recall_70, "o", color=col, ms=4)
        p, rc, _ = precision_recall_curve(y, sc)
        ap.plot(rc, p, color=col, lw=1.4, label=f"{NOMBRE[mod]} (AP {r.pr_auc:.2f})")
        ap.plot(r.recall_70, r.precision_70, "o", color=col, ms=4)
    ax.plot([0, 1], [0, 1], ":", color="gray", lw=1)
    ax.set(xlabel="Tasa de falsos positivos", ylabel="Recall (tasa de verdaderos positivos)", title=titulo,
           xlim=(0, 1), ylim=(0, 1.02))
    ax.legend(fontsize=7, loc="lower right")
    prev = y.mean()
    ap.axhline(prev, ls=":", color="gray", lw=1, label=f"Azar (prevalencia {prev:.2f})")
    ap.set(xlabel="Recall", ylabel="Precision", title=titulo, xlim=(0, 1), ylim=(0, 1.02))
    ap.legend(fontsize=7, loc="upper right")
    for fg, nom in ((fr, nombre_roc), (fp_, nombre_pr)):
        fg.tight_layout()
        fg.savefig(OUT / nom)
        plt.close(fg)


# ---------- tablas .tex (booktabs; sin preambulo) ----------
def pct(x):
    return "--" if pd.isna(x) else f"{x:.2f}"


def ic(r, k):
    return "--" if pd.isna(r[k]) else f"{r[k]:.2f} [{r[k + '_lo']:.2f}--{r[k + '_hi']:.2f}]"


def tex(nombre, cab, filas, spec, caption=None):
    lineas = [rf"\begin{{tabular}}{{{spec}}}", r"\toprule", " & ".join(cab) + r" \\", r"\midrule"]
    lineas += [" & ".join(f) + r" \\" for f in filas]
    lineas += [r"\bottomrule", r"\end{tabular}", ""]
    (OUT / nombre).write_text("\n".join(lineas), encoding="utf-8")


def tablas(res, esc, tag):
    for c in (70, 90):
        r = res[res.estrato == "todas"]
        filas = []
        for mod in MODELOS:
            x = r[r.modelo == mod].iloc[0]
            filas.append([NOMBRE[mod]] + [f"{int(x[f'{k}_{c}']):,}".replace(",", r"\,") for k in ("tp", "fp", "fn", "tn")]
                         + [pct(x[f"{k}_{c}"]) for k in TASAS])
        tex(f"tab_confusion_{tag}_{c}.tex", ["Modelo", "TP", "FP", "FN", "TN", "Precisión", "Recall", "F1", "Espec.",
                                            "FPR", "Exactitud", "Exact. bal."], filas, "lrrrrrrrrrrr")
    filas = [[NOMBRE[m], ic(x, "roc_auc"), ic(x, "pr_auc"), ic(x, "recall_70"), ic(x, "fpr_70"), ic(x, "recall_90"), ic(x, "fpr_90")]
             for m in MODELOS for x in [res[(res.estrato == "todas") & (res.modelo == m)].iloc[0]]]
    tex(f"tab_auc_ic_{tag}.tex", ["Modelo", "ROC-AUC", "PR-AUC", "Recall $\\geq$70", "FPR $\\geq$70", "Recall $\\geq$90",
                                   "FPR $\\geq$90"], filas, "lllllll")
    filas = []
    for est in ("completa", "parcial"):
        for mod in MODELOS:
            q = res[(res.estrato == est) & (res.modelo == mod)]
            if q.empty:
                continue
            x = q.iloc[0]
            filas.append([est, NOMBRE[mod], f"{int(x.n_pos):,}".replace(",", r"\,"), f"{int(x.n_neg):,}".replace(",", r"\,"),
                          pct(x["roc_auc"]), pct(x["recall_70"]), pct(x["precision_70"]), pct(x["f1_70"]), pct(x["fpr_70"])])
    tex(f"tab_cobertura_{tag}.tex", ["Cobertura LSTM", "Modelo", "Pos.", "Neg.", "ROC-AUC", "Recall", "Precisión", "F1", "FPR"],
        filas, "llrrrrrrr")


def tabla_escenarios(esc):
    filas = []
    for (e, p), g in esc.groupby(["escenario", "pais"]):
        for mod in ("iso", "lstm", "hibrido"):
            x = g[g.modelo == mod].iloc[0]
            filas.append([e.replace("_", r"\_"), p.replace("_", r"\_"), NOMBRE[mod], pct(x["roc_auc"]), pct(x["pr_auc"]),
                          pct(x["recall_70"]), pct(x["precision_70"]), pct(x["f1_70"]), pct(x["fpr_70"])])
    tex("tab_escenarios_70.tex", ["Escenario", "País", "Modelo", "ROC-AUC", "PR-AUC", "Recall", "Precisión", "F1", "FPR"],
        filas, "lllrrrrrr")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-boot", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(a.seed)
    p = RUN / "scores_v1.parquet"
    s = columnas(pd.read_parquet(p)).reset_index(drop=True)
    hold = set(pd.read_parquet(RUN / "mundos.parquet").query("bench == 'HOLDOUT'").victima)
    assert not (hold & set(s["uid"])), "scores con victimas HOLDOUT: abortado"
    cob = (s["chunks_cum"] >= 1).to_numpy()
    vict = s[s["world_id"] >= 0].drop_duplicates("uid").set_index("uid")["split"]
    victimas = sorted(vict.index)
    pos_p = (s["world_id"] >= 0) & s["escenario"].isin(PRIM)
    sets = {"P_sin": (victimas, pos_p & (s["pais"] == "sin_pais")),
            "P_con": (victimas, pos_p & (s["pais"] == "con_pais")),
            "S1_sin": (victimas, s["escenario"].str.startswith("S1") & (s["pais"] == "sin_pais") & (s["world_id"] >= 0)),
            "P_sin_fuera_train": (sorted(vict.index[vict != "train"]), pos_p & (s["pais"] == "sin_pais"))}
    todo, cjs = [], {}
    for nom, (vs, mask) in sets.items():
        cjs[nom] = Conjunto(s, vs, mask)
        r = evaluar(s, cjs[nom], cob, a.n_boot, rng)
        r.insert(0, "conjunto", nom)
        todo.append(r)
        print(nom, "listo", flush=True)
    res = pd.concat(todo, ignore_index=True)
    res.to_csv(OUT / "metricas_resumen.csv", index=False)
    esc = por_escenario(s, victimas)
    esc.to_csv(OUT / "metricas_por_escenario.csv", index=False)

    estilo()
    for nom, titulo in (("P_sin", "S2 + S3 sin país"), ("P_con", "S2 + S3 con país"), ("S1_sin", "S1 sustitución, sin país")):
        r = res[res.conjunto == nom]
        for c in (70, 90):
            fig_matrices(r, c, f"matriz_confusion_{nom}_{c}.pdf", f"{titulo}: corte score $\\geq$ {c} (filas normalizadas)".replace("$\\geq$", "≥"))
        fig_curvas(s, cjs[nom], r, cob, f"roc_{nom}.pdf", f"pr_{nom}.pdf", titulo)
        tablas(r, esc, nom)
    tabla_escenarios(esc)
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    (OUT / "fuente.txt").write_text(f"scores_v1.parquet sha256={sha}\nseed={a.seed} n_boot={a.n_boot}\nvictimas={len(victimas)}\n", encoding="utf-8")
    print("salida en", OUT)


if __name__ == "__main__":
    main()

"""G, fase D: palancas preregistradas (docs/mejora_matriz_20261207/02_preregistro.md) medidas igual que el vigente.

P1 D1 y P1b D1b (confirmatorio), P2 D2' (si existe scores_rev_d2p.parquet), P2+D1, P3 D1+D4, P4 umbral unico sobre
hibrido_decay elegido en R1 (LOUO, optimista), P4b presupuesto de alertas, P5 techo supervisado (LOUO en la union),
P6 brecha de features. Escribe reports/revision_modelos/g/palancas_*.csv y palancas_resumen.json.

    python scripts/revision/g_palancas.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.preprocessing import StandardScaler

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import g_consolidar as gc  # noqa: E402
from linea_base import COLS as LB, linea_base  # noqa: E402

OUT = REPO / "reports/revision_modelos/g"
SB = REPO / "data/sandbox/20261207/g"
B = REPO / "data/benchmark/ampliado"
A = ["alto", "critico"]


def f1(p, y):
    tp = (p & y).sum()
    return 2 * tp / (p.sum() + y.sum()) if (p.sum() + y.sum()) else 0.0


def mejor_umbral(s, y):
    """Umbral que maximiza F1 (a igualdad, el mas alto: menos alertas)."""
    cand = np.unique(s)
    f = np.array([f1(s >= t, y) for t in cand])
    return float(cand[np.flatnonzero(f == f.max())[-1]])


def main():
    vig = pd.read_parquet(B / "scores_rev_vigente.parquet")
    base = pd.read_parquet(REPO / "data/sandbox/20261207/d/alertas_variantes.parquet")[["uid", "date", "vigente", "D1", "D1b", "D4"]]
    base = base.merge(vig[["uid", "date", "hibrido_decay", "nivel"]], on=["uid", "date"], validate="1:1")
    lb = linea_base()
    v = base.merge(lb, on=["uid", "date"], how="left", validate="1:1")
    supera = np.zeros(len(v), bool)
    for c in LB:
        supera |= (v[c] > 2 * v[f"{c}_p90"]).fillna(False).to_numpy() | (v[c] > v[f"{c}_max"]).fillna(False).to_numpy()
    base["puerta_d1"] = supera | (v.dias_previos < 5).to_numpy()
    assert (base.D1 == (base.vigente & base.puerta_d1)).all(), "la puerta no reproduce D1"
    base["P3_D1_D4"] = base.D1 & base.nivel.isin(A)
    u = pd.read_parquet(SB / "etiquetas_unidas.parquet")
    u = u[~u.nsps].drop(columns=["D2", "D3", "D4", "D5"])
    r1 = u[u.ronda == "R1"]
    # P4: umbral en R1 (todo R1) y LOUO dentro de R1
    t_r1 = mejor_umbral(r1.hibrido_decay.to_numpy(), r1.y.to_numpy())
    oof = np.zeros(len(r1), bool)
    t_por_usuario = {}
    for us in r1.usuario.unique():
        te = r1.usuario == us
        t = mejor_umbral(r1.hibrido_decay[~te].to_numpy(), r1.y[~te].to_numpy())
        t_por_usuario[us] = t
        oof[te.to_numpy()] = (r1.hibrido_decay[te] >= t).to_numpy()
    base["P4_umbral"] = base.hibrido_decay >= t_r1
    vars_ = ["vigente", "D1", "D1b", "P3_D1_D4", "P4_umbral"]
    d2p = B / "scores_rev_d2p.parquet"
    if d2p.exists():
        s = pd.read_parquet(d2p)[["uid", "date", "nivel_decay"]].rename(columns={"nivel_decay": "n2"})
        base = base.merge(s, on=["uid", "date"], how="left")
        base["P2_D2p"] = base.pop("n2").isin(A)  # dia sin eventos tras la exclusion = sin alerta
        base["P2_D2p_D1"] = base.P2_D2p & base.puerta_d1
        vars_ += ["P2_D2p", "P2_D2p_D1"]
    base["semana"] = pd.to_datetime(base.date).dt.to_period("W")
    base[["uid", "date", "puerta_d1"] + vars_].to_parquet(SB / "alertas_palancas.parquet", index=False)
    u = u.drop(columns=[c for c in vars_ if c in u]).merge(base[["uid", "date"] + vars_], on=["uid", "date"], validate="1:1")
    u34 = u.loc[u.usuario == "U34", "uid"].iat[0]
    filas = []
    for var in vars_:
        g = {"variante": var, "alertas_dev": int(base[var].sum()), "fpr_alto_dev": float(base[var].mean()),
             "p90_semanal": float(base.groupby("semana")[var].mean().quantile(0.9)), "alertas_U34": int(base.loc[base.uid == u34, var].sum())}
        for nombre, d, pesos in (("R1", u[u.ronda == "R1"], [None, "peso_diseno"]), ("R2", u[u.ronda == "R2"], [None, "peso_union"]),
                                 ("union", u, [None, "peso_union"])):
            for p in pesos:
                e = gc.evaluar(d, pred=var, peso=p)
                suf = f"{nombre}_{'pond' if p else 'sp'}"
                for k in ("TP", "FP", "FN", "TN", "precision", "recall", "f1", "mcc", "precision_wilson_inf", "precision_wilson_sup",
                          "recall_wilson_inf", "recall_wilson_sup", "precision_boot_inf", "precision_boot_sup", "recall_boot_inf",
                          "recall_boot_sup", "f1_boot_inf", "f1_boot_sup", "mcc_boot_inf", "mcc_boot_sup"):
                    if k in e:
                        g[f"{suf}_{k}"] = e[k]
        filas.append(g)
    t = pd.DataFrame(filas)
    ref = t.iloc[0]
    t["G_gate"] = (t.fpr_alto_dev <= ref.fpr_alto_dev + 0.01) & (t.p90_semanal <= ref.p90_semanal + 0.01)
    t["E1_r1"] = (t.R1_sp_TP >= 10) & (t.R1_sp_FP <= 70)
    t["E2_r2"] = (t.R2_sp_TP >= ref.R2_sp_TP) & (t.R2_sp_FP <= ref.R2_sp_FP)
    t["E5_union_pond"] = t.union_pond_recall >= ref.union_pond_recall - 1e-12
    t.to_csv(OUT / "palancas_variantes.csv", index=False, float_format="%.4f", lineterminator="\n")
    # deltas contra el vigente en la union, bootstrap pareado por usuario (sin ponderar y ponderado)
    dl = []
    us_, idx = np.unique(u.usuario.to_numpy(), return_inverse=True)
    y = u.y.to_numpy(bool)
    for var in vars_[1:]:
        for peso in (None, "peso_union"):
            w = np.ones(len(u)) if peso is None else u[peso].to_numpy(float)
            pu = np.zeros((len(us_), 8))
            for j, (col, m) in enumerate([(c, mk) for c in ("vigente", var) for mk in ("tp", "fp", "fn", "tn")]):
                p = u[col].to_numpy(bool)
                mask = {"tp": p & y, "fp": p & ~y, "fn": ~p & y, "tn": ~p & ~y}[m]
                np.add.at(pu[:, j], idx[mask], w[mask])

            def dif(s):
                a, b = gc.mets(*s[:4]), gc.mets(*s[4:])
                return [s[4] - s[0], s[5] - s[1], b["precision"] - a["precision"], b["recall"] - a["recall"], b["f1"] - a["f1"]]
            punto = dif(pu.sum(0))
            rng = np.random.default_rng(gc.SEMILLA)
            bs = np.array([dif(pu[rng.integers(0, len(us_), len(us_))].sum(0)) for _ in range(gc.REPLICAS)], float)
            fila = {"variante": var, "ponderacion": peso or "sin_ponderar"}
            for k, nombre in enumerate(["dTP", "dFP", "dprecision", "drecall", "dF1"]):
                ok = bs[:, k][~np.isnan(bs[:, k])]
                fila.update({nombre: punto[k], f"{nombre}_inf": np.percentile(ok, 2.5), f"{nombre}_sup": np.percentile(ok, 97.5)})
            dl.append(fila)
    dl = pd.DataFrame(dl)
    dl.to_csv(OUT / "palancas_deltas.csv", index=False, float_format="%.4f", lineterminator="\n")
    print(dl.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    for var in vars_[1:]:
        cambia = u[u[var] != u.vigente][["caso_id", "usuario", "y", "vigente", var, "categoria"]]
        print("==", var, "TP perdidos:", cambia[cambia.y & cambia.vigente].caso_id.tolist(), "TP ganados:", cambia[cambia.y & ~cambia.vigente].caso_id.tolist())
    # P4 LOUO optimista en R1
    r1o = r1.assign(P4_oof=oof)
    p4_oof = gc.evaluar(r1o, pred="P4_oof")
    # P4b presupuesto
    ndias = base.date.nunique()
    pres = []
    hd = np.sort(base.hibrido_decay.to_numpy())[::-1]
    for b in (1, 2, 5):
        k = b * ndias
        tk = float(hd[k - 1])
        d = u.assign(pk=u.hibrido_decay >= tk)
        e, ew = gc.evaluar(d, pred="pk"), gc.evaluar(d, pred="pk", peso="peso_union")
        pres.append({"alertas_por_dia": b, "k_dev": k, "umbral_hibrido_decay": tk, "TP": e["TP"], "FP": e["FP"], "FN": e["FN"],
                     "precision": e["precision"], "recall": e["recall"], "precision_pond": ew["precision"], "recall_pond": ew["recall"]})
    pres = pd.DataFrame(pres)
    pres.to_csv(OUT / "palancas_p4b_presupuesto.csv", index=False, float_format="%.4f", lineterminator="\n")
    # P5 techo supervisado LOUO en la union
    feats = ["n_events", "n_distinct_types", "n_file_events", "n_login_events", "avg_hour", "off_hours_ratio", "type_entropy", "risk_iso"]
    ce = pd.read_parquet(SB / "casos_errores.parquet")[["uid", "date", "publico", "comparticion"]]
    X = u.drop(columns=["risk_iso"]).merge(vig[["uid", "date"] + feats], on=["uid", "date"]).merge(lb, on=["uid", "date"], suffixes=("", "_lb")) \
        .merge(ce, on=["uid", "date"], suffixes=("", "_ce"))
    for c in LB:
        val = X["n_events_lb"] if c == "n_events" else X[c]
        X[f"r_{c}"] = np.log1p(val) - np.log1p(X[f"{c}_p90"].fillna(0))
    X["dias_previos_log"] = np.log1p(X.dias_previos)
    X["log_publico"], X["log_comparticion_ce"] = np.log1p(X.publico), np.log1p(X.comparticion_ce)
    cols_a = feats + [f"r_{c}" for c in LB] + ["dias_previos_log"]
    p5 = []
    for nombre, cols in (("P5a features del IF + linea base propia", cols_a),
                         ("P5b P5a + compartición y link público (parcialmente circular)", cols_a + ["log_publico", "log_comparticion_ce"])):
        p = np.zeros(len(X))
        for us in X.usuario.unique():
            te = (X.usuario == us).to_numpy()
            if X.y[~te].nunique() < 2:
                p[te] = X.y[~te].mean()
                continue
            sc = StandardScaler().fit(X.loc[~te, cols])
            m = LogisticRegression(C=1.0, class_weight="balanced", max_iter=5000).fit(sc.transform(X.loc[~te, cols]), X.y[~te])
            p[te] = m.predict_proba(sc.transform(X.loc[te, cols]))[:, 1]
        X[nombre[:3]] = p
        p5.append({"score": nombre, "pr_auc": average_precision_score(X.y, p), "roc_auc": roc_auc_score(X.y, p),
                   "pr_auc_pond": average_precision_score(X.y, p, sample_weight=X.peso_union),
                   "roc_auc_pond": roc_auc_score(X.y, p, sample_weight=X.peso_union),
                   "pr_auc_R2": average_precision_score(X.y[X.ronda == "R2"], p[(X.ronda == "R2").to_numpy()])})
    for s in ("hibrido_decay", "risk_iso"):
        p5.append({"score": f"vigente {s}", "pr_auc": average_precision_score(X.y, X[s]), "roc_auc": roc_auc_score(X.y, X[s]),
                   "pr_auc_pond": average_precision_score(X.y, X[s], sample_weight=X.peso_union),
                   "roc_auc_pond": roc_auc_score(X.y, X[s], sample_weight=X.peso_union),
                   "pr_auc_R2": average_precision_score(X.y[X.ronda == "R2"], X[s][X.ronda == "R2"])})
    p5 = pd.DataFrame(p5)
    p5["margen_2x"] = p5.pr_auc >= 2 * p5.loc[p5.score == "vigente hibrido_decay", "pr_auc"].iat[0]
    p5.to_csv(OUT / "palancas_p5_techo.csv", index=False, float_format="%.4f", lineterminator="\n")
    X[["caso_id", "usuario", "ronda", "y", "hibrido_decay", "P5a", "P5b"]].sort_values("P5a", ascending=False).head(40).to_csv(
        OUT / "palancas_p5_top40.csv", index=False, float_format="%.4f", lineterminator="\n")
    res = {"P4_umbral_R1": t_r1, "P4_umbrales_louo": {"min": min(t_por_usuario.values()), "max": max(t_por_usuario.values()),
                                                      "distintos": len(set(t_por_usuario.values()))},
           "P4_louo_R1_optimista": {k: p4_oof[k] for k in ("TP", "FP", "FN", "TN", "precision", "recall", "f1", "mcc")},
           "dias_dev": len(base), "fechas_dev": ndias}
    (OUT / "palancas_resumen.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 60)
    cols = ["variante", "alertas_dev", "fpr_alto_dev", "p90_semanal", "alertas_U34", "R1_sp_TP", "R1_sp_FP", "R1_sp_FN", "R2_sp_TP",
            "R2_sp_FP", "R2_sp_FN", "union_sp_TP", "union_sp_FP", "union_sp_FN", "union_sp_precision", "union_sp_recall", "union_sp_f1",
            "union_sp_mcc", "union_pond_precision", "union_pond_recall", "G_gate", "E1_r1", "E2_r2", "E5_union_pond"]
    print(t[cols].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(pres.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(p5.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()

"""H1 del tercer /goal: matriz de confusion exacta sobre LANL 2015 desde los scores ya guardados (dias.parquet).

No elige nada nuevo: predictor = umbral movil de evaluar_lanl.py (cuantil 1 - alfa de los 7 dias previos, sin
etiquetas; el OR usa 1 - alfa/3 por detector). ROC-AUC y PR-AUC ya estan con IC en resultados_<split>.json.
Unidades: usuario-dia y usuario (atacado: >= 1 alerta en sus dias de ataque; no atacado: >= 1 alerta en cualquier dia).
IC 95 % bootstrap por usuario (pesos), mismo esquema que evaluar_lanl.metricas. Mas precision@k diaria y alertas/dia.

    python scripts/lanl/clasificacion_lanl.py U_HOLDOUT [n_boot]
    python scripts/lanl/clasificacion_lanl.py novedad_nivel U_DEV   (H3, solo DEV)
    python scripts/lanl/clasificacion_lanl.py selftest
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "benchmark")]
from clasificacion import tasas  # noqa: E402
from evaluar_lanl import DET, DIR, VENTANA, conjunto, umbral_movil  # noqa: E402


def individual(x, c, alfa):
    al = np.zeros(len(x), bool)
    for d in sorted(x.day.unique()):
        ref = x[(x.day >= d - VENTANA) & (x.day < d)]
        sel = (x.day == d).to_numpy()
        if ref.day.nunique() >= 2:
            al[sel] = (x.loc[sel, c] > ref[c].quantile(1 - alfa)).to_numpy()
    return al


def conf_w(y, p, w):
    return {"tp": float(w[y & p].sum()), "fp": float(w[~y & p].sum()), "tn": float(w[~y & ~p].sum()), "fn": float(w[y & ~p].sum())}


def por_usuario(x, al):
    g = pd.DataFrame({"user": x["user"].to_numpy(), "y": x["label"].to_numpy(bool), "a": al})
    atac = g[g.y].groupby("user")["a"].any()
    resto = g[~g.user.isin(atac.index)].groupby("user")["a"].any()
    return pd.DataFrame({"y": np.r_[np.ones(len(atac), bool), np.zeros(len(resto), bool)],
                         "a": np.r_[atac.to_numpy(), resto.to_numpy()]}, index=np.r_[atac.index, resto.index])


def con_ic(y, p, inv, W):
    one = np.ones(len(y))
    c = conf_w(y, p, one)
    boot = [tasas(conf_w(y, p, w[inv] if inv is not None else w)) for w in W]
    t = tasas(c)
    return {"matriz": {k: int(v) for k, v in c.items()}, "prevalencia": round(float(y.mean()), 6),
            **{k: [round(v, 4), *np.nanpercentile([b[k] for b in boot], [2.5, 97.5]).round(4).tolist()]
               for k, v in t.items() if k in ("precision", "recall", "f1", "especificidad")}}


def precision_at_k(x, c, k):
    v = [g.nlargest(k, c)["label"].mean() for _, g in x.groupby("day")]
    vp = [g.nlargest(k, c)["label"].mean() for _, g in x.groupby("day") if g.label.any()]
    return {"media_todos_los_dias": round(float(np.mean(v)), 4), "media_dias_con_ataque": round(float(np.mean(vp)), 4) if vp else None,
            "dias": len(v), "dias_con_ataque": len(vp)}


def evaluar(split, n_boot=1000):
    x = conjunto(pd.read_parquet(DIR / "dias.parquet"), split).reset_index(drop=True)
    y = x["label"].to_numpy(bool)
    uu, inv = np.unique(x["user"].to_numpy(), return_inverse=True)
    rng = np.random.default_rng(42)
    Wu = [np.bincount(rng.integers(0, len(uu), len(uu)), minlength=len(uu)).astype(float) for _ in range(n_boot)]
    res = {"split": split, "fuente": str(DIR / "dias.parquet"), "filas": int(len(x)), "usuarios": int(len(uu)),
           "positivos": int(y.sum()), "prevalencia": round(float(y.mean()), 6), "n_boot": n_boot, "alfas": {}}
    for alfa in (0.05, 0.01):
        al_or, ok = umbral_movil(x, alfa)
        preds = {"or": al_or, **{c: individual(x, c, alfa) for c in DET}}
        r = {"filas_con_umbral": int(ok.sum())}
        xo = x[ok].reset_index(drop=True)
        uo, invo = np.unique(xo["user"].to_numpy(), return_inverse=True)
        idx = np.searchsorted(uu, uo)  # pesos de usuario del mismo bootstrap, restringidos a los usuarios con umbral
        Wo = [w[idx] for w in Wu]
        for nom, p in preds.items():
            p = p[ok]
            pu = por_usuario(xo, p)
            iu = np.searchsorted(uu, pu.index.to_numpy())
            r[nom] = {"usuario_dia": con_ic(y[ok], p, invo, Wo),
                      "usuario": con_ic(pu["y"].to_numpy(), pu["a"].to_numpy(), None, [w[iu] for w in Wu]),
                      "alertas_por_dia": round(float(pd.Series(p).groupby(xo["day"]).sum().mean()), 1)}
        res["alfas"][str(alfa)] = r
    res["precision_at_k"] = {c: {k: precision_at_k(x, c, k) for k in (10, 50)} for c in DET}
    out = DIR / f"clasificacion_{split}.json"
    out.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))


def destinos_nuevos(x):
    """n de la regla de la API (SCORING_DETECTOR_NOVEDAD=nivel) desde rareza = n + n/D, con D = expm1(log_dst)."""
    d = np.round(np.expm1(x["log_dst"].to_numpy()))
    return np.round(x["rareza"].to_numpy() * d / (d + 1)).astype(int)


def novedad_nivel(split, ventana=30, fpr=0.05, minimo=50, n_boot=1000):
    """H3 (38_novedad_nivel.md): alerta si destinos nuevos del usuario-dia > cuantil (1 - fpr) poblacional de los
    `ventana` dias previos (>= `minimo` muestras; si no, cold start sin alerta). Solo DEV: HOLDOUT ya usado."""
    if "HOLDOUT" in split:
        sys.exit("H3 se mide solo en DEV (referencia); HOLDOUT de LANL 2015 ya usado")
    x = conjunto(pd.read_parquet(DIR / "dias.parquet"), split).reset_index(drop=True)
    x["n_nuevos"] = destinos_nuevos(x)
    y = x["label"].to_numpy(bool)
    al = np.zeros(len(x), bool); ok = np.zeros(len(x), bool)
    for d in sorted(x.day.unique()):
        ref = x.loc[(x.day >= d - ventana) & (x.day < d), "n_nuevos"]
        sel = (x.day == d).to_numpy()
        if len(ref) >= minimo:
            ok[sel] = True
            al[sel] = x.loc[sel, "n_nuevos"].to_numpy() > float(np.quantile(ref, 1 - fpr))
    uu, inv = np.unique(x["user"].to_numpy(), return_inverse=True)
    rng = np.random.default_rng(42)
    W = [np.bincount(rng.integers(0, len(uu), len(uu)), minlength=len(uu)).astype(float)[inv] for _ in range(n_boot)]
    res = {"split": split, "ventana": ventana, "fpr_pedida": fpr, "filas": int(len(x)), "filas_con_umbral": int(ok.sum()),
           "positivos_con_umbral": int(y[ok].sum()), "usuario_dia": con_ic(y[ok], al[ok], None, [w[ok] for w in W]),
           "alertas_por_dia": round(float(pd.Series(al[ok]).groupby(x.loc[ok, "day"].to_numpy()).sum().mean()), 1),
           "fpr_observada": round(float(al[ok & ~y].mean()), 4)}
    out = DIR / f"novedad_nivel_{split}.json"
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


def selftest():
    y = np.array([1, 1, 0, 0, 0], bool); p = np.array([1, 0, 1, 0, 0], bool)
    c = conf_w(y, p, np.ones(5))
    assert c == {"tp": 1, "fp": 1, "tn": 2, "fn": 1}
    x = pd.DataFrame({"user": ["a", "a", "b", "c"], "label": [True, False, False, False], "day": [1, 2, 1, 1], "s": [3, 9, 1, 2]})
    pu = por_usuario(x, np.array([False, True, False, True]))
    assert not pu.loc["a", "a"] and pu.loc["c", "a"] and pu.loc["a", "y"]  # alerta fuera del ataque no cuenta para el atacado
    assert precision_at_k(x, "s", 1)["media_todos_los_dias"] == 0.5
    r = pd.DataFrame({"rareza": [0.0, 1.5, 2.0, 1 + 1 / 3], "log_dst": np.log1p([4, 2, 1, 3])})
    assert destinos_nuevos(r).tolist() == [0, 1, 1, 1]  # n + n/D -> n, incluso con todos nuevos (n = D)
    print("selftest OK")


if __name__ == "__main__":
    if sys.argv[1] == "selftest":
        selftest()
    elif sys.argv[1] == "novedad_nivel":
        novedad_nivel(sys.argv[2])
    else:
        evaluar(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1000)

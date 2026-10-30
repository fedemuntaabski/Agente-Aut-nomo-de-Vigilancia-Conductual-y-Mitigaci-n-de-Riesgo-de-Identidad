"""R4 del quinto /goal (11e_protocolo_goal5.md): subir la deteccion cambiando como se alerta, sin modelo nuevo.
Exploratorio: LANL 2015 DEV ya se miro. Carga en LANL 2017 dias 1-30; dias 31-90 no se leen.

    python scripts/lanl/alertado.py selftest
    python scripts/lanl/alertado.py lanl2015 SALIDA.json
    python scripts/lanl/alertado.py lanl2017 DIR_DIAS SALIDA.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "benchmark")]
from clasificacion_lanl import con_ic, individual, por_usuario, precision_at_k  # noqa: E402
from evaluar_lanl import DET, DIR, conjunto, umbral_movil  # noqa: E402
import evaluar_lanl2017 as L17  # noqa: E402

SEMIVIDA = 3.0
KS = (10, 50)


def rareza_decaida(x, col="rareza", semivida=SEMIVIDA):
    """s_d = v_d + 0,5^(dias desde el anterior / semivida) * s_previo, por usuario."""
    x = x.sort_values(["user", "day"])
    u, d, v = x["user"].to_numpy(), x["day"].to_numpy(float), x[col].to_numpy(float)
    s = np.zeros(len(x))
    for i in range(len(x)):
        s[i] = v[i] if i == 0 or u[i] != u[i - 1] else v[i] + 0.5 ** ((d[i] - d[i - 1]) / semivida) * s[i - 1]
    return pd.Series(s, index=x.index)


def tope_diario(x, cols, k):
    """Top-k por dia, por el maximo de percentiles dentro del dia."""
    p = x.groupby("day")[cols].rank(pct=True).max(axis=1)
    return (p.groupby(x["day"]).rank(method="first", ascending=False) <= k).to_numpy()


def bootstrap(x, n_boot=1000):
    uu = np.unique(x["user"].to_numpy())
    rng = np.random.default_rng(42)
    return uu, [np.bincount(rng.integers(0, len(uu), len(uu)), minlength=len(uu)).astype(float) for _ in range(n_boot)]


def dias_hasta_alerta(x, al):
    g = pd.DataFrame({"user": x["user"].to_numpy(), "day": x["day"].to_numpy(), "y": x["label"].to_numpy(bool), "a": al})
    v = []
    for _, h in g[g.user.isin(g.loc[g.y, "user"])].groupby("user"):
        t0 = h.loc[h.y, "day"].min()
        a = h.loc[h.a & (h.day >= t0), "day"]
        v.append(None if a.empty else int(a.min() - t0))
    ok = [d for d in v if d is not None]
    return {"atacados": len(v), "alertados": len(ok), "mediana_dias": float(np.median(ok)) if ok else None}


def eval_pred(x, p, uu, Wu):
    y = x["label"].to_numpy(bool)
    _, inv = np.unique(x["user"].to_numpy(), return_inverse=True)
    idx = np.searchsorted(uu, np.unique(x["user"].to_numpy()))
    Wo = [w[idx] for w in Wu]
    pu = por_usuario(x, p)
    iu = np.searchsorted(uu, pu.index.to_numpy())
    return {"usuario_dia": con_ic(y, p, inv, Wo), "usuario": con_ic(pu["y"].to_numpy(), pu["a"].to_numpy(), None, [w[iu] for w in Wu]),
            "alertas_por_dia": round(float(pd.Series(p).groupby(x["day"].to_numpy()).sum().mean()), 1),
            "hasta_alerta": dias_hasta_alerta(x, p)}


def por_semana(x, al):
    """Una alerta por usuario y semana. Positivo: semana con ataque."""
    g = pd.DataFrame({"user": x["user"].to_numpy(), "sem": (x["day"].to_numpy() - 1) // 7, "label": x["label"].to_numpy(bool), "a": al})
    return g.groupby(["user", "sem"], as_index=False).agg(label=("label", "any"), a=("a", "any")).rename(columns={"sem": "day"})


def lanl2015(salida):
    res = {}
    for split in ("T_DEV", "U_DEV"):
        x = conjunto(pd.read_parquet(DIR / "dias.parquet"), split).reset_index(drop=True)
        x["rareza_dec"] = rareza_decaida(x)
        uu, Wu = bootstrap(x)
        r = {"filas": int(len(x)), "positivos": int(x.label.sum()), "prevalencia": round(float(x.label.mean()), 6)}
        for alfa in (0.05, 0.01):
            al_or, ok = umbral_movil(x, alfa)
            ind = np.column_stack([individual(x, c, alfa) for c in DET])
            xo = x[ok].reset_index(drop=True)
            r[str(alfa)] = {"base_or": eval_pred(xo, al_or[ok], uu, Wu),
                            "v2_acuerdo_2": eval_pred(xo, (ind.sum(1) >= 2)[ok], uu, Wu),
                            "v4_novedad_decaida": eval_pred(xo, individual(x, "rareza_dec", alfa)[ok], uu, Wu)}
            sem = por_semana(xo, al_or[ok])
            r[str(alfa)]["v1_usuario_semana"] = {**con_ic(sem["label"].to_numpy(), sem["a"].to_numpy(),
                                                          np.searchsorted(uu, sem["user"].to_numpy()), Wu),
                                                 "alertas_por_semana": round(float(sem.groupby("day").a.sum().mean()), 1)}
        for k in KS:
            r[f"v3_tope_{k}"] = eval_pred(x, tope_diario(x, DET, k), uu, Wu)
        x["maxpct"] = x.groupby("day")[DET].rank(pct=True).max(axis=1)
        r["precision_at_k"] = {c: {k: precision_at_k(x, c, k) for k in KS} for c in (*DET, "maxpct", "rareza_dec")}
        res[split] = r
    Path(salida).write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(json.dumps({s: {a: {k: (v["usuario_dia"] if "usuario_dia" in v else v) for k, v in r[a].items()} for a in ("0.05", "0.01")} for s, r in res.items()}, indent=1))


def lanl2017(dir_dias, salida):
    fs = sorted(Path(dir_dias).glob("wls_day-*.parquet"))[:30]
    t = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    t = t[t.user.str.match(r"^User\d+$")]
    assert t.day.max() <= 30
    x = L17.dias_usuario(t).sort_values(["day", "user"]).reset_index(drop=True)
    from sklearn.ensemble import IsolationForest
    iso = IsolationForest(n_estimators=200, random_state=0, n_jobs=-1).fit(np.log1p(x[L17.ISO_COLS]))
    x["iso_host"] = -iso.decision_function(np.log1p(x[L17.ISO_COLS]))
    det = ["nov_destino", "nov_proceso", "iso_host"]
    res = {"filas": int(len(x)), "usuarios": int(x.user.nunique()), "dias": [int(x.day.min()), int(x.day.max())]}
    # regla de novedad de la API (38_), criterio del veredicto
    al = np.zeros(len(x), bool); ok = np.zeros(len(x), bool)
    for d in sorted(x.day.unique()):
        ref = x.loc[(x.day >= d - 30) & (x.day < d), "nov_destino"]
        sel = (x.day == d).to_numpy()
        if len(ref) >= 50:
            ok[sel] = True
            al[sel] = x.loc[sel, "nov_destino"].to_numpy() > float(np.quantile(ref, 0.95))
    rng = np.random.default_rng(42)
    g = pd.DataFrame({"u": x.user[ok].to_numpy(), "a": al[ok]}).groupby("u")["a"].agg(["sum", "size"]).to_numpy()
    bs = [(lambda s: g[s, 0].sum() / g[s, 1].sum())(rng.integers(0, len(g), len(g))) for _ in range(1000)]
    res["novedad_regla_38"] = {"usuario_dias": int(ok.sum()), "fpr": round(float(al[ok].mean()), 4), "ic95": np.quantile(bs, [.025, .975]).round(4).tolist(),
                               "alertas_por_dia": round(float(pd.Series(al[ok]).groupby(x.day[ok].to_numpy()).sum().mean()), 1)}
    x["nov_dec"] = rareza_decaida(x, "nov_destino")
    for alfa in (0.05, 0.01):
        o = {}
        ind = np.column_stack([individual(x, c, alfa) for c in det])
        ref_ok = x.day >= sorted(x.day.unique())[2]
        o["or_alfa_tercios"] = np.column_stack([individual(x, c, alfa / 3) for c in det]).any(1)
        o["v2_acuerdo_2"] = ind.sum(1) >= 2
        o["v4_novedad_decaida"] = individual(x, "nov_dec", alfa)
        r = {}
        for k, v in o.items():
            r[k] = {"fpr": round(float(v[ref_ok].mean()), 4), "alertas_por_dia": round(float(pd.Series(v[ref_ok]).groupby(x.day[ref_ok].to_numpy()).sum().mean()), 1)}
        s = pd.DataFrame({"u": x.user, "s": (x.day - 1) // 7, "a": o["or_alfa_tercios"]}).groupby(["u", "s"]).a.any()
        r["v1_usuario_semana"] = {"tasa": round(float(s.mean()), 4), "alertas_por_semana": round(float(s.groupby("s").sum().mean()), 1)}
        res[str(alfa)] = r
    Path(salida).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


def selftest():
    x = pd.DataFrame({"user": ["a", "a", "a", "b"], "day": [1, 2, 5, 1], "v": [1.0, 0.0, 0.0, 2.0]})
    s = rareza_decaida(x, "v")
    assert s.tolist() == [1.0, 0.5 ** (1 / 3), 0.5 ** (4 / 3), 2.0] or abs(s.iloc[2] - 0.5 ** (4 / 3)) < 1e-12
    x = pd.DataFrame({"day": [1, 1, 1, 2], "a": [1.0, 2.0, 3.0, 1.0], "b": [3.0, 2.0, 1.0, 1.0]})
    assert tope_diario(x, ["a", "b"], 1).sum() == 2  # uno por dia
    d = pd.DataFrame({"user": ["a", "a"], "day": [1, 3], "label": [True, False]})
    assert dias_hasta_alerta(d, np.array([False, True]))["mediana_dias"] == 2
    w = por_semana(pd.DataFrame({"user": ["a", "a", "a"], "day": [1, 2, 8], "label": [False, True, False]}), np.array([True, False, False]))
    assert w.label.tolist() == [True, False] and w.a.tolist() == [True, False]
    print("selftest OK")


if __name__ == "__main__":
    a = sys.argv
    {"selftest": selftest, "lanl2015": lambda: lanl2015(a[2]), "lanl2017": lambda: lanl2017(a[2], a[3])}[a[1]]()

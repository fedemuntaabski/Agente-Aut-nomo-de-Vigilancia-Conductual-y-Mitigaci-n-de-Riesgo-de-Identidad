"""LANL 2017 dias 1-30 (11d_protocolo_goal4.md, enmienda 1): arranque en frio y Markov sobre procesos, exploratorio.

Ref = dias 1-15; evaluacion = usuarios con primer proceso en dias 16-30, primeros 3 dias activos. Dias 31-90 no se tocan.

    python scripts/lanl/frio_lanl2017.py DIR_ORDEN SALIDA.json
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import _score_common as sc  # noqa: E402
from export_markov_reference import llr_dia, sumar, transiciones  # noqa: E402

TOP, FIN_REF = 200, 15
PCT = 0.95


def sorpresa_dia(seq, pop, q):
    a, b, tot = sc.MARKOV_INICIO, sc.MARKOV_INICIO, 0.0
    for c in seq:
        tot -= sc.markov_logp(pop, q, a, b, c)
        a, b = b, c
    return tot / len(seq)


def simbolos(ev):
    top = [p for p, _ in Counter(ev.proceso[ev.day <= FIN_REF]).most_common(TOP)]
    idx = {p: i for i, p in enumerate(top)}
    otro = len(top)
    ev["s"] = [sc.markov_simbolo(idx.get(p, otro), (t % 86400) // 3600) for p, t in zip(ev.proceso, ev.time)]
    return (otro + 1) * sc.MARKOV_FRANJAS


def fpr(x, col, rng):
    u = x.groupby("user")[col].agg(["sum", "size"]).to_numpy()
    bs = [(lambda s: u[s, 0].sum() / u[s, 1].sum())(rng.integers(0, len(u), len(u))) for _ in range(1000)]
    return {"fpr": round(float(x[col].mean()), 4), "ic95": [round(float(q), 4) for q in np.quantile(bs, [.025, .975])],
            "alertas": int(x[col].sum()), "usuarios_con_alerta": int(x[x[col]].user.nunique())}


def main(dir_orden, salida):
    fs = sorted(Path(dir_orden).glob("wls_day-*.parquet"))
    assert len(fs) == 30, len(fs)
    ev = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    ev = ev[ev.user.str.match(r"^User\d+$")].sort_values(["user", "time"], kind="stable").reset_index(drop=True)
    ev["day"] = ev.time // 86400 + 1
    assert ev.day.max() <= 30
    K = simbolos(ev)
    ref = ev[ev.day <= FIN_REF]
    q = np.bincount(ref.s, minlength=K) + 1.0
    q /= q.sum()
    dias = {k: g.s.tolist() for k, g in ev.groupby(["user", "day"], sort=False)}
    pop_t = {}
    for (u, d), seq in dias.items():
        if d <= FIN_REF:
            sumar(pop_t, transiciones(seq))
    pop = sc.markov_conteos(pop_t)
    primer = ev.groupby("user").day.min()
    orden = {u: sorted(g) for u, g in ev.groupby("user").day.unique().items()}
    print(f"{len(ev)} eventos, {len(primer)} usuarios, nuevos 16-30: {(primer > FIN_REF).sum()}", flush=True)

    # sorpresa de referencia: primeros 3 dias activos, solo dias 1-15
    sref = np.sort([sorpresa_dia(dias[(u, d)], pop, q) for u, ds in orden.items()
                    for d in [x for x in ds if x <= FIN_REF][:sc.MARKOV_MIN_DIAS]])
    # ISO-host sobre procesos
    agg = ev.groupby(["user", "day"]).agg(tot=("proceso", "size"), dist=("proceso", "nunique")).reset_index()
    X = np.log1p(agg[["tot", "dist"]].to_numpy(float))
    en_ref = (agg.day <= FIN_REF).to_numpy()
    iso = IsolationForest(n_estimators=200, random_state=0).fit(X[en_ref])
    agg["iso"] = -iso.decision_function(X)
    u_iso = float(agg.loc[en_ref, "iso"].quantile(PCT))

    filas = []
    for u, ds in orden.items():
        if primer[u] > FIN_REF:
            filas += [(u, d, sorpresa_dia(dias[(u, d)], pop, q)) for d in ds[:sc.MARKOV_MIN_DIAS]]
    x = pd.DataFrame(filas, columns=["user", "day", "sorpresa"]).merge(agg, on=["user", "day"])
    x["pct"] = sc.to_risk_percentile(x.sorpresa.to_numpy(), sref, True)
    x["A"], x["S"] = x.iso > u_iso, x.pct >= PCT * 100
    x["C"] = x.A | x.S
    rng = np.random.default_rng(0)
    res = {"eventos": int(len(ev)), "usuarios": int(len(primer)), "frio": {"usuarios": int(x.user.nunique()), "dias": int(len(x)),
           **{v: fpr(x, v, rng) for v in "ASC"}}}
    print(json.dumps(res["frio"]), flush=True)

    # Markov personal, exploratorio: LLR con perfil de >= 3 dias
    filas = []
    for u, ds in orden.items():
        perfil, n = {}, 0
        for d in ds:
            seq = dias[(u, d)]
            if n >= sc.MARKOV_MIN_DIAS:
                filas.append((u, d, llr_dia(seq, sc.markov_conteos(perfil), pop, q)))
            sumar(perfil, transiciones(seq))
            n += 1
    mk = pd.DataFrame(filas, columns=["user", "day", "llr"])
    r_ll = np.sort(mk.loc[mk.day <= FIN_REF, "llr"].to_numpy())
    mk["pct"] = sc.to_risk_percentile(mk.llr.to_numpy(), r_ll, True)
    mk["M"] = mk.pct >= PCT * 100
    ev2 = mk[mk.day > FIN_REF]
    res["markov_personal"] = {"usuarios": int(ev2.user.nunique()), "dias": int(len(ev2)), "dias_ref": int(len(r_ll)), "M": fpr(ev2, "M", rng),
                              "alertas_por_dia": round(float(ev2.groupby("day").M.sum().mean()), 1)}
    Path(salida).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res["markov_personal"]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

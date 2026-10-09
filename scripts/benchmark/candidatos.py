"""Benchmark de deteccion, candidatos de score sin reentrenar (sesion 2026-10-07).

Sobre las salidas de puntuar.py (tags `vigente` y `neutral` = --neutralizar-pais):
dias_<tag>.parquet (poblacion completa, usuario-dia), scores_<tag>.parquet (positivos
y negativos del benchmark) y chunks_<tag>.parquet (error por chunk con su fin).

Candidatos, seleccion por pasos (cada paso con el ganador del anterior):
  A (agregacion LSTM usuario-dia): A0 media acumulada (vigente), A1 media de los chunks
    cerrados ese dia, A2 maximo. A1/A2: percentil contra el mismo estadistico en los
    usuario-dias de los usuarios de train del LSTM; dia sin chunk => LSTM no participa.
  B (combinacion): B0 w_iso=0.5, B1 w_iso=0.8, B2 max, B3 solo ISO (LSTM solo como piso).
  C (decay): C0 sin decay, C1 apply_temporal_decay, C2 max(crudo, previo decaido).
  D (pais): D0 vigente; D1 ubicacion neutralizada en la inferencia + regla de pais nuevo
    (pais conocido no visto en dias previos => piso alto; + anom_iso => critico).
Umbrales por candidato calibrados sobre usuario-dias de train (pre-corte) de toda la
poblacion: tasa de nivel (piso incluido) medio 20%, alto 5%, critico 1%.
Criterio (victimas VAL): recall medio en >= alto sobre S2_k2/k5/k10/S3 sin_pais;
desempate (<0.01) PR-AUC medio; restriccion AUC S1 sin_pais >= vigente - 0.03.

    python scripts/benchmark/candidatos.py [--n-boot 300] [--n-boot-final 1000]

Salidas en data/benchmark/candidatos/ (gitignorado): referencias A1/A2, tablas por paso,
comparacion final, curva recall-FPR y ganador.json (lo usa control_demo.py --candidato).
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import _score_common as sc  # noqa: E402
from metricas import bootstrap, metricas as met  # noqa: E402

RUN = REPO / "data" / "benchmark" / "base"
OUT = REPO / "data" / "benchmark" / "candidatos"
CORTE = "2021-08-03"
CFG = json.loads((REPO / "models/score_hibrido/config_score_hibrido.json").read_text(encoding="utf-8"))
VIDA = CFG["vida_media_dias"]
PRIM = ["S2_k2", "S2_k5", "S2_k10", "S3"]
OBJ = {"medio": 0.20, "alto": 0.05, "critico": 0.01}
PCT_PISO_LSTM = 95.0  # lstm_service.LSTM_USER_PERCENTIL_PISO
VIGENTE = dict(A="A0", B="B0", C="C1", D="D0")


# ---------- componentes por tag ----------
def ref_dia(P: pd.DataFrame, train: set, tag: str) -> dict:
    refs = {}
    for a, col in (("A1", "err_mean"), ("A2", "err_max")):
        r = P.loc[P["uid"].isin(train) & P[col].notna(), col].to_numpy()
        with open(OUT / f"lstm_{a.lower()}_{'media' if a == 'A1' else 'max'}_dia_train_reference_{tag}.pkl", "wb") as f:
            pickle.dump(r, f)
        refs[a] = r
    return refs


def novedad_pais(P: pd.DataFrame, S: pd.DataFrame, mundos: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Pais conocido (no 'unknown') no visto en dias previos del usuario, con >=1 dia previo."""
    nuevo_P = np.zeros(len(P), bool)
    previo: dict[str, list] = {}  # uid -> [(date, paises)]
    for uid, g in P.groupby("uid", sort=False):
        visto, hay_prev = set(), False
        for i, d, ps in zip(g.index, g["date"], g["paises"]):
            s = set(filter(None, ps.split(",")))
            nuevo_P[i] = hay_prev and bool(s - visto)
            visto |= s
            hay_prev = True
        previo[uid] = list(zip(g["date"], g["paises"]))
    nuevo_S = np.zeros(len(S), bool)
    key = dict(zip(zip(P["uid"], P["date"]), nuevo_P))
    o = S["world_id"] == -1
    nuevo_S[o.to_numpy()] = [key[(u, d)] for u, d in zip(S.loc[o, "uid"], S.loc[o, "date"])]
    for wid, g in S[~o].sort_values("date").groupby("world_id"):
        m = mundos.loc[wid]
        T = str(m["T"].date())
        ant = [ps for d, ps in previo[m.victima] if d < T]
        visto, hay_prev = set(filter(None, ",".join(ant).split(","))), len(ant) > 0
        for i, ps in zip(g.index, g["paises"]):
            s = set(filter(None, ps.split(",")))
            nuevo_S[i] = hay_prev and bool(s - visto)
            visto |= s
            hay_prev = True
    return nuevo_P, nuevo_S


def componentes(tag: str, mundos: pd.DataFrame, train: set, ref_a0) -> dict:
    P = pd.read_parquet(RUN / f"dias_{tag}.parquet").sort_values(["uid", "date"]).reset_index(drop=True)
    S = pd.read_parquet(RUN / f"scores_{tag}.parquet").reset_index(drop=True)
    ch = pd.read_parquet(RUN / f"chunks_{tag}.parquet")
    ch["date"] = ch["fin"].str[:10]
    g = ch.groupby(["world_id", "uid", "date"])["err"].agg(err_mean="mean", err_max="max").reset_index()
    P = P.merge(g[g["world_id"] == -1].drop(columns="world_id"), on=["uid", "date"], how="left")
    S = S.merge(g, on=["world_id", "uid", "date"], how="left")
    refs = ref_dia(P, train, tag)
    for F in (P, S):
        F["l_A0"] = np.where(F["chunks_cum"] >= 1, F["risk_lstm"], np.nan)
        for a, col in (("A1", "err_mean"), ("A2", "err_max")):
            F[f"l_{a}"] = np.nan
            ok = F[col].notna().to_numpy()
            F.loc[ok, f"l_{a}"] = sc.to_risk_percentile(F.loc[ok, col].to_numpy(), refs[a], True)
    nP, nS = novedad_pais(P, S, mundos)
    P["pais_nuevo"], S["pais_nuevo"] = nP, nS
    return {"P": P, "S": S}


# ---------- score de un candidato ----------
def crudo(F: pd.DataFrame, A: str, B: str) -> tuple[np.ndarray, np.ndarray]:
    iso = F["risk_iso"].to_numpy(float)
    lv = F[f"l_{A}"].to_numpy(float)
    has = ~np.isnan(lv)
    l0 = np.nan_to_num(lv)
    s = {"B0": np.where(has, sc.combine_weighted_average(iso, l0, 0.5), iso),
         "B1": np.where(has, sc.combine_weighted_average(iso, l0, 0.8), iso),
         "B2": np.where(has, np.maximum(iso, l0), iso),
         "B3": iso}[B]
    return s, has & (l0 > PCT_PISO_LSTM)


def _decay(dias: np.ndarray, x: np.ndarray, C: str, ancla=None) -> np.ndarray:
    if C == "C0":
        return x.copy()
    out = np.empty_like(x)
    prev_d, prev = ancla if ancla is not None else (None, None)
    for i in range(len(x)):
        if prev is None:
            out[i] = x[i]
        else:
            f = 0.5 ** (max(dias[i] - prev_d, 0) / VIDA)
            out[i] = (1 - f) * x[i] + f * prev if C == "C1" else max(x[i], f * prev)
        prev_d, prev = dias[i], out[i]
    return out


def score(comp: dict, mundos: pd.DataFrame, A: str, B: str, C: str) -> dict:
    P, S = comp["P"], comp["S"]
    rP, alP = crudo(P, A, B)
    rS, alS = crudo(S, A, B)
    dP = pd.to_datetime(P["date"]).map(pd.Timestamp.toordinal).to_numpy()
    sP = np.empty(len(P))
    for _, idx in P.groupby("uid", sort=False).indices.items():
        sP[idx] = _decay(dP[idx], rP[idx], C)
    sS = np.full(len(S), np.nan)
    o = (S["world_id"] == -1).to_numpy()
    key = dict(zip(zip(P["uid"], P["date"]), sP))
    sS[o] = [key[(u, d)] for u, d in zip(S.loc[o, "uid"], S.loc[o, "date"])]
    dS = pd.to_datetime(S["date"]).map(pd.Timestamp.toordinal).to_numpy()
    porP = {u: (P.loc[i, "date"].to_numpy(), dP[i], sP[i]) for u, i in P.groupby("uid", sort=False).indices.items()}
    for wid, idx in S[~o].groupby("world_id").indices.items():
        idx = np.flatnonzero(~o)[idx]
        idx = idx[np.argsort(dS[idx], kind="stable")]
        m = mundos.loc[wid]
        fechas, ords, vals = porP[m.victima]
        k = np.searchsorted(fechas, str(m["T"].date())) - 1
        ancla = (ords[k], vals[k]) if k >= 0 else None
        sS[idx] = _decay(dS[idx], rS[idx], C, ancla)
    return {"P": (sP, alP), "S": (sS, alS)}


def pisos(F: pd.DataFrame, anom_lstm: np.ndarray, D: str) -> tuple[np.ndarray, np.ndarray]:
    alto = F["anom_iso"].to_numpy(bool) | anom_lstm
    crit = np.zeros(len(F), bool)
    if D == "D1":
        nuevo = F["pais_nuevo"].to_numpy(bool)
        alto |= nuevo
        crit = nuevo & F["anom_iso"].to_numpy(bool)
    return alto, crit


def nivel(s, alto, crit, u) -> np.ndarray:
    lv = (s >= u["medio"]).astype(int) + (s >= u["alto"]) + (s >= u["critico"])
    return np.maximum(lv, np.maximum(2 * alto, 3 * crit))


def calibrar(s, alto, crit, obj=OBJ) -> dict:
    """Umbral del score tal que la tasa de nivel (piso incluido) = objetivo, en orden critico->medio."""
    u, n = {}, len(s)
    piso = {"critico": crit, "alto": alto | crit, "medio": alto | crit}
    for k in ("critico", "alto", "medio"):
        libre = s[~piso[k]]
        falta = obj[k] * n - piso[k].sum()
        u[k] = 100.0 + 1e-9 if falta <= 0 else float(np.quantile(libre, 1 - falta / len(libre)))
    u["alto"] = min(u["alto"], u["critico"])
    u["medio"] = min(u["medio"], u["alto"])
    return u


# ---------- metricas ----------
def evaluar(S, sS, lv, n_boot, rng, solo_auc=False) -> pd.DataFrame:
    filas = []
    neg = S[(S["world_id"] == -1) & S["victima"]]
    for sub in ("val", "test"):
        vs = sorted(S.loc[(S["world_id"] >= 0) & (S["split"] == sub), "uid"].unique())
        idx_neg = {v: neg.index[neg["uid"] == v].to_numpy() for v in vs}
        for (esc, pais), pos in S[(S["world_id"] >= 0) & S["uid"].isin(vs)].groupby(["escenario", "pais"]):
            idx_pos = {v: pos.index[pos["uid"] == v].to_numpy() for v in vs}

            def fn(ip, ineg):
                ii = np.concatenate([ip, ineg])
                y = np.r_[np.ones(len(ip)), np.zeros(len(ineg))]
                if solo_auc:
                    return met(y, sS[ii], None, None, rng)
                return met(y, sS[ii], lv[ii] >= 2, lv[ii] == 3, rng)
            p, lo, hi = bootstrap(idx_pos, idx_neg, vs, fn, n_boot, rng)
            filas.append({"sub": sub, "escenario": esc, "pais": pais, **p,
                          **{f"{k}_lo": x for k, x in lo.items()}, **{f"{k}_hi": x for k, x in hi.items()}})
    return pd.DataFrame(filas)


def resumen(r: pd.DataFrame, sub="val") -> dict:
    x = r[(r["sub"] == sub) & (r["pais"] == "sin_pais")].set_index("escenario")
    d = {"auc_prim": x.loc[PRIM, "roc_auc"].mean(), "pr_prim": x.loc[PRIM, "pr_auc"].mean(),
         "auc_S1_sim": x.loc["S1_similar", "roc_auc"], "auc_S1_dis": x.loc["S1_disimil", "roc_auc"]}
    if "recall_70" in x:
        d["rec_alto_prim"] = x.loc[PRIM, "recall_70"].mean()
    return d


def carga(P, sP, lv) -> dict:
    t = (P["date"] >= CORTE).to_numpy()
    return {f"fpr_{k}_test": float((lv[t] >= i).mean()) for k, i in (("medio", 1), ("alto", 2), ("critico", 3))} | \
        {f"fpr_{k}_train": float((lv[~t] >= i).mean()) for k, i in (("medio", 1), ("alto", 2), ("critico", 3))}


def correr_candidato(comps, mundos, cfg, n_boot, rng, sub_P_train=True):
    comp = comps["neutral" if cfg["D"] == "D1" else "vigente"]
    sc_ = score(comp, mundos, cfg["A"], cfg["B"], cfg["C"])
    sP, alP = sc_["P"]
    sS, alS = sc_["S"]
    aP, cP = pisos(comp["P"], alP, cfg["D"])
    aS, cS = pisos(comp["S"], alS, cfg["D"])
    tr = (comp["P"]["date"] < CORTE).to_numpy()
    u = calibrar(sP[tr], aP[tr], cP[tr])
    lvP, lvS = nivel(sP, aP, cP, u), nivel(sS, aS, cS, u)
    r = evaluar(comp["S"], sS, lvS, n_boot, rng)
    return {"cfg": cfg, "umbrales": u, "r": r, "carga": carga(comp["P"], sP, lvP),
            "sP": sP, "aP": aP, "cP": cP, "sS": sS, "aS": aS, "cS": cS, "comp": comp}


def nombre(cfg) -> str:
    return "".join(cfg[k] for k in "ABCD")


def elegir(res: list[dict], base_s1: dict) -> dict:
    ok = [x for x in res if x["val"]["auc_S1_sim"] >= base_s1["auc_S1_sim"] - 0.03
          and x["val"]["auc_S1_dis"] >= base_s1["auc_S1_dis"] - 0.03]
    ok = ok or res
    mejor = max(x["val"]["rec_alto_prim"] for x in ok)
    empate = [x for x in ok if x["val"]["rec_alto_prim"] >= mejor - 0.01]
    return max(empate, key=lambda x: x["val"]["pr_prim"])


def tabla_paso(paso: str, res: list[dict]) -> str:
    lin = [f"\n### {paso}\n", "| candidato | sub | escenario | pais | ROC-AUC | PR-AUC | recall ≥alto | recall crítico | FPR ≥alto (víct.) |",
           "|---|---|---|---|---|---|---|---|---|"]
    f = lambda x, k: "—" if k not in x or pd.isna(x[k]) else f"{x[k]:.2f} [{x[k+'_lo']:.2f}–{x[k+'_hi']:.2f}]"  # noqa: E731
    for c in res:
        for _, x in c["r"].iterrows():
            lin.append(f"| {nombre(c['cfg'])} | {x['sub']} | {x.escenario} | {x.pais} | {f(x,'roc_auc')} | {f(x,'pr_auc')} | "
                       f"{f(x,'recall_70')} | {f(x,'recall_90')} | {f(x,'fpr_70')} |")
    return "\n".join(lin)


# ---------- prueba confirmatoria (sesion 2026-10-07 b): un candidato contra el vigente ----------
S2 = ["S2_k2", "S2_k5", "S2_k10"]
# Gate fijado antes de correr: estimacion puntual de K >= estimacion puntual de V - margen.
MARGENES = {"auc_prim": 0.02, "rec_prim": 0.02, "auc_S1_sim": 0.03, "auc_S1_dis": 0.03, "rec_S2_pais": 0.05}
FPR_MAX = {"alto": 0.06, "critico": 0.015}


def _gate_metricas(S, s, lv, idx_pos, idx_neg, vs) -> dict:
    from sklearn.metrics import roc_auc_score
    neg = np.concatenate([idx_neg[v] for v in vs])
    out = {}
    for (esc, pais), d in idx_pos.items():
        pos = np.concatenate([d[v] for v in vs])
        y = np.r_[np.ones(len(pos)), np.zeros(len(neg))]
        out[(esc, pais)] = (roc_auc_score(y, s[np.r_[pos, neg]]), float((lv[pos] >= 2).mean()))
    return {"auc_prim": np.mean([out[(e, "sin_pais")][0] for e in PRIM]),
            "rec_prim": np.mean([out[(e, "sin_pais")][1] for e in PRIM]),
            "auc_S1_sim": out[("S1_similar", "sin_pais")][0], "auc_S1_dis": out[("S1_disimil", "sin_pais")][0],
            "rec_S2_pais": np.mean([out[(e, "con_pais")][1] for e in S2])}


def gate_bootstrap(S, cands: dict, n_boot: int, rng) -> pd.DataFrame:
    """Remuestreo conjunto de victimas (mismas para todos los escenarios y candidatos):
    punto e IC 95% de cada candidato y de la diferencia pareada K - V."""
    filas = []
    negS = S[(S["world_id"] == -1) & S["victima"]]
    for sub in ("val", "test"):
        vs = sorted(S.loc[(S["world_id"] >= 0) & (S["split"] == sub), "uid"].unique())
        idx_neg = {v: negS.index[negS["uid"] == v].to_numpy() for v in vs}
        idx_pos = {k: {v: g.index[g["uid"] == v].to_numpy() for v in vs}
                   for k, g in S[(S["world_id"] >= 0) & S["uid"].isin(vs)].groupby(["escenario", "pais"])}
        calc = lambda vv: {c: _gate_metricas(S, s, lv, idx_pos, idx_neg, vv) for c, (s, lv) in cands.items()}  # noqa: E731
        punto = calc(vs)
        reps = [calc(list(rng.choice(vs, size=len(vs), replace=True))) for _ in range(n_boot)]
        for m in MARGENES:
            fila = {"sub": sub, "metrica": m}
            for c in cands:
                x = np.array([r[c][m] for r in reps])
                fila |= {c: punto[c][m], f"{c}_lo": np.quantile(x, .025), f"{c}_hi": np.quantile(x, .975)}
            dif = np.array([r["K"][m] - r["V"][m] for r in reps])
            fila |= {"dif": punto["K"][m] - punto["V"][m], "dif_lo": np.quantile(dif, .025), "dif_hi": np.quantile(dif, .975),
                     "margen": -MARGENES[m], "pasa": punto["K"][m] >= punto["V"][m] - MARGENES[m]}
            filas.append(fila)
    return pd.DataFrame(filas)


def fpr_poblacion_test(P, lv, n_boot, rng) -> dict:
    """FPR de >=alto y de critico en usuario-dias limpios post-corte, IC por bootstrap sobre usuarios."""
    t = (P["date"] >= CORTE).to_numpy()
    uids = P["uid"].to_numpy()[t]
    a, c = (lv[t] >= 2).astype(float), (lv[t] == 3).astype(float)
    df = pd.DataFrame({"uid": uids, "a": a, "c": c}).groupby("uid").agg(n=("a", "size"), a=("a", "sum"), c=("c", "sum"))
    reps = []
    for _ in range(n_boot):
        g = df.iloc[rng.integers(0, len(df), len(df))]
        reps.append((g["a"].sum() / g["n"].sum(), g["c"].sum() / g["n"].sum()))
    reps = np.array(reps)
    return {"alto": (a.mean(), *np.quantile(reps[:, 0], [.025, .975])),
            "critico": (c.mean(), *np.quantile(reps[:, 1], [.025, .975]))}


def confirmar(cfg_k: dict, n_boot: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)
    t0 = time.time()
    mundos = pd.read_parquet(RUN / "mundos.parquet").set_index("world_id", drop=False)
    lrf = pd.read_parquet(REPO / "data/processed/score_hibrido/lstm_risk_full.parquet", columns=["uid", "split"])
    train = set(lrf.loc[lrf["split"] == "train", "uid"])
    comps = {"vigente": componentes("vigente", mundos, train, None)}
    comp, res = comps["vigente"], {}
    tr = (comp["P"]["date"] < CORTE).to_numpy()
    for nom, cfg in (("V", VIGENTE), ("K", cfg_k)):
        assert cfg["D"] == "D0", "la confirmatoria solo cubre candidatos sin neutralizar pais"
        x = score(comp, mundos, cfg["A"], cfg["B"], cfg["C"])
        (sP, alP), (sS, alS) = x["P"], x["S"]
        aP, cP = pisos(comp["P"], alP, "D0")
        aS, cS = pisos(comp["S"], alS, "D0")
        u = calibrar(sP[tr], aP[tr], cP[tr])
        res[nom] = {"umbrales": u, "sP": sP, "sS": sS, "lvP": nivel(sP, aP, cP, u), "lvS": nivel(sS, aS, cS, u)}
    print(f"[{time.time()-t0:.0f}s] candidatos puntuados; umbrales V {res['V']['umbrales']} K {res['K']['umbrales']}")
    S = comps["vigente"]["S"]
    g = gate_bootstrap(S, {c: (res[c]["sS"], res[c]["lvS"]) for c in ("V", "K")}, n_boot, rng)
    fpr = {c: fpr_poblacion_test(comps["vigente"]["P"], res[c]["lvP"], n_boot, rng) for c in ("V", "K")}
    print(f"[{time.time()-t0:.0f}s] gate")
    pasa5 = fpr["K"]["alto"][0] <= FPR_MAX["alto"] and fpr["K"]["critico"][0] <= FPR_MAX["critico"]
    f3 = lambda t: f"{t[0]:.3f} [{t[1]:.3f}–{t[2]:.3f}]"  # noqa: E731
    md = [f"# Prueba confirmatoria {nombre(cfg_k)} vs {nombre(VIGENTE)} ({n_boot} remuestreos)\n",
          f"Umbrales calibrados V: {res['V']['umbrales']}", f"Umbrales calibrados K: {res['K']['umbrales']}\n",
          "| sub | métrica | V | K | K−V | margen | pasa |", "|---|---|---|---|---|---|---|"]
    for _, r in g.iterrows():
        md.append(f"| {r['sub']} | {r.metrica} | {f3((r.V, r.V_lo, r.V_hi))} | {f3((r.K, r.K_lo, r.K_hi))} | "
                  f"{f3((r.dif, r.dif_lo, r.dif_hi))} | ≥ {r.margen:+.2f} | {'✔' if r.pasa else '✘'} |")
    md += ["\n| población test | V | K | máx. K | pasa |", "|---|---|---|---|---|"]
    for k in ("alto", "critico"):
        md.append(f"| FPR {'≥alto' if k == 'alto' else 'crítico'} | {f3(fpr['V'][k])} | {f3(fpr['K'][k])} | "
                  f"{FPR_MAX[k]} | {'✔' if fpr['K'][k][0] <= FPR_MAX[k] else '✘'} |")
    veredicto = bool(g["pasa"].all()) and pasa5
    md.append(f"\nGate 1-5: {'PASA' if veredicto else 'NO PASA'} (falta el control de la demo, punto 6)")
    (OUT / "confirmatoria.md").write_text("\n".join(md), encoding="utf-8")
    g.to_csv(OUT / "confirmatoria_gate.csv", index=False)
    (OUT / "confirmatoria.json").write_text(json.dumps({
        "cfg": cfg_k, "umbrales": res["K"]["umbrales"], "vigente_calibrado": res["V"]["umbrales"],
        "fpr_test": fpr, "gate_1_5": veredicto}, indent=2, default=float), encoding="utf-8")
    print("\n".join(md))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-boot", type=int, default=300)
    ap.add_argument("--n-boot-final", type=int, default=1000)
    ap.add_argument("--confirmar", help="nombre de un candidato, p.ej. A0B3C2D0: solo prueba confirmatoria contra el vigente")
    args = ap.parse_args()
    if args.confirmar:
        c = args.confirmar
        return confirmar({"A": c[0:2], "B": c[2:4], "C": c[4:6], "D": c[6:8]}, args.n_boot_final)
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)
    t0 = time.time()
    mundos = pd.read_parquet(RUN / "mundos.parquet").set_index("world_id", drop=False)
    lrf = pd.read_parquet(REPO / "data/processed/score_hibrido/lstm_risk_full.parquet", columns=["uid", "split"])
    train = set(lrf.loc[lrf["split"] == "train", "uid"])
    with open(REPO / "models/score_hibrido/lstm_user_mean_error_train_reference.pkl", "rb") as f:
        ref_a0 = pickle.load(f)
    comps = {t: componentes(t, mundos, train, ref_a0) for t in ("vigente", "neutral")}
    print(f"[{time.time()-t0:.0f}s] componentes")

    # chequeo de paridad: A0B0C1D0 / A0B0C0D0 con 40/70/90 == puntuar.py
    comp = comps["vigente"]
    u_vig = {k: v[0] for k, v in CFG["umbrales"].items() if k != "bajo"}
    for C, col, coln in (("C1", "hibrido_decay", "nivel_decay"), ("C0", "hibrido", "nivel")):
        sS, alS = score(comp, mundos, "A0", "B0", C)["S"]
        assert np.allclose(sS, comp["S"][col].to_numpy(), atol=1e-6), f"paridad score {C}"
        a, c = pisos(comp["S"], alS, "D0")
        orden = {"bajo": 0, "medio": 1, "alto": 2, "critico": 3}
        assert (nivel(sS, a, c, u_vig) == comp["S"][coln].map(orden).to_numpy()).all(), f"paridad nivel {C}"
    print("paridad con puntuar.py OK (A0B0C1D0 = hibrido_decay, A0B0C0D0 = hibrido)")

    md = []
    vig = correr_candidato(comps, mundos, VIGENTE, args.n_boot, rng)
    vig["val"] = resumen(vig["r"])
    base_s1 = vig["val"]

    # Paso 1: LSTM solo
    p1 = []
    for A in ("A0", "A1", "A2"):
        lv = np.nan_to_num(comp["S"][f"l_{A}"].to_numpy(float))
        r = evaluar(comp["S"], lv, None, args.n_boot, rng, solo_auc=True)
        p1.append({"cfg": {**VIGENTE, "A": A}, "r": r, "val": resumen(r), "test": resumen(r, "test")})
    gan = max(p1, key=lambda x: x["val"]["auc_prim"])["cfg"]
    md.append(tabla_paso("Paso 1 — LSTM solo (score = risk LSTM, 0 si no participa)", p1))
    md.append("\n" + "\n".join(f"- {nombre(x['cfg'])}: AUC medio prim. VAL {x['val']['auc_prim']:.3f} / TEST {x['test']['auc_prim']:.3f}; "
                               f"S1 sim/dis VAL {x['val']['auc_S1_sim']:.2f}/{x['val']['auc_S1_dis']:.2f}" for x in p1))
    md.append(f"\n**Elegido paso 1: {gan['A']}**")
    print(f"[{time.time()-t0:.0f}s] paso 1 -> {gan['A']}")

    pasos = {"Paso 2 — combinación": ("B", ["B0", "B1", "B2", "B3"]),
             "Paso 3 — decay": ("C", ["C0", "C1", "C2"]),
             "Paso 4 — país": ("D", ["D0", "D1"])}
    resumenes = []
    for titulo, (k, opciones) in pasos.items():
        res = []
        for o in opciones:
            x = correr_candidato(comps, mundos, {**gan, k: o}, args.n_boot, rng)
            x["val"], x["test"] = resumen(x["r"]), resumen(x["r"], "test")
            res.append(x)
        g = elegir(res, base_s1)
        gan = g["cfg"]
        md.append(tabla_paso(titulo, res))
        md.append("\n" + "\n".join(
            f"- {nombre(x['cfg'])}: recall≥alto prim. VAL {x['val']['rec_alto_prim']:.3f} / TEST {x['test']['rec_alto_prim']:.3f}; "
            f"PR-AUC prim. VAL {x['val']['pr_prim']:.3f}; AUC S1 sim/dis VAL {x['val']['auc_S1_sim']:.2f}/{x['val']['auc_S1_dis']:.2f}; "
            f"umbrales {', '.join(f'{a}={b:.1f}' for a, b in x['umbrales'].items())}; "
            f"FPR≥alto train/test {x['carga']['fpr_alto_train']:.3f}/{x['carga']['fpr_alto_test']:.3f}" for x in res))
        md.append(f"\n**Elegido: {nombre(gan)}**")
        resumenes += [{"paso": titulo, "candidato": nombre(x["cfg"]), **{f"val_{a}": b for a, b in x["val"].items()},
                       **{f"test_{a}": b for a, b in x["test"].items()}, **x["umbrales"], **x["carga"]} for x in res]
        print(f"[{time.time()-t0:.0f}s] {titulo} -> {nombre(gan)}")

    # FPR de la regla de pais sola sobre dias limpios
    Pn = comps["neutral"]["P"]
    tr = (Pn["date"] < CORTE).to_numpy()
    regla = {"regla_alto_train": float(Pn["pais_nuevo"][tr].mean()), "regla_alto_test": float(Pn["pais_nuevo"][~tr].mean()),
             "regla_critico_train": float((Pn["pais_nuevo"] & Pn["anom_iso"])[tr].mean()),
             "regla_critico_test": float((Pn["pais_nuevo"] & Pn["anom_iso"])[~tr].mean())}
    md.append("\nFPR de la regla de país nuevo sola (días limpios de toda la población): " +
              ", ".join(f"{k}={v:.4f}" for k, v in regla.items()))

    # Paso 5: final, 1000 remuestreos, vigente (umbrales calibrados y 40/70/90) vs ganador
    fin = {}
    for etiqueta, cfg in (("vigente_calibrado", VIGENTE), ("ganador", gan)):
        x = correr_candidato(comps, mundos, cfg, args.n_boot_final, rng)
        x["val"], x["test"] = resumen(x["r"]), resumen(x["r"], "test")
        fin[etiqueta] = x
    # vigente con sus umbrales de produccion
    x = fin["vigente_calibrado"]
    lvP, lvS = nivel(x["sP"], x["aP"], x["cP"], u_vig), nivel(x["sS"], x["aS"], x["cS"], u_vig)
    r = evaluar(x["comp"]["S"], x["sS"], lvS, args.n_boot_final, rng)
    fin["vigente_40_70_90"] = {"cfg": VIGENTE, "umbrales": u_vig, "r": r, "carga": carga(x["comp"]["P"], x["sP"], lvP),
                               "val": resumen(r), "test": resumen(r, "test")}
    md.append(tabla_paso("Comparación final (1000 remuestreos)", [dict(v, cfg={**v["cfg"], "D": v["cfg"]["D"] + f" ({k})"})
                                                                  for k, v in fin.items()]))
    md.append("\n" + "\n".join(f"- {k}: umbrales {', '.join(f'{a}={b:.1f}' for a, b in v['umbrales'].items())}; carga "
                               + ", ".join(f"{a}={b:.3f}" for a, b in v["carga"].items()) for k, v in fin.items()))

    # curva recall vs FPR de alto (ganador): se mueve solo el umbral de alto
    g = fin["ganador"]
    tr = (g["comp"]["P"]["date"] < CORTE).to_numpy()
    curva = []
    for fpr in (0.02, 0.03, 0.04, 0.05, 0.07, 0.10, 0.12, 0.15):
        u = calibrar(g["sP"][tr], g["aP"][tr], g["cP"][tr], {**OBJ, "alto": fpr, "medio": max(OBJ["medio"], fpr)})
        lvP, lvS = nivel(g["sP"], g["aP"], g["cP"], u), nivel(g["sS"], g["aS"], g["cS"], u)
        S = g["comp"]["S"]
        fila = {"fpr_obj": fpr, "umbral_alto": u["alto"], "fpr_alto_train": float((lvP[tr] >= 2).mean()),
                "fpr_alto_test": float((lvP[~tr] >= 2).mean())}
        for sub in ("val", "test"):
            for pais in ("sin_pais", "con_pais"):
                m = (S["world_id"] >= 0) & (S["split"] == sub) & S["escenario"].isin(PRIM) & (S["pais"] == pais)
                fila[f"recall_{sub}_{pais}"] = float((lvS[m.to_numpy()] >= 2).mean())
        curva.append(fila)
    curva = pd.DataFrame(curva)
    curva.to_csv(OUT / "curva_recall_fpr_ganador.csv", index=False)
    md.append("\n### Curva recall (≥alto, escenarios primarios agrupados) vs FPR de alto — ganador\n")
    md.append("| " + " | ".join(curva.columns) + " |\n|" + "---|" * len(curva.columns))
    md += ["| " + " | ".join(f"{v:.3f}" for v in fila) + " |" for fila in curva.itertuples(index=False)]

    pd.DataFrame(resumenes).to_csv(OUT / "resumen_pasos.csv", index=False)
    pd.concat([v["r"].assign(candidato=k) for k, v in fin.items()]).to_csv(OUT / "final.csv", index=False)
    (OUT / "ganador.json").write_text(json.dumps({"cfg": gan, "umbrales": fin["ganador"]["umbrales"],
                                                  "vigente_calibrado": fin["vigente_calibrado"]["umbrales"],
                                                  "regla_pais": regla}, indent=2), encoding="utf-8")
    (OUT / "candidatos.md").write_text("\n".join(md), encoding="utf-8")
    print(f"[{time.time()-t0:.0f}s] ganador {nombre(gan)}; ver data/benchmark/candidatos/candidatos.md")


if __name__ == "__main__":
    main()

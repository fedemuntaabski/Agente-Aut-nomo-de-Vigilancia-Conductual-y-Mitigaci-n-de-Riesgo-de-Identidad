"""Benchmark ampliado: comparacion v1 (artefactos vigentes) vs v2 (artifacts_v2) solo en DEV.

Sobre las salidas de puntuar.py --run ampliado (tags v1, v2 y, si existen, v2_s43/v2_s44):
- modelos: iso; lstm_A0 (media acumulada, vigente) y lstm_A2 (maximo de los chunks del
  dia, percentil contra los usuario-dias de train: v1 = usuarios de train del LSTM v1,
  v2 = dias pre-corte de todos); hibridos de referencia A0B0C1 (vigente) y A0B3C0.
  Dia sin chunk: el LSTM vale 0 (como en el baseline).
- metricas por escenario x pais: ROC-AUC, PR-AUC y recall a FPR igualada 5%/10%
  (umbral = cuantil 1-f del score en los dias limpios post-corte de las victimas DEV;
  recall = positivos con score > umbral). En los hibridos el piso ordena primero
  (score + 1000*piso), sin calibrar umbrales de nivel.
- IC 95% bootstrap sobre victimas (el mismo remuestreo para todos los modelos y tags,
  asi las diferencias v2 - v1 tienen IC pareado).
- subconjuntos: DEV completo y DEV sin las victimas del train del LSTM v1 (in-sample v1).
HOLDOUT bloqueado: se niega a leer scores con victimas HOLDOUT salvo --holdout.

    python scripts/benchmark/comparar_v1_v2.py [--n-boot 1000]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "benchmark"))
import candidatos as cand  # noqa: E402  (score/pisos de los candidatos; reusa _score_common)
from metricas import verificar_holdout  # noqa: E402

RUN = REPO / "data" / "benchmark" / "ampliado"
CORTE = "2021-08-03"
FPRS = (0.05, 0.10)
ESCENARIOS = ["S1_similar", "S1_disimil", "S2_k2", "S2_k5", "S2_k10",
              "S2_archivos_k2", "S2_archivos_k5", "S2_archivos_k10", "S3"]
RAIZ_TAG = {"v1": REPO, "v2": REPO / "artifacts_v2",
            "v2_s43": REPO / "artifacts_v2/seed43", "v2_s44": REPO / "artifacts_v2/seed44"}
CLAVE = ["uid", "date", "world_id"]


def ref_a2(P: pd.DataFrame, tag: str) -> np.ndarray:
    if tag == "v1":  # train del LSTM v1 = usuarios (split aleatorio por usuario)
        train = set(pd.read_parquet(REPO / "data/processed/score_hibrido/lstm_risk_full.parquet",
                                    columns=["uid", "split"]).query("split == 'train'")["uid"])
        m = P["uid"].isin(train)
    else:  # v2: split temporal -> dias de train = pre-corte
        m = P["date"] < CORTE
    return P.loc[m & P["err_max"].notna(), "err_max"].to_numpy()


def componentes(tag: str, mundos: pd.DataFrame) -> pd.DataFrame:
    """Scores por modelo para las filas de scores_<tag> (columnas <tag>:<modelo>)."""
    P = pd.read_parquet(RUN / f"dias_{tag}.parquet").sort_values(["uid", "date"]).reset_index(drop=True)
    S = pd.read_parquet(RUN / f"scores_{tag}.parquet").reset_index(drop=True)
    ch = pd.read_parquet(RUN / f"chunks_{tag}.parquet")
    ch["date"] = ch["fin"].str[:10]
    g = ch.groupby(["world_id", "uid", "date"])["err"].max().rename("err_max").reset_index()
    P = P.merge(g[g["world_id"] == -1].drop(columns="world_id"), on=["uid", "date"], how="left")
    S = S.merge(g, on=["world_id", "uid", "date"], how="left")
    ref = ref_a2(P, tag)
    for F in (P, S):
        F["l_A0"] = np.where(F["chunks_cum"] >= 1, F["risk_lstm"], np.nan)
        F["l_A2"] = np.nan
        ok = F["err_max"].notna().to_numpy()
        F.loc[ok, "l_A2"] = cand.sc.to_risk_percentile(F.loc[ok, "err_max"].to_numpy(), ref, True)
    comp = {"P": P, "S": S}
    out = S[CLAVE + ["escenario", "pais", "label", "victima", "split"]].copy()
    out[f"{tag}:iso"] = S["risk_iso"].to_numpy()
    out[f"{tag}:lstm_A0"] = np.nan_to_num(S["l_A0"].to_numpy())
    out[f"{tag}:lstm_A2"] = np.nan_to_num(S["l_A2"].to_numpy())
    for nombre, (A, B, C) in (("hib_A0B0C1", ("A0", "B0", "C1")), ("hib_A0B3C0", ("A0", "B3", "C0"))):
        sS, alS = cand.score(comp, mundos, A, B, C)["S"]
        piso, _ = cand.pisos(S, alS, "D0")
        out[f"{tag}:{nombre}"] = sS + 1000.0 * piso
    out[f"{tag}:anom_iso"] = S["anom_iso"].to_numpy(bool)
    return out


def auc(y: np.ndarray, s: np.ndarray) -> float:
    n1 = y.sum()
    n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return np.nan
    r = rankdata(s)
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def ap(y: np.ndarray, s: np.ndarray) -> float:
    """average_precision_score de sklearn (mismo tratamiento de empates), vectorizado."""
    o = np.argsort(-s, kind="mergesort")
    ys, ss = y[o], s[o]
    thr = np.r_[np.flatnonzero(np.diff(ss)), len(ss) - 1]
    tps = np.cumsum(ys)[thr]
    if tps[-1] == 0:
        return np.nan
    prec = tps / (thr + 1)
    rec = tps / tps[-1]
    return float(np.sum(np.diff(np.r_[0.0, rec]) * prec))


def met(sp: np.ndarray, sn: np.ndarray) -> dict:
    y = np.r_[np.ones(len(sp), int), np.zeros(len(sn), int)]
    s = np.r_[sp, sn]
    d = {"roc_auc": auc(y, s), "pr_auc": ap(y, s)}
    for f in FPRS:
        t = np.quantile(sn, 1 - f) if len(sn) else np.inf
        d[f"recall_fpr{int(f * 100)}"] = float((sp > t).mean()) if len(sp) else np.nan
    return d


def main() -> None:
    ap_ = argparse.ArgumentParser()
    ap_.add_argument("--n-boot", type=int, default=1000)
    ap_.add_argument("--seed", type=int, default=42)
    ap_.add_argument("--holdout", action="store_true")
    args = ap_.parse_args()
    rng = np.random.default_rng(args.seed)
    mundos = pd.read_parquet(RUN / "mundos.parquet")
    mundos.index = mundos["world_id"]
    tags = [t for t in RAIZ_TAG if (RUN / f"scores_{t}.parquet").exists()]
    print("tags:", tags)

    W = None
    for t in tags:
        c = componentes(t, mundos)
        verificar_holdout(RUN, c, args.holdout)
        if W is None:
            W = c
        else:
            assert (W[CLAVE].to_numpy() == c[CLAVE].to_numpy()).all(), f"filas de {t} no alinean con v1"
            W = pd.concat([W, c[[k for k in c.columns if k.startswith(t + ":")]]], axis=1)
    modelos = [k for k in W.columns if ":" in k and not k.endswith("anom_iso")]

    neg = W[(W["world_id"] == -1) & W["victima"]]
    pos = W[W["world_id"] >= 0]
    filas = []
    victimas_dev = sorted(pos["uid"].unique())
    v1_split = pos.drop_duplicates("uid").set_index("uid")["split"]
    subs = {"DEV": victimas_dev, "DEV_sin_insample_v1": [v for v in victimas_dev if v1_split[v] != "train"]}
    X = {m: W[m].to_numpy(float) for m in modelos}
    for sub, vs in subs.items():
        idx_neg = {v: neg.index[neg["uid"] == v].to_numpy() for v in vs}
        for (esc, pais), P_ in pos[pos["uid"].isin(vs)].groupby(["escenario", "pais"]):
            idx_pos = {v: P_.index[P_["uid"] == v].to_numpy() for v in vs}

            def fn(ip, ineg):
                r = {}
                for m in modelos:
                    for k, x in met(X[m][ip], X[m][ineg]).items():
                        r[f"{m}|{k}"] = x
                for m in modelos:
                    if m.startswith("v2:"):
                        for k in ("roc_auc", "pr_auc", "recall_fpr5", "recall_fpr10"):
                            r[f"dif:{m[3:]}|{k}"] = r[f"{m}|{k}"] - r[f"v1:{m[3:]}|{k}"]
                return r
            todos = lambda vv, d: np.concatenate([d[v] for v in vv])  # noqa: E731
            punto = fn(todos(vs, idx_pos), todos(vs, idx_neg))
            reps = [fn(todos(b, idx_pos), todos(b, idx_neg))
                    for b in (rng.choice(vs, size=len(vs), replace=True) for _ in range(args.n_boot))]
            r = pd.DataFrame(reps)
            lo, hi = r.quantile(0.025), r.quantile(0.975)
            for k, x in punto.items():
                modelo, metrica = k.split("|")
                filas.append({"sub": sub, "escenario": esc, "pais": pais, "modelo": modelo, "metrica": metrica,
                              "valor": x, "lo": lo[k], "hi": hi[k], "n_pos": len(P_),
                              "n_neg": sum(len(idx_neg[v]) for v in vs), "n_victimas": len(vs)})
            print(f"{sub} {esc} {pais} listo", flush=True)
    res = pd.DataFrame(filas)
    out = REPO / "data" / "benchmark" / "ampliado"
    res.to_csv(out / "comparacion_v1_v2.csv", index=False)

    # tasas de piso en los negativos DEV (contexto de los hibridos)
    tasas = {t: {"anom_iso": float(neg[f"{t}:anom_iso"].mean())} for t in tags}
    hist = {}
    for t in tags:
        h = RAIZ_TAG[t] / "scripts/models/lstm_history.json"
        if h.exists():
            hist[t] = json.loads(h.read_text(encoding="utf-8"))
    (out / "comparacion_v1_v2_contexto.json").write_text(json.dumps(
        {"tasas_piso_neg_dev": tasas, "lstm_history": {t: {k: v for k, v in d.items() if k not in ("loss", "val_loss")}
                                                        for t, d in hist.items()},
         "subconjuntos": {k: len(v) for k, v in subs.items()}}, indent=1), encoding="utf-8")
    print(f"escrito {out / 'comparacion_v1_v2.csv'} ({len(res)} filas)")


if __name__ == "__main__":
    main()

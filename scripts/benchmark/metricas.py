"""Benchmark de deteccion, paso 3: metricas por modelo x escenario x pais, con IC 95%
por bootstrap sobre victimas.

Unidad: usuario-dia. Positivos = dias de un mundo (escenario, pais); negativos = dias
originales de test de las victimas. Modelos:
    iso            risk_iso (percentil IsoForest, dia cerrado)
    lstm           risk_lstm (media acumulada; sin chunks cerrados -> 0)
    hibrido        score/nivel hibrido "core" (sin blend personal ni decay)
    hibrido_decay  igual + decay temporal
    lstm_seq       error por secuencia (solo ROC-AUC / PR-AUC; sin umbral operativo)
Umbrales: componentes risk >= 70 / >= 90; hibrido nivel >= alto / == critico (con piso).
Carga de alertas: % de usuario-dias limpios en alto o mas, sobre victimas y sobre toda
la poblacion de test (en la poblacion el LSTM incluye usuarios de train del LSTM).

    python scripts/benchmark/metricas.py --run base [--tag vigente] [--n-boot 1000]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

REPO = Path(__file__).resolve().parents[2]
MODELOS = ["iso", "lstm", "hibrido", "hibrido_decay"]
ALTO = {"alto", "critico"}


def columnas(s: pd.DataFrame) -> pd.DataFrame:
    """score y alertas por modelo, sobre el parquet de scores."""
    s = s.copy()
    s["score_iso"], s["score_lstm"] = s["risk_iso"], s["risk_lstm"].fillna(0.0)
    s["score_hibrido"], s["score_hibrido_decay"] = s["hibrido"], s["hibrido_decay"]
    for m in ("iso", "lstm"):
        s[f"a70_{m}"], s[f"a90_{m}"] = s[f"score_{m}"] >= 70, s[f"score_{m}"] >= 90
    s["a70_hibrido"], s["a90_hibrido"] = s["nivel"].isin(ALTO), s["nivel"] == "critico"
    s["a70_hibrido_decay"], s["a90_hibrido_decay"] = s["nivel_decay"].isin(ALTO), s["nivel_decay"] == "critico"
    return s


def prec_at_k(y: np.ndarray, sc: np.ndarray, rng: np.random.Generator) -> float:
    perm = rng.permutation(len(y))  # desempate aleatorio
    orden = perm[np.argsort(-sc[perm], kind="stable")]
    k = int(y.sum())
    return float(y[orden[:k]].mean())


def metricas(y, sc, a70, a90, rng) -> dict:
    y = np.asarray(y, dtype=int)
    neg = y == 0
    d = {"roc_auc": roc_auc_score(y, sc), "pr_auc": average_precision_score(y, sc), "prec_at_k": prec_at_k(y, sc, rng)}
    if a70 is not None:
        d |= {"recall_70": a70[~neg].mean(), "fpr_70": a70[neg].mean(), "recall_90": a90[~neg].mean(), "fpr_90": a90[neg].mean()}
    return d


def bootstrap(idx_pos: dict, idx_neg: dict, victimas: list, fn, n_boot: int, rng) -> tuple[dict, dict, dict]:
    """fn(pos_idx, neg_idx) -> dict. Remuestrea victimas con reemplazo."""
    todos = lambda vs, d: np.concatenate([d[v] for v in vs])  # noqa: E731
    punto = fn(todos(victimas, idx_pos), todos(victimas, idx_neg))
    reps = []
    for _ in range(n_boot):
        vs = rng.choice(victimas, size=len(victimas), replace=True)
        reps.append(fn(todos(vs, idx_pos), todos(vs, idx_neg)))
    r = pd.DataFrame(reps)
    return punto, r.quantile(0.025).to_dict(), r.quantile(0.975).to_dict()


def verificar_holdout(run: Path, s: pd.DataFrame, permitido: bool) -> None:
    """Run ampliado: se niega a reportar si los scores traen usuarios HOLDOUT sin --holdout."""
    mundos = pd.read_parquet(run / "mundos.parquet")
    if "bench" not in mundos.columns or permitido:
        return
    hold = set(mundos.loc[mundos["bench"] == "HOLDOUT", "victima"])
    if hold & set(s["uid"]):
        raise SystemExit("scores con victimas HOLDOUT: bloqueado (usar --holdout explicito)")


def fmt(p, lo, hi, k) -> str:
    return f"{p[k]:.2f} [{lo[k]:.2f}–{hi[k]:.2f}]"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="base")
    ap.add_argument("--tag", default="vigente")
    ap.add_argument("--n-boot", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--holdout", action="store_true", help="permitir reportar victimas HOLDOUT (run ampliado)")
    args = ap.parse_args()
    run = REPO / "data" / "benchmark" / args.run
    rng = np.random.default_rng(args.seed)
    s = columnas(pd.read_parquet(run / f"scores_{args.tag}.parquet")).reset_index(drop=True)
    verificar_holdout(run, s, args.holdout)
    seq = pd.read_parquet(run / f"secuencias_{args.tag}.parquet").reset_index(drop=True)
    vict = s[s["world_id"] >= 0].drop_duplicates("uid").set_index("uid")["split"]
    neg = s[(s["world_id"] == -1) & s["victima"]]
    neg_seq = seq[seq["world_id"] == -1]
    filas = []

    for subconjunto, victimas in (("todas", sorted(vict.index)), ("solo_test", sorted(vict[vict == "test"].index))):
        idx_neg = {v: g.index.to_numpy() for v, g in neg[neg["uid"].isin(victimas)].groupby("uid")}
        idx_neg_seq = {v: g.index.to_numpy() for v, g in neg_seq[neg_seq["uid"].isin(victimas)].groupby("uid")}
        for v in victimas:
            idx_neg.setdefault(v, np.array([], dtype=int))
            idx_neg_seq.setdefault(v, np.array([], dtype=int))
        for (esc, pais), pos in s[(s["world_id"] >= 0) & s["uid"].isin(victimas)].groupby(["escenario", "pais"]):
            idx_pos = {v: g.index.to_numpy() for v, g in pos.groupby("uid")}
            cobertura = float((pos["chunks_cum"] >= 1).mean())
            for m in MODELOS:
                def fn(ip, ineg, m=m):
                    ii = np.concatenate([ip, ineg])
                    y = np.r_[np.ones(len(ip)), np.zeros(len(ineg))]
                    return metricas(y, s.loc[ii, f"score_{m}"].to_numpy(), s.loc[ii, f"a70_{m}"].to_numpy(),
                                    s.loc[ii, f"a90_{m}"].to_numpy(), rng)
                p, lo, hi = bootstrap(idx_pos, idx_neg, victimas, fn, args.n_boot, rng)
                filas.append({"subconjunto": subconjunto, "escenario": esc, "pais": pais, "modelo": m,
                              "n_pos": len(pos), "n_neg": sum(len(idx_neg[v]) for v in victimas),
                              "cobertura_lstm_pos": cobertura,
                              **p, **{f"{k}_lo": x for k, x in lo.items()}, **{f"{k}_hi": x for k, x in hi.items()}})
            sp = seq[(seq["escenario"] == esc) & (seq["pais"] == pais) & (seq["label"] == 1) & seq["uid"].isin(victimas)]
            idx_pos_seq = {v: g.index.to_numpy() for v, g in sp.groupby("uid")}
            for v in victimas:
                idx_pos_seq.setdefault(v, np.array([], dtype=int))

            def fn_seq(ip, ineg):
                ii = np.concatenate([ip, ineg])
                y = np.r_[np.ones(len(ip)), np.zeros(len(ineg))]
                if y.min() == y.max():
                    return {"roc_auc": np.nan, "pr_auc": np.nan, "prec_at_k": np.nan}
                return metricas(y, seq.loc[ii, "err"].to_numpy(), None, None, rng)
            p, lo, hi = bootstrap(idx_pos_seq, idx_neg_seq, victimas, fn_seq, args.n_boot, rng)
            filas.append({"subconjunto": subconjunto, "escenario": esc, "pais": pais, "modelo": "lstm_seq",
                          "n_pos": len(sp), "n_neg": len(neg_seq[neg_seq["uid"].isin(victimas)]),
                          **p, **{f"{k}_lo": x for k, x in lo.items()}, **{f"{k}_hi": x for k, x in hi.items()}})
        print(f"{subconjunto}: listo")

    res = pd.DataFrame(filas)
    res.to_csv(run / f"metricas_{args.tag}.csv", index=False)

    # carga de alertas sobre negativos (IC bootstrap sobre usuarios)
    carga = []
    for nombre, base in (("victimas", neg), ("poblacion_test", s[s["world_id"] == -1])):
        grupos = {u: g.index.to_numpy() for u, g in base.groupby("uid")}
        us = sorted(grupos)
        for m in MODELOS:
            def fn(ip, _ineg, m=m):
                return {"alto_o_mas": s.loc[ip, f"a70_{m}"].mean(), "critico": s.loc[ip, f"a90_{m}"].mean()}
            p, lo, hi = bootstrap(grupos, {u: np.array([], dtype=int) for u in us}, us, fn, args.n_boot, rng)
            carga.append({"base": nombre, "modelo": m, "usuario_dias": len(base), "usuarios": len(us),
                          "alto_o_mas": fmt(p, lo, hi, "alto_o_mas"), "critico": fmt(p, lo, hi, "critico")})
    carga = pd.DataFrame(carga)
    carga.to_csv(run / f"carga_alertas_{args.tag}.csv", index=False)

    # tabla markdown
    lineas = []
    for sub in ("todas", "solo_test"):
        r = res[res["subconjunto"] == sub]
        lineas.append(f"\n### Victimas: {sub}\n")
        cols = ["roc_auc", "pr_auc", "prec_at_k", "recall_70", "fpr_70", "recall_90", "fpr_90"]
        lineas.append("| escenario | pais | modelo | n_pos | cob. LSTM | " + " | ".join(cols) + " |")
        lineas.append("|" + "---|" * (5 + len(cols)))
        for _, x in r.iterrows():
            celdas = []
            for c in cols:
                celdas.append("—" if pd.isna(x.get(c)) else f"{x[c]:.2f} [{x[c+'_lo']:.2f}–{x[c+'_hi']:.2f}]")
            cob = "" if pd.isna(x.get("cobertura_lstm_pos")) else f"{x['cobertura_lstm_pos']:.0%}"
            lineas.append(f"| {x.escenario} | {x.pais} | {x.modelo} | {x.n_pos} | {cob} | " + " | ".join(celdas) + " |")
    lineas.append("\n### Carga de alertas sobre usuario-dias limpios\n")
    lineas.append("| " + " | ".join(carga.columns) + " |")
    lineas.append("|" + "---|" * len(carga.columns))
    lineas += ["| " + " | ".join(str(v) for v in fila) + " |" for fila in carga.itertuples(index=False)]
    (run / f"metricas_{args.tag}.md").write_text("\n".join(lineas), encoding="utf-8")
    print("\n".join(lineas))


if __name__ == "__main__":
    main()

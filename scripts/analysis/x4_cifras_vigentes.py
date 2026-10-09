"""E75 / X4: tres cifras del documento formal con el juego de modelos vigente
(02/09 + referencias de percentil del 06/10). Informe: docs/e75/x4_cifras.md.

Solo lectura: no carga la API ni TensorFlow, no reentrena, no escribe nada.
    1. Correlacion IsoForest vs LSTM por usuario (metodo del diagnostico del 26/08,
       rama origin/analysis/correlacion-iso-lstm), sobre data/processed/score_hibrido/.
    2. Curva de deteccion atribuible por umbral: lee reports/validacion_escenarios/
       curva_umbral.csv, que dejan validacion_escenarios.py (15 uids, seed 42) y
       curva_umbral.py; correrlos antes.
    3. Precision y F1 del hibrido de produccion (nivel_decay >= alto) en el benchmark
       HOLDOUT, desde las predicciones usuario-dia ya guardadas en
       data/benchmark/ampliado/scores_v1_holdout.parquet (no repuntua). Misma seleccion
       de positivos/negativos que scripts/benchmark/metricas.py; recall y FPR se
       verifican contra metricas_v1_holdout.csv.

    .venv/Scripts/python scripts/analysis/x4_cifras_vigentes.py
"""
from __future__ import annotations

import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "scripts" / "benchmark"))
from _score_common import to_risk_percentile  # noqa: E402
from metricas import bootstrap  # noqa: E402

SH = REPO / "data" / "processed" / "score_hibrido"
RUN = REPO / "data" / "benchmark" / "ampliado"
ALTO = {"alto", "critico"}


def correlacion() -> None:
    iso = pd.read_parquet(SH / "isoforest_risk_full.parquet", columns=["uid", "date", "risk_score"])
    lstm = pd.read_parquet(SH / "lstm_risk_full.parquet", columns=["uid", "reconstruction_error"])
    ref = pickle.load(open(REPO / "models" / "score_hibrido" / "lstm_user_mean_error_train_reference.pkl", "rb"))
    comunes = sorted(set(iso.uid) & set(lstm.uid))  # cobertura completa
    err = lstm.groupby("uid")["reconstruction_error"].mean().loc[comunes]
    r_lstm = pd.Series(to_risk_percentile(err.to_numpy(), np.asarray(ref), higher_is_riskier=True), index=comunes)
    r_iso = iso[iso.uid.isin(comunes)].groupby("uid")["risk_score"].mean().loc[comunes]
    print("== 1. correlacion iso vs lstm ==")
    print(f"uids iso={iso.uid.nunique()} lstm={lstm.uid.nunique()} comunes={len(comunes)}")

    def linea(nivel, x, y):
        pr, sp = stats.pearsonr(x, y), stats.spearmanr(x, y)
        print(f"{nivel}: n={len(x)} pearson_r={pr[0]:.4f} p={pr[1]:.3g} spearman_rho={sp[0]:.4f} p={sp[1]:.3g}")

    linea("uid (primario)", r_iso.to_numpy(), r_lstm.to_numpy())
    d = iso[iso.uid.isin(comunes)].dropna(subset=["risk_score"])  # contraste: lstm por uid repetido en cada dia
    linea("dia (contraste, pseudo-replicado)", d["risk_score"].to_numpy(), d["uid"].map(r_lstm).to_numpy())


def curva() -> None:
    out = REPO / "reports" / "validacion_escenarios"
    c, res = pd.read_csv(out / "curva_umbral.csv"), pd.read_csv(out / "resultados.csv")
    n = res.groupby("escenario").uid.nunique()
    print("\n== 2. curva atribuible por umbral ==")
    print("uids por escenario:", n.to_dict())
    esc = ["E1_exfiltracion", "E2_fuera_de_horario", "E3_cambio_pais", "E4_combinado"]
    print("| t | E1 | E2 | E3 | E4 | dias sin inyeccion >= t (total) |")
    print("|---|---|---|---|---|---|")
    for _, f in c.iterrows():
        celdas = [f"{f[e + '_atribuible_pct']:.1f} ({round(f[e + '_atribuible_pct'] * n[e] / 100)}/{n[e]})" for e in esc]
        base = "" if pd.isna(f["base_total_pct"]) else f"{f['base_total_pct']:.1f}"
        print(f"| {int(f.umbral)} | " + " | ".join(celdas) + f" | {base} |")


def precision_holdout() -> None:
    s = pd.read_parquet(RUN / "scores_v1_holdout.parquet")
    mundos = pd.read_parquet(RUN / "mundos.parquet")
    csv = pd.read_csv(RUN / "metricas_v1_holdout.csv")
    csv = csv[(csv.subconjunto == "HOLDOUT") & (csv.modelo == "hibrido_decay")].set_index(["escenario", "pais"])
    victimas = sorted(set(mundos.loc[mundos.bench == "HOLDOUT", "victima"]) & set(s.loc[s.world_id >= 0, "uid"]))
    s = s[s.uid.isin(victimas)].reset_index(drop=True)
    alerta = s["nivel_decay"].isin(ALTO).to_numpy()
    neg = s[(s.world_id == -1) & s.victima]
    idx_neg = {v: neg.index[neg.uid == v].to_numpy() for v in victimas}
    rng = np.random.default_rng(42)
    print(f"\n== 3. precision / F1 HOLDOUT, hibrido_decay nivel >= alto (victimas={len(victimas)}) ==")
    print("| escenario | pais | n_pos | n_neg | VP | dias en alto (VP+FP) | precision [IC95] | recall [IC95] | F1 [IC95] |")
    print("|---|---|---|---|---|---|---|---|---|")
    for (esc, pais), pos in s[s.world_id >= 0].groupby(["escenario", "pais"]):
        idx_pos = {v: pos.index[pos.uid == v].to_numpy() for v in victimas}

        def fn(ip, ineg):
            vp, fp = alerta[ip].sum(), alerta[ineg].sum()
            p = vp / (vp + fp) if vp + fp else np.nan
            r = vp / len(ip)
            return {"precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p + r else 0.0,
                    "fpr": fp / len(ineg)}

        p, lo, hi = bootstrap(idx_pos, idx_neg, victimas, fn, 1000, rng)
        ref = csv.loc[(esc, pais)]
        n_neg = sum(len(x) for x in idx_neg.values())
        assert (len(pos), n_neg) == (ref.n_pos, ref.n_neg), (esc, pais)
        assert abs(p["recall"] - ref.recall_70) < 1e-9 and abs(p["fpr"] - ref.fpr_70) < 1e-9, (esc, pais)
        vp = int(alerta[pos.index].sum())
        en_alto = vp + int(alerta[neg.index].sum())
        f = lambda k: f"{p[k]:.3f} [{lo[k]:.3f}–{hi[k]:.3f}]"  # noqa: E731
        print(f"| {esc} | {pais} | {len(pos)} | {n_neg} | {vp} | {en_alto} | {f('precision')} | {f('recall')} | {f('f1')} |")
    print("recall y FPR coinciden con metricas_v1_holdout.csv (assert)")


if __name__ == "__main__":
    correlacion()
    precision_holdout()
    curva()

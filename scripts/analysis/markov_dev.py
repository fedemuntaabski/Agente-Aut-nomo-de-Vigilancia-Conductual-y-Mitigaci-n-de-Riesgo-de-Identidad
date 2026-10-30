"""Enmienda 2 de 11e_protocolo_goal5.md: camino Markov de CLUE DEV sin la inferencia LSTM de puntuar.py (su pico de RAM
paso dos veces el piso de 4 GB). ISO sale de Fase6 (isoforest_risk_full), risk_lstm de scores_gate_vigente y el Markov se
recorre con las funciones de puntuar.py, un worker por grupo de usuarios. Misma salida que puntuar.py --tag g5_markov.

    python scripts/analysis/markov_dev.py SALIDA.parquet [WORKERS]
"""
import glob
import json
import os
import sys
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "benchmark"))
os.environ.setdefault("SUPABASE_DB_URL", "")
os.environ["SCORING_TERCER_MODELO"] = "markov"


def worker(uids):
    import puntuar as P  # TensorFlow solo en los workers
    from app.scoring import markov_service
    a = P.cargar_artefactos(REPO)
    ref = markov_service.cargar_referencia(REPO / "models/score_hibrido/markov_reference.json")
    cols = ["uid", "time", "type", "id", "location_country"]
    fs = sorted(glob.glob(str(REPO / "data/processed/clean_valid_*.parquet"))) + \
        sorted(glob.glob(str(REPO / "data/processed/clean_low_activity_*.parquet")))
    ev = pd.concat([pd.read_parquet(f, columns=cols, filters=[("uid", "in", uids)]) for f in fs], ignore_index=True)
    ev = P.preparar(ev.sort_values(["uid", "time", "id"], kind="mergesort").reset_index(drop=True))
    return pd.concat([P.markov_por_dia(g, a, ref, P.score_common.TZ_DATOS).assign(uid=u) for u, g in ev.groupby("uid")])


def main(salida, workers=4):
    import numpy as np
    dev = json.loads((REPO / "data/benchmark/ampliado/manifest.json").read_text(encoding="utf-8"))["dev"]
    h = pd.read_csv(REPO / "data/sandbox/20261029/h6_eventos_dev.csv", index_col=0).iloc[:, 0]
    carga, grupos = np.zeros(workers), [[] for _ in range(workers)]
    for u in sorted(dev, key=lambda x: -h.get(x, 0)):
        i = int(carga.argmin())
        grupos[i].append(u)
        carga[i] += h.get(u, 0)
    with Pool(workers) as p:
        mk = pd.concat(p.map(worker, grupos, chunksize=1), ignore_index=True)
    import puntuar as P
    a = P.cargar_artefactos(REPO)
    nudos = json.loads((REPO / "models/score_hibrido/markov_reference.json").read_text(encoding="utf-8"))["nudos"]
    full = pd.read_parquet(REPO / "data/processed/score_hibrido/isoforest_risk_full.parquet")
    full = full[full.uid.isin(dev)].rename(columns={"is_anomaly": "anom_iso", "risk_score": "risk_iso"})
    full["date"] = full["date"].astype(str)
    v1 = pd.read_parquet(REPO / "data/benchmark/ampliado/scores_gate_vigente.parquet")[["uid", "date", "chunks_cum", "risk_lstm", "risk_iso", "anom_iso"]]
    df = full.merge(mk, on=["uid", "date"], how="left").merge(v1, on=["uid", "date"], how="left", suffixes=("", "_v1"))
    df = P.hibrido_markov(df.sort_values(["uid", "date"]).reset_index(drop=True), a, nudos)
    df["hibrido_decay"] = np.nan
    for _, idx in df.groupby("uid").groups.items():
        df.loc[idx, "hibrido_decay"] = P.decay(df.loc[idx, "date"], df.loc[idx, "hibrido"], a.config["vida_media_dias"])
    df["nivel_decay"] = P.niveles(df, "hibrido_decay", a)
    out = df[df["date"] >= str(P.CORTE.date())].copy()
    assert (out.risk_iso - out.risk_iso_v1).abs().max() < 1e-6, "ISO de Fase6 != puntuar.py"
    out = out.drop(columns=["risk_iso_v1", "anom_iso_v1"]).assign(dev=True, holdout=False)
    out.to_parquet(salida, index=False)
    alta = out.nivel_decay.isin(["alto", "critico"])
    sem = pd.to_datetime(out["date"]).dt.to_period("W").to_numpy()
    print(json.dumps({"filas": len(out), "fpr": round(float(alta.mean()), 4), "p90": round(float(alta.groupby(sem).mean().quantile(.9)), 4),
                      "con_perfil": round(float(out.risk_markov.notna().mean()), 4)}))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 4)

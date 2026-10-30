"""Referencia poblacional del perfil Markov (tercer modelo, SCORING_TERCER_MODELO=markov) -> markov_reference.json.

Sin reentrenar ISO ni el LSTM. Lee los eventos de los usuarios validos (data/processed/clean_valid_*.parquet) hasta el
corte temporal y escribe, bajo PFI_OUTPUT_ROOT (models/score_hibrido/markov_reference.json):
  - vocabulario de tipos (+ __otro__), q (distribucion poblacional de simbolos tipo x franja, suavizada +1),
  - conteos poblacionales de transicion de orden 2 (los de orden 1 se derivan),
  - llr_ref: LLR por usuario-dia de train con perfil en linea (ventana 90 dias, minimo 3), para el percentil,
  - nudos de calibracion: cuantiles 0,80/0,95/0,99 de max(percentil ISO, percentil Markov) en dias de train,
  - sorpresa_ref: sorpresa contra la poblacion en los primeros dias de cada usuario (SCORING_MARKOV_POBLACIONAL=1).
Variante y razones: docs/revision_modelos_20261028/15_markov_afinado.md y 16_markov_api.md.

    python scripts/export_markov_reference.py            (desde scripts/ o la raiz; respeta PFI_OUTPUT_ROOT)
"""
import glob
import json
import os
import sys
from collections import deque
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import _score_common as sc  # noqa: E402

PROCESSED = Path(os.environ.get("PFI_PROCESSED_DIR") or sc.REPO_DIR / "data" / "processed")  # sandbox: salida de Fase2


def cargar(corte):
    fs = sorted(glob.glob(str(PROCESSED / "clean_valid_*.parquet")))
    ev = pd.concat([pd.read_parquet(f, columns=["uid", "time", "type"]) for f in fs], ignore_index=True)
    ev = ev[ev["time"].dt.date <= corte]
    tipos = sorted(ev["type"].unique()) + [sc.MARKOV_OTRO]
    idx = {t: i for i, t in enumerate(tipos)}
    hora = ev["time"].dt.tz_convert(sc.TZ_DATOS).dt.hour.to_numpy()
    ev["s"] = [sc.markov_simbolo(idx[t], h) for t, h in zip(ev["type"], hora)]
    ev["date"] = ev["time"].dt.date.astype(str)  # dia UTC, igual que el agregado diario de la API
    return ev.sort_values(["uid", "time"], kind="stable"), tipos


def transiciones(seq):
    a, b, out = sc.MARKOV_INICIO, sc.MARKOV_INICIO, {}
    for c in seq:
        out[(a, b, c)] = out.get((a, b, c), 0) + 1
        a, b = b, c
    return out


def sumar(dst, src, signo=1):
    for k, n in src.items():
        v = dst.get(k, 0) + signo * n
        if v:
            dst[k] = v
        else:
            dst.pop(k, None)


def llr_dia(seq, perfil, pop, q):
    a, b, tot = sc.MARKOV_INICIO, sc.MARKOV_INICIO, 0.0
    for c in seq:
        tot += sc.markov_logp(pop, q, a, b, c) - sc.markov_logp(perfil, q, a, b, c)
        a, b = b, c
    return tot / len(seq)


def sorpresa_dia(seq, pop, q):
    a, b, tot = sc.MARKOV_INICIO, sc.MARKOV_INICIO, 0.0
    for c in seq:
        tot -= sc.markov_logp(pop, q, a, b, c)
        a, b = b, c
    return tot / len(seq)


def main():
    corte = pd.Timestamp(sc.CORTE_TEMPORAL).date()
    ev, tipos = cargar(corte)
    K = len(tipos) * sc.MARKOV_FRANJAS
    q = np.bincount(ev["s"], minlength=K) + 1.0
    q /= q.sum()
    dias = {k: g["s"].tolist() for k, g in ev.groupby(["uid", "date"], sort=False)}
    pop_t = {}
    for seq in dias.values():
        sumar(pop_t, transiciones(seq))
    pop = sc.markov_conteos(pop_t)
    filas = []
    for uid, g in ev.groupby("uid", sort=False):
        perfil, hist = {}, deque()
        for d in g["date"].unique():
            fd = pd.Timestamp(d)
            while hist and (fd - hist[0][0]).days > sc.MARKOV_VENTANA_DIAS:
                sumar(perfil, hist.popleft()[1], -1)
            seq = dias[(uid, d)]
            if len(hist) >= sc.MARKOV_MIN_DIAS:
                filas.append((uid, d, llr_dia(seq, sc.markov_conteos(perfil), pop, q)))
            t = transiciones(seq)
            sumar(perfil, t); hist.append((fd, t))
    mk = pd.DataFrame(filas, columns=["uid", "date", "llr"])
    llr_ref = np.sort(mk["llr"].to_numpy())
    fuente = sc.OUTPUT_DATA_DIR / "isoforest_risk_full.parquet"  # la del pipeline en curso; si no, la del repo
    if not fuente.exists():
        fuente = sc.REPO_DIR / "data" / "processed" / "score_hibrido" / "isoforest_risk_full.parquet"
    iso = pd.read_parquet(fuente, columns=["uid", "date", "risk_score"])
    iso = iso[pd.to_datetime(iso["date"]).dt.date <= corte].assign(date=lambda d: pd.to_datetime(d["date"]).dt.date.astype(str))
    x = iso.merge(mk, on=["uid", "date"], how="left")
    pct_mk = np.where(x["llr"].isna(), 0.0, sc.to_risk_percentile(x["llr"].fillna(0).to_numpy(), llr_ref, True))
    m = np.maximum(x["risk_score"].to_numpy(), pct_mk)
    nudos = [float(np.quantile(m, p)) for p in (0.80, 0.95, 0.99)]
    # primeros dias de cada usuario de train: los que puntua SCORING_MARKOV_POBLACIONAL=1 (11d_protocolo_goal4.md)
    sorpresa = [sorpresa_dia(dias[(uid, d)], pop, q) for uid, g in ev.groupby("uid", sort=False)
                for d in g["date"].unique()[:sc.MARKOV_MIN_DIAS]]
    out = {
        "version": 1, "corte": str(corte), "tz": sc.TZ_DATOS, "alpha": sc.MARKOV_ALPHA,
        "ventana_dias": sc.MARKOV_VENTANA_DIAS, "min_dias": sc.MARKOV_MIN_DIAS, "franjas": sc.MARKOV_FRANJAS,
        "tipos": tipos, "q": q.tolist(), "pop": [[a, b, c, n] for (a, b, c), n in pop_t.items()],
        "llr_ref": llr_ref.round(6).tolist(), "nudos": nudos,
        "sorpresa_ref": np.sort(np.round(sorpresa, 6)).tolist(),
        "n_dias_train": int(len(x)), "n_dias_con_markov": int(x["llr"].notna().sum()),
    }
    sc.OUTPUT_MODEL_DIR.mkdir(parents=True, exist_ok=True)
    p = sc.OUTPUT_MODEL_DIR / "markov_reference.json"
    p.write_text(json.dumps(out), encoding="utf-8")
    print(f"markov_reference: {len(tipos)} tipos, {len(pop_t)} transiciones, {len(llr_ref)} dias con llr, "
          f"nudos {np.round(nudos, 2).tolist()} -> {p}")


if __name__ == "__main__":
    main()

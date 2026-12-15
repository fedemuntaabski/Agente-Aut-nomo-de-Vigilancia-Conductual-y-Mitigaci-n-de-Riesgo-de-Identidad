"""G, P2 (D2'): (uid, fecha, tipo) del automatismo conocido con periodicidad robusta (02_preregistro.md):
un tipo con >= 100 ocurrencias en el dia y fraccion de intervalos dentro de +-10 % de la mediana >= 0,8, que el usuario
ya tuvo asi en >= 50 % de sus 30 dias activos previos. Misma estructura que d2_exclusiones.py.

    python scripts/revision/g_d2p_exclusiones.py   # -> data/sandbox/20261207/g/d2p_exclusiones.parquet
"""
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
MIN_N, TOL, MIN_FRAC, FRAC, VENT = 100, 0.10, 0.8, 0.5, 30


def frac_cerca_mediana(dt):
    dt = dt.dropna().to_numpy()
    if len(dt) == 0:
        return 0.0
    m = np.median(dt)
    return float((np.abs(dt - m) <= TOL * m).mean()) if m > 0 else 0.0


assert frac_cerca_mediana(pd.Series([np.nan, 32, 31, 33, 32, 600])) == 0.8
ev = pd.read_parquet(REPO / "data/sandbox/20261111/etiquetado/eventos_dev.parquet", columns=["uid", "time", "type"])
ev["date"] = ev["time"].dt.strftime("%Y-%m-%d")
ev = ev.sort_values(["uid", "type", "time"])
ev["dt"] = ev.groupby(["uid", "date", "type"])["time"].diff().dt.total_seconds()
n = ev.groupby(["uid", "date", "type"]).size().rename("n").reset_index()
cand = n[n.n >= MIN_N]
ev = ev.merge(cand[["uid", "date", "type"]], on=["uid", "date", "type"])
g = ev.groupby(["uid", "date", "type"]).dt.apply(frac_cerca_mediana).rename("frac").reset_index()
g["periodico"] = g.frac >= MIN_FRAC
dias = pd.read_parquet(REPO / "data/sandbox/20261111/etiquetado/eventos_dev.parquet", columns=["uid", "time"])
dias = dias.assign(date=dias.time.dt.strftime("%Y-%m-%d"))[["uid", "date"]].drop_duplicates().sort_values(["uid", "date"])
per = g[g.periodico][["uid", "date", "type"]]
filas = []
for uid, d in dias.groupby("uid"):
    p = per[per.uid == uid]
    if p.empty:
        continue
    fechas = d.date.tolist()
    marca = {t: set(x.date) for t, x in p.groupby("type")}
    for i, f in enumerate(fechas):
        prev = fechas[max(0, i - VENT):i]
        if not prev:
            continue
        for t, s in marca.items():
            if f in s and sum(x in s for x in prev) / len(prev) >= FRAC:
                filas.append((uid, f, t))
out = pd.DataFrame(filas, columns=["uid", "date", "type"])
(REPO / "data/sandbox/20261207/g").mkdir(parents=True, exist_ok=True)
out.to_parquet(REPO / "data/sandbox/20261207/g/d2p_exclusiones.parquet", index=False)
print(f"periodicos: {int(g.periodico.sum())} (uid,dia,tipo) de {len(g)} candidatos; excluidos por conocidos: {len(out)} en {out.uid.nunique()} usuarios")
print(out.groupby(["uid", "type"]).size().sort_values(ascending=False).head(10).to_string())

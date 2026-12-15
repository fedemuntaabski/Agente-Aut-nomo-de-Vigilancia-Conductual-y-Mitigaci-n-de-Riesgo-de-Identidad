"""D2: (uid, fecha, tipo) del automatismo conocido, segun el preregistro (04_criterios.md):
un tipo con >= 100 ocurrencias en el dia y coeficiente de variacion de los intervalos < 0,2 (periodico), que el usuario
ya tuvo con ese mismo patron en >= 50 % de sus 30 dias activos previos. Usuarios DEV, todas las fechas.

    python scripts/revision/d2_exclusiones.py   # -> data/sandbox/20261207/d/d2_exclusiones.parquet
"""
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
MIN_N, MAX_CV, FRAC, VENT = 100, 0.2, 0.5, 30
ev = pd.read_parquet(REPO / "data/sandbox/20261111/etiquetado/eventos_dev.parquet", columns=["uid", "time", "type"])
ev["date"] = ev["time"].dt.strftime("%Y-%m-%d")
ev = ev.sort_values(["uid", "type", "time"])
ev["dt"] = ev.groupby(["uid", "date", "type"])["time"].diff().dt.total_seconds()
g = ev.groupby(["uid", "date", "type"]).agg(n=("time", "size"), m=("dt", "mean"), s=("dt", "std")).reset_index()
g["periodico"] = (g.n >= MIN_N) & (g.s / g.m < MAX_CV)
dias = ev[["uid", "date"]].drop_duplicates().sort_values(["uid", "date"])
per = g[g.periodico][["uid", "date", "type"]]
filas = []
for uid, d in dias.groupby("uid"):
    fechas = d.date.tolist()
    p = per[per.uid == uid]
    if p.empty:
        continue
    marca = {t: set(x.date) for t, x in p.groupby("type")}
    for i, f in enumerate(fechas):
        prev = fechas[max(0, i - VENT):i]
        if not prev:
            continue
        for t, s in marca.items():
            if f in s and sum(x in s for x in prev) / len(prev) >= FRAC:
                filas.append((uid, f, t))
out = pd.DataFrame(filas, columns=["uid", "date", "type"])
(REPO / "data/sandbox/20261207/d").mkdir(parents=True, exist_ok=True)
out.to_parquet(REPO / "data/sandbox/20261207/d/d2_exclusiones.parquet", index=False)
print(f"periodicos: {int(g.periodico.sum())} (uid,dia,tipo); excluidos por conocidos: {len(out)} en {out.uid.nunique()} usuarios")
print(out.groupby(["uid", "type"]).size().sort_values(ascending=False).head(10).to_string())

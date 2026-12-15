"""Auditoria de notebooks, punto 3 (zona horaria): cuanto cambia el agregado usuario-dia de v1 (hora y dia UTC)
si las horas se calculan en Europe/Vienna (efecto de v2 'a4') o si ademas el dia se corta en hora local.

Solo lectura: lee uid/time de data/processed/clean_{valid,low_activity}_*.parquet (la base del IsolationForest)
y escribe un JSON en data/sandbox/. No toca artefactos.

    python scripts/evidencia/auditoria_tz_utc_vienna.py data/sandbox/20261023/tz_utc_vienna.json
"""
import glob
import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
TZ = "Europe/Vienna"
parts_utc, parts_loc = [], []
for f in sorted(glob.glob(str(REPO / "data/processed/clean_valid_*.parquet")) + glob.glob(str(REPO / "data/processed/clean_low_activity_*.parquet"))):
    d = pd.read_parquet(f, columns=["uid", "time"])
    t = d["time"]
    loc = t.dt.tz_convert(TZ)
    d = pd.DataFrame({"uid": d["uid"].astype("category"), "date_utc": t.dt.date, "date_loc": loc.dt.date,
                      "h_utc": t.dt.hour.astype("int8"), "h_loc": loc.dt.hour.astype("int8")})
    d["off_utc"] = ((d.h_utc < 7) | (d.h_utc > 20)).astype("int8")
    d["off_loc"] = ((d.h_loc < 7) | (d.h_loc > 20)).astype("int8")
    d["cambia_fecha"] = (d.date_utc != d.date_loc).astype("int8")
    g = d.groupby(["uid", "date_utc"], observed=True).agg(n=("h_utc", "size"), s_utc=("h_utc", "sum"), s_loc=("h_loc", "sum"),
                                                          off_utc=("off_utc", "sum"), off_loc=("off_loc", "sum"), cambia=("cambia_fecha", "sum"))
    parts_utc.append(g.reset_index())
    parts_loc.append(d.groupby(["uid", "date_loc"], observed=True).size().rename("n").reset_index())
    print(f, len(d), flush=True)
u = pd.concat(parts_utc).groupby(["uid", "date_utc"], observed=True).sum().reset_index()
l = pd.concat(parts_loc).groupby(["uid", "date_loc"], observed=True)["n"].sum().reset_index()
u["avg_utc"], u["avg_loc"] = u.s_utc / u.n, u.s_loc / u.n
u["ofr_utc"], u["ofr_loc"] = u.off_utc / u.n, u.off_loc / u.n
dh, do = (u.avg_loc - u.avg_utc).abs(), (u.ofr_loc - u.ofr_utc).abs()
claves_u = set(zip(u.uid, u.date_utc)); claves_l = set(zip(l.uid, l.date_loc))
res = {
    "eventos": int(u.n.sum()), "eventos_con_fecha_distinta": int(u.cambia.sum()),
    "pct_eventos_fecha_distinta": float(u.cambia.sum() / u.n.sum() * 100),
    "uid_dias_utc": len(claves_u), "uid_dias_locales": len(claves_l),
    "uid_dias_solo_en_utc": len(claves_u - claves_l), "uid_dias_solo_en_local": len(claves_l - claves_u),
    "uid_dias_con_algun_evento_que_cambia_de_fecha": int((u.cambia > 0).sum()),
    "pct_uid_dias_con_algun_evento_que_cambia_de_fecha": float((u.cambia > 0).mean() * 100),
    "avg_hour_delta_medio_h": float(dh.mean()), "avg_hour_delta_p95_h": float(dh.quantile(.95)),
    "off_hours_ratio_delta_medio": float(do.mean()), "off_hours_ratio_delta_p95": float(do.quantile(.95)),
    "uid_dias_off_hours_cambia_mas_0.10": int((do > .10).sum()), "pct_uid_dias_off_hours_cambia_mas_0.10": float((do > .10).mean() * 100),
    "uid_dias_off_hours_cambia_cualquier": int((do > 0).sum()),
}
Path(sys.argv[1]).write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))

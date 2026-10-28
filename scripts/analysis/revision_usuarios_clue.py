"""Revision de la clasificacion de usuarios de CLUE-LDS (Fase2 classify_user). Solo lectura.
Por uid y categoria: eventos, dias activos, eventos por dia activo, % fuera de horario (Viena, 20-07 h),
% fin de semana, horas distintas del dia con actividad (mediana), span. Lee data/processed/clean_*.parquet por archivo.
  python scripts/analysis/revision_usuarios_clue.py
Salida: data/sandbox/20261028/clue_usuarios/perfil_usuarios.parquet y resumen.json
"""
import glob
import json
from pathlib import Path

import pandas as pd

OUT = Path("data/sandbox/20261028/clue_usuarios")
K = ["uid", "cat", "uidType", "date"]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    dias, horas = [], []
    for f in sorted(glob.glob("data/processed/clean_*.parquet")):
        d = pd.read_parquet(f, columns=["uid", "time", "uidType", "entity_category"])
        t = d["time"].dt.tz_convert("Europe/Vienna")
        h = t.dt.hour
        d = pd.DataFrame({"uid": d["uid"], "cat": d["entity_category"], "uidType": d["uidType"].fillna("na"),
                          "date": t.dt.date, "hour": h, "off": ((h >= 20) | (h < 7)).astype("int32"),
                          "we": (t.dt.dayofweek >= 5).astype("int32")})
        dias.append(d.groupby(K).agg(n=("hour", "size"), off=("off", "sum"), we=("we", "sum")).reset_index())
        horas.append(d.groupby(K + ["hour"]).size().reset_index()[K + ["hour"]])
        print(f, len(d), flush=True)
    p = pd.concat(dias).groupby(K, as_index=False).sum()
    nh = pd.concat(horas).drop_duplicates().groupby(K).size().rename("n_horas").reset_index()
    p = p.merge(nh, on=K)
    u = p.groupby(["uid", "cat", "uidType"]).agg(eventos=("n", "sum"), dias=("date", "nunique"), off=("off", "sum"),
                                                we=("we", "sum"), horas_dia_med=("n_horas", "median"),
                                                primero=("date", "min"), ultimo=("date", "max")).reset_index()
    u["ev_por_dia"] = u.eventos / u.dias
    u["pct_fuera_horario"] = u.off / u.eventos
    u["pct_fin_de_semana"] = u.we / u.eventos
    u["span_dias"] = (pd.to_datetime(u.ultimo) - pd.to_datetime(u.primero)).dt.days + 1
    u = u.drop(columns=["off", "we"])
    u.to_parquet(OUT / "perfil_usuarios.parquet")
    p.to_parquet(OUT / "usuario_dia.parquet")
    q = lambda s: [round(float(v), 3) for v in s.quantile([.1, .5, .9])]
    res = {}
    for c, x in u.groupby("cat"):
        res[c] = {"uids": int(len(x)), "eventos": int(x.eventos.sum()), "ev_por_dia_p10_50_90": q(x.ev_por_dia),
                  "dias_p10_50_90": q(x.dias), "pct_fuera_horario_p10_50_90": q(x.pct_fuera_horario),
                  "pct_fin_de_semana_p10_50_90": q(x.pct_fin_de_semana),
                  "horas_activas_por_dia_p10_50_90": q(x.horas_dia_med), "uidType": x.uidType.value_counts().to_dict()}
    (OUT / "resumen.json").write_text(json.dumps(res, indent=2, default=str))
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()

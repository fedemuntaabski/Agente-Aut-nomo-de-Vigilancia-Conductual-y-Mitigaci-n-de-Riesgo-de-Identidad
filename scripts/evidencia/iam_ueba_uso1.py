"""Primer uso de IAM-UEBA (docs/data/iam_ueba.md, "Uso 1"): perfilado y tasa de disparos de la regla de ubicacion.

Lee data/iam_ueba/events.csv (Zenodo 22871318, real, sin etiquetas). No entrena ni toca artefactos. La regla se
simula con scripts/benchmark/puntuar.ubicacion_por_dia (la misma que evalua el gate RF-21), sobre los eventos de
actores humanos en orden de tiempo; el pais es el token geo_country (la regla solo compara igualdad).

    python scripts/evidencia/iam_ueba_uso1.py            -> reports/iam_ueba/uso1.json
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
os.environ.update(SCORING_TERCER_MODELO="iso", SCORING_FAKE_REDIS="1", SUPABASE_DB_URL="", SCORING_PAIS_NUEVO_NIVEL="")
sys.path[:0] = [str(RAIZ / "scripts/benchmark"), str(RAIZ / "scripts")]
import pandas as pd  # noqa: E402
import puntuar as P  # noqa: E402

CSV = RAIZ / "data/iam_ueba/events.csv"
SALIDA = RAIZ / "reports/iam_ueba/uso1.json"
UMBRAL_RUIDOSA = 0.01  # criterio fijado antes de medir (iam_ueba.md, Uso 1)


def main() -> None:
    ev = pd.read_csv(CSV, usecols=["event_id", "timestamp", "event_source", "actor", "action", "geo_country"],
                     dtype={"geo_country": "string", "actor": "string"})
    res = {"filas": len(ev), "por_canal": ev.event_source.value_counts().to_dict(),
           "pct_con_pais_por_canal": ev.geo_country.notna().groupby(ev.event_source).mean().round(4).to_dict()}
    h = ev[ev.actor.notna() & (ev.actor != "system")].copy()
    h["time"] = pd.to_datetime(h["timestamp"], utc=True)  # zona no declarada: se asume UTC (ver hora_log_in)
    h["date"] = h["time"].dt.strftime("%Y-%m-%d")
    dias_u = h.groupby("actor")["date"].nunique()
    logins = h[(h.event_source == "login_portal") & (h.action == "log_in")]
    res.update(actores_humanos=int(h.actor.nunique()), actores_3_dias=int((dias_u >= 3).sum()),
               eventos_humanos=len(h), pct_humanos_con_pais=round(float(h.geo_country.notna().mean()), 4),
               hora_log_in_pct=(logins["time"].dt.hour.value_counts(normalize=True).sort_index() * 100).round(1).to_dict())

    h = h.sort_values(["actor", "time", "event_id"], kind="mergesort")
    h["time_str"] = h["time"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    h["location_country"] = h["geo_country"].fillna("unknown")
    h = h.rename(columns={"actor": "uid"})
    alertas = P.ubicacion_por_dia(h[["uid", "time_str", "location_country"]])
    # control de cordura: el primer pais conocido de un uid sin historia nunca dispara
    primero = h[h.location_country != "unknown"].groupby("uid")["date"].first()
    orden = h.drop_duplicates(["uid", "date"]).assign(k=lambda x: x.groupby("uid").cumcount()).set_index(["uid", "date"])["k"]
    paises_dia = h[h.location_country != "unknown"].groupby(["uid", "date"])["location_country"].nunique()
    # sin historia solo puede disparar por cambio de pais (dos paises conocidos ese mismo dia)
    malos = [(u, f) for u, f in primero.items() if (u, f) in alertas and orden[(u, f)] < 3 and paises_dia[(u, f)] < 2]
    assert not malos, malos[:5]

    con_pais = h[h.location_country != "unknown"].groupby(["uid", "date"]).size().index
    n = len(con_pais)
    disp = pd.Series([(u, d) in alertas for u, d in con_pais], index=con_pais)
    tasa = float(disp.mean()) if n else 0.0
    por_anio = disp.groupby(disp.index.get_level_values("date").str[:4]).agg(["mean", "size", "sum"])
    res["regla_ubicacion"] = {
        "usuario_dias_con_pais": n, "disparos": int(disp.sum()), "tasa": round(tasa, 4),
        "usuarios_con_pais": int(con_pais.get_level_values("uid").nunique()),
        "usuarios_con_disparo": int(len({u for u, _ in alertas})),
        "por_anio": {a: {"tasa": round(float(r["mean"]), 4), "dias": int(r["size"]), "disparos": int(r["sum"])} for a, r in por_anio.iterrows()},
        "criterio": f"> {UMBRAL_RUIDOSA:.0%} = ruidosa en dominio IAM",
        "veredicto": "ruidosa" if tasa > UMBRAL_RUIDOSA else "no ruidosa",
    }
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()

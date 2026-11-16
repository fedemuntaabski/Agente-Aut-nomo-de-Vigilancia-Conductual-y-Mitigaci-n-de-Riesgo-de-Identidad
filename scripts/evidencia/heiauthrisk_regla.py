"""Regla de ubicacion contra provider_suspicious en HEIAuthRisk (docs/data/heiauthrisk.md, protocolo previo).

Datos reales de login (Google, dos universidades). La etiqueta es la senal del proveedor, no verdad de ataque.
    python scripts/evidencia/heiauthrisk_regla.py   -> reports/heiauthrisk/regla.json
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
os.environ.update(SCORING_TERCER_MODELO="iso", SCORING_FAKE_REDIS="1", SUPABASE_DB_URL="", SCORING_PAIS_NUEVO_NIVEL="")
sys.path[:0] = [str(RAIZ / "scripts/benchmark"), str(RAIZ / "scripts")]
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import puntuar as P  # noqa: E402
from app.scoring import markov_service, ubicacion_service  # noqa: E402

CSV = RAIZ / "data/heiauthrisk/extraido/salomaopena-HEIAuthRisk-9de59d0/public/data/HEIAuthRisk_public_v1.csv"
SALIDA = RAIZ / "reports/heiauthrisk/regla.json"


def metricas(pred: np.ndarray, y: np.ndarray) -> dict:
    tp, fp = int((pred & y).sum()), int((pred & ~y).sum())
    fn, tn = int((~pred & y).sum()), int((~pred & ~y).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    prev = y.mean()
    return {"n": len(y), "tp": tp, "fp": fp, "fn": fn, "tn": tn, "prevalencia": prev, "precision": prec, "recall": rec,
            "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0, "fpr": fp / (fp + tn) if fp + tn else 0.0,
            "lift": prec / prev if prev else 0.0}


def con_ic(df: pd.DataFrame, rng) -> dict:
    base = {k: round(float(v), 4) for k, v in metricas(df.pred.to_numpy(), df.y.to_numpy()).items()}
    idx = df.groupby("uid").indices
    us = np.array(list(idx))
    bs = {k: [] for k in ("precision", "recall", "lift", "f1")}
    p, y = df.pred.to_numpy(), df.y.to_numpy()
    for _ in range(1000):
        s = np.concatenate([idx[u] for u in rng.choice(us, len(us))])
        m = metricas(p[s], y[s])
        for k in bs:
            bs[k].append(m[k])
    base["ic95"] = {k: [round(float(q), 4) for q in np.quantile(v, [.025, .975])] for k, v in bs.items()}
    return base


def main() -> None:
    d = pd.read_csv(CSV)
    d["t"] = pd.to_datetime(d["event_time_hour_utc"], utc=True)
    d = d.sort_values(["actor_pseudo_id", "t", "event_id"], kind="mergesort").reset_index(drop=True)
    d["date"] = d["t"].dt.strftime("%Y-%m-%d")
    d["time_str"] = d["t"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    d["uid"], d["location_country"] = d["actor_pseudo_id"], d["ip_country"].fillna("unknown")

    # mismo recorrido que puntuar.ubicacion_por_dia, guardando el estado por evento
    marca = np.zeros(len(d), bool)
    for _, ix in d.groupby("uid", sort=False).indices.items():
        dias, estado = [], None
        for i in ix:
            dias, con_historia = markov_service.historia_iso(dias, d.at[i, "date"])
            estado, nuevo = ubicacion_service.actualizar(estado, d.at[i, "location_country"], d.at[i, "date"], con_historia)
            marca[i] = nuevo is not None
    oficial = P.ubicacion_por_dia(d[["uid", "time_str", "location_country"]])
    assert set(zip(d.uid[marca], d.date[marca])) == set(oficial), "el recorrido no coincide con puntuar.ubicacion_por_dia"

    d["pred"], d["y"] = marca, d["provider_suspicious"].astype(int).astype(bool)
    control = float(((d.is_new_country == 1) | (d.country_changed == 1))[marca].mean()) if marca.any() else None
    dia = d.groupby(["uid", "date"]).agg(pred=("pred", "any"), y=("y", "any")).reset_index()
    rng = np.random.default_rng(0)
    res = {"eventos": int(len(d)), "actores": int(d.uid.nunique()), "usuario_dias": int(len(dia)),
           "control_pct_marcados_con_pais_nuevo_o_cambio": round(control, 4) if control is not None else None,
           "evento": con_ic(d[["uid", "pred", "y"]], rng), "usuario_dia": con_ic(dia, rng)}
    lo = res["usuario_dia"]["ic95"]["lift"][0]
    res["criterio"] = "concuerda por encima del azar si IC95 inferior del lift (usuario-dia) > 1"
    res["veredicto"] = "concuerda" if lo > 1 else "no concuerda"
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()

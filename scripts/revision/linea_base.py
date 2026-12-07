"""Linea base propia por usuario-dia (DEV, todas las fechas) desde eventos_dev.parquet de la ronda 1:
conteos por grupo de operacion, p90 de los 30 dias activos previos, maximo previo y dias previos."""
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
GRUPOS = {"lecturas": ["file_accessed"], "escrituras": ["file_written", "file_created", "file_updated"],
          "borrados": ["file_deleted", "deleted_from_trashbin"],
          "admin": ["user_added_to_group", "user_created", "user_removed_from_group", "quota_changed", "user_became_groupadmin",
                    "group_created", "user_deleted", "password_changed", "app_enabled", "email_changed", "app_disabled"],
          "login_failed": ["login_failed"]}
COLS = ["n_events", "lecturas", "escrituras", "borrados", "comparticion", "admin", "login_failed"]


def linea_base(ventana: int = 30) -> pd.DataFrame:
    ev = pd.read_parquet(REPO / "data/sandbox/20261111/etiquetado/eventos_dev.parquet", columns=["uid", "time", "type"])
    ev["date"] = ev["time"].dt.strftime("%Y-%m-%d")
    grupos = dict(GRUPOS, comparticion=sorted(t for t in ev.type.unique() if "share" in t))
    dia = ev.groupby(["uid", "date"]).size().rename("n_events").reset_index()
    for g, ts in grupos.items():
        dia = dia.merge(ev[ev.type.isin(ts)].groupby(["uid", "date"]).size().rename(g), on=["uid", "date"], how="left")
    dia = dia.fillna(0).sort_values(["uid", "date"]).reset_index(drop=True)
    for col in COLS:
        p90, mx = [], []
        for _, g in dia.groupby("uid", sort=False):
            v = g[col].to_numpy(float)
            for i in range(len(v)):
                prev = v[max(0, i - ventana):i]
                p90.append(np.quantile(prev, 0.9) if len(prev) else np.nan)
                mx.append(v[:i].max() if i else np.nan)
        dia[f"{col}_p90"] = p90
        dia[f"{col}_max"] = mx
    dia["dias_previos"] = dia.groupby("uid").cumcount()
    return dia

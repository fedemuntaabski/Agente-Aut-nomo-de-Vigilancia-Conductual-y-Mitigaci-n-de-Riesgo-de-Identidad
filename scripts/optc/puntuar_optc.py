"""Piloto OpTC, paso 2: puntua los parquets de extraer_ecar.py con los modelos vigentes, SIN reentrenar.

Reusa las funciones de scripts/benchmark/puntuar.py (mismas que produccion): agregado usuario-dia
(IsolationForest), chunks de 50 eventos (LSTM), hibrido + decay + regla de piso. uid = host|usuario
(como el agente). Sin Redis ni Postgres. Verifica sha256 de los artefactos antes y despues.

Positivos (ground truth OpTCRedTeamGroundTruth.pdf, Day 2, 24/09/2019, SysClient0501):
  bantonio (victima del phishing), sysadmin (cuenta del RDP del atacante), administrator.

    python scripts/optc/puntuar_optc.py data/optc/eval_a.parquet data/optc/eval_b.parquet data/optc/ben_*.parquet
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "benchmark"))
import puntuar as P  # noqa: E402  (importa tensorflow antes que pandas)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ATAQUE_DIA = "2019-09-24"
ATAQUE_HOST = "SysClient0501"
ATAQUE_USERS = {"bantonio", "sysadmin", "administrator"}
SALIDA = REPO / "data" / "optc"


def main(rutas: list[str]) -> None:
    rutas_art = {k: v for k, v in P.ARTIFACT_PATHS.items()}
    hash_antes = P.integridad.hashes(rutas_art)
    a = P.cargar_artefactos(REPO)
    P.FS = P.feature_set_de(a.config)
    P.TZ = a.config.get("zona_horaria_datos")
    assert P.FS == "v1", "el piloto asume el feature set v1 vigente"

    ev = pd.concat([pd.read_parquet(r) for r in rutas], ignore_index=True)
    ev = ev.drop_duplicates("id").sort_values(["uid", "time", "id"], kind="mergesort").reset_index(drop=True)
    ev = P.preparar(ev)
    print(f"{len(ev)} eventos, {ev.uid.nunique()} uid (host|usuario); tipos: {ev.type.value_counts().to_dict()}")

    dias, chunks = [], []
    for uid, g in ev.groupby("uid", sort=True):
        dias += [{"uid": uid, **r} for r in P.agregados_diarios(g)]
        flujo, ch = P.FlujoLstm(a.type_encoding), []
        for t, tipo, pais in zip(g["time_py"], g["type"], g["location_country"]):
            flujo.evento(t, tipo, pais, False, ch)
        chunks += [(uid, c[0].isoformat(), c[1]) for c in ch]
    df = P.puntuar_iso(pd.DataFrame(dias), a)
    err = P.errores_chunks([c[2] for c in chunks], a)
    ch = pd.DataFrame({"uid": [c[0] for c in chunks], "fin": [c[1] for c in chunks], "err": err})
    por_uid = {u: g for u, g in ch.groupby("uid")}
    df["chunks_cum"], df["risk_lstm"] = 0, np.nan
    for uid, idx in df.groupby("uid").groups.items():
        if uid in por_uid:
            g = por_uid[uid]
            n, r = P.lstm_por_dia(list(df.loc[idx, "date"]), list(g["fin"]), g["err"].to_numpy(), a)
            df.loc[idx, "chunks_cum"], df.loc[idx, "risk_lstm"] = n, r
    df = P.hibrido(df, a)
    df["hibrido_decay"] = np.nan
    for uid, idx in df.groupby("uid").groups.items():
        df.loc[idx, "hibrido_decay"] = P.decay(df.loc[idx, "date"], df.loc[idx, "hibrido"], a.config["vida_media_dias"])
    df["nivel_decay"] = P.niveles(df, "hibrido_decay", a)
    df["host"] = df["uid"].str.split("|").str[0]
    df["user"] = df["uid"].str.split("|").str[1]
    df["ataque"] = (df["date"] == ATAQUE_DIA) & (df["host"] == ATAQUE_HOST) & df["user"].isin(ATAQUE_USERS)
    df.to_parquet(SALIDA / "scores_optc.parquet", index=False)
    P.integridad.verificar(hash_antes, rutas_art, SALIDA / "integridad_optc.json")

    print(f"\n{len(df)} uid-dia, {int(df.ataque.sum())} de ataque, {len(ch)} chunks LSTM")
    cols = ["uid", "date", "n_events", "n_distinct_types", "n_file_events", "n_login_events", "risk_iso", "risk_lstm",
            "hibrido", "nivel", "ataque"]
    print("\n--- uid-dia de ataque ---")
    print(df.loc[df.ataque, cols].to_string(index=False))
    print("\n--- mismos usuarios en otros dias / hosts ---")
    print(df.loc[~df.ataque & df.user.isin(ATAQUE_USERS), cols].to_string(index=False))
    print("\n--- top 15 por hibrido ---")
    print(df.sort_values("hibrido", ascending=False).head(15)[cols].to_string(index=False))
    base = df[~df.ataque]
    for col in ("risk_iso", "hibrido"):
        pct = [(base[col] < v).mean() * 100 for v in df.loc[df.ataque, col]]
        print(f"percentil de cada uid-dia de ataque en {col} frente a los {len(base)} restantes: {np.round(pct, 1).tolist()}")
    print(f"\nFPR proxy (sin ataque): >= alto {(base.nivel.isin(['alto', 'critico'])).mean():.3f}, critico "
          f"{(base.nivel == 'critico').mean():.3f}; anom_iso {base.anom_iso.mean():.3f}")


if __name__ == "__main__":
    main(sys.argv[1:])

"""Mide cuanto tarda un uid real en cerrar el primer chunk LSTM (50 eventos
sin solape, `SEQUENCE_LENGTH` en `api/app/scoring/lstm_service.py:19`).

Follow-up puntual a docs/general/diagnostico_critico_hibrido_iso_lstm_20260927.md
seccion 3, que estimo esto por proxy (usando la medicion real de
umbral_aprendizaje=20, docs/general/rf24_25_umbral_aprendizaje_configurable.md
Parte 0) porque nadie habia corrido el calculo directo. El script de esa
medicion de umbral=20 no existe en el repo (era ad-hoc, no versionado) -- no
hay nada que adaptar de ese lado.

Solo lectura sobre data/processed/clean_valid_*.parquet. No reentrena, no
llama a la API/Redis, no invoca ningun modelo -- solo necesita
`artifacts.type_encoding` (dict de produccion) para replicar la regla exacta
de elegibilidad que aplica `update_lstm_buffer` (lstm_service.py:29-34):
un evento entra al buffer solo si `type_encoded = type_encoding.get(tipo)`
no es None. El chunk cierra al 50o evento ELEGIBLE, no al 50o evento crudo
-- ambos conteos se reportan por separado.

Invocar SIEMPRE con el interprete de .venv:
    .venv\\Scripts\\python.exe scripts\\analysis\\lstm_chunk1_timing.py
"""
from __future__ import annotations

import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "api"))

from app.scoring.artifacts import _build_artifacts  # noqa: E402

DATA_DIR = REPO_ROOT / "data" / "processed"
OUT_DIR = Path(__file__).resolve().parent
SEQUENCE_LENGTH = 50


def cargar_eventos_validos() -> pd.DataFrame:
    files = sorted(glob.glob(str(DATA_DIR / "clean_valid_*.parquet")))
    print(f"Cargando {len(files)} archivos clean_valid_*.parquet...")
    dfs = [pd.read_parquet(f, columns=["uid", "time", "type"]) for f in files]
    df = pd.concat(dfs, ignore_index=True)
    df = df.sort_values(["uid", "time"], kind="mergesort").reset_index(drop=True)
    print(f"Total filas: {len(df):,} ({df['uid'].nunique():,} uids)")
    return df


def medir_por_uid(df: pd.DataFrame, type_encoding: dict[str, int]) -> pd.DataFrame:
    uid_col = df["uid"].to_numpy()
    time_col = df["time"].to_numpy()
    type_col = df["type"].to_numpy()
    n = len(df)

    records = []
    start_idx = 0
    while start_idx < n:
        end_idx = start_idx
        current_uid = uid_col[start_idx]
        while end_idx < n and uid_col[end_idx] == current_uid:
            end_idx += 1

        raw_total_events = end_idx - start_idx
        first_ts = pd.Timestamp(time_col[start_idx])
        eligible_count = 0
        chunk1_close_ts = None

        for i in range(start_idx, end_idx):
            if type_col[i] in type_encoding:
                eligible_count += 1
                if eligible_count == SEQUENCE_LENGTH and chunk1_close_ts is None:
                    chunk1_close_ts = pd.Timestamp(time_col[i])

        delta_horas = (
            (chunk1_close_ts - first_ts).total_seconds() / 3600.0
            if chunk1_close_ts is not None
            else np.nan
        )

        records.append((
            current_uid, raw_total_events, eligible_count,
            chunk1_close_ts is not None, delta_horas,
        ))
        start_idx = end_idx

    return pd.DataFrame(records, columns=[
        "uid", "raw_total_events", "eligible_total_events", "cierra_chunk1", "delta_horas",
    ])


def _test_chunk_close_detection() -> None:
    """Self-check: tipos desconocidos no cuentan, chunk cierra en el evento
    elegible #50 exacto, no en el evento crudo #50."""
    type_encoding = {"a": 0, "b": 1}
    base = pd.Timestamp("2026-01-01T00:00:00Z")

    # 49 elegibles + 1 desconocido + 1 elegible = el 50o elegible es la fila 51 (index 50)
    tipos = ["a"] * 49 + ["desconocido"] + ["b"]
    df = pd.DataFrame({
        "uid": ["u1"] * len(tipos),
        "time": [base + pd.Timedelta(hours=i) for i in range(len(tipos))],
        "type": tipos,
    })
    resultado = medir_por_uid(df, type_encoding)
    fila = resultado.iloc[0]
    assert fila["raw_total_events"] == 51
    assert fila["eligible_total_events"] == 50
    assert fila["cierra_chunk1"] is np.True_ or fila["cierra_chunk1"] is True
    assert fila["delta_horas"] == 50.0  # cierra en la fila index 50 (hora 50), first_ts en hora 0

    # menos de 50 elegibles nunca cierra
    df2 = pd.DataFrame({
        "uid": ["u2"] * 10,
        "time": [base + pd.Timedelta(hours=i) for i in range(10)],
        "type": ["a"] * 10,
    })
    resultado2 = medir_por_uid(df2, type_encoding)
    fila2 = resultado2.iloc[0]
    assert fila2["cierra_chunk1"] is np.False_ or fila2["cierra_chunk1"] is False
    assert np.isnan(fila2["delta_horas"])

    print("Self-check OK: deteccion de cierre de chunk1 correcta.")


def main():
    _test_chunk_close_detection()

    print("\nCargando artefactos (solo para artifacts.type_encoding)...")
    artifacts = _build_artifacts()
    type_encoding = artifacts.type_encoding

    df = cargar_eventos_validos()
    resultado = medir_por_uid(df, type_encoding)
    resultado.to_parquet(OUT_DIR / "lstm_chunk1_timing.parquet", index=False)

    total_uids = len(resultado)
    cierran = resultado[resultado["cierra_chunk1"]]
    no_cierran = resultado[~resultado["cierra_chunk1"]]
    no_cierran_raw_menor = no_cierran[no_cierran["raw_total_events"] < SEQUENCE_LENGTH]
    no_cierran_raw_mayor = no_cierran[no_cierran["raw_total_events"] >= SEQUENCE_LENGTH]

    print(f"\nTotal uids: {total_uids}")
    print(f"Cierran chunk1: {len(cierran)} ({100*len(cierran)/total_uids:.1f}%)")
    print(f"No cierran: {len(no_cierran)} ({100*len(no_cierran)/total_uids:.1f}%)")
    print(f"  De los cuales, raw_total_events < 50: {len(no_cierran_raw_menor)}")
    print(f"  De los cuales, raw_total_events >= 50 pero eligible < 50: {len(no_cierran_raw_mayor)}")

    if len(cierran) > 0:
        d = cierran["delta_horas"]
        print("\nDistribucion de delta_horas (solo uids que cierran chunk1):")
        for label, val in [
            ("min", d.min()), ("p25", d.quantile(0.25)), ("mediana", d.quantile(0.5)),
            ("p75", d.quantile(0.75)), ("p90", d.quantile(0.9)), ("p99", d.quantile(0.99)),
            ("max", d.max()),
        ]:
            print(f"  {label}: {val:.2f} h ({val/24:.2f} dias)")

    print(f"\nGuardado en {OUT_DIR / 'lstm_chunk1_timing.parquet'}")


if __name__ == "__main__":
    main()

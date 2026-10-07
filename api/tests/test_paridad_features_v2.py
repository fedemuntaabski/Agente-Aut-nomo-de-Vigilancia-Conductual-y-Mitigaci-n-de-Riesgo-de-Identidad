"""Paridad del feature set v2: features.py (produccion, evento a evento) contra lo que
calcularon los notebooks Fase3 v2 (batch) en artifacts_v2/, sobre una muestra de uids.

Diferencia exigida: 0 (mismo valor escalado, bit a bit). Se saltea si no existen
artifacts_v2/ (gitignorado, lo genera artifacts_v2/run_v2.sh) o data/processed/.
"""
from __future__ import annotations

import pickle
import sys
from pathlib import Path

import pytest

from app.scoring import artifacts as _art  # noqa: F401  (TensorFlow antes que pandas en Windows)
from app.scoring.features import (
    FEATURE_SETS, FILE_EVENT_TYPES_V2, SHARE_EVENT_TYPES_V2, DailyAggregateAccumulator,
    compute_lstm_event_features, location_country,
)
from app.scoring.paths import REPO_ROOT

V2 = REPO_ROOT / "artifacts_v2" / "data" / "feature"
PROCESSED = REPO_ROOT / "data" / "processed"
N_UIDS = 6

pytestmark = pytest.mark.skipif(
    not (V2 / "lstm_sequences.npy").exists() or not list(PROCESSED.glob("clean_valid_*.parquet")),
    reason="sin artifacts_v2/ o data/processed/",
)


def _pk(nombre: str):
    with open(V2 / nombre, "rb") as f:
        return pickle.load(f)


def test_constantes_v2_iguales_a_score_common():
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import _score_common as sc

    assert FILE_EVENT_TYPES_V2 == sc.FILE_TYPES_V2
    assert SHARE_EVENT_TYPES_V2 == sc.SHARE_TYPES_V2
    assert FEATURE_SETS["v2"] == (sc.ISO_COLS_V2, sc.LSTM_COLS_V2)


@pytest.fixture(scope="module")
def muestra():
    import numpy as np
    import pandas as pd

    uid_map = np.array(_pk("sequence_uid_map.pkl"))
    uids, n_seq = np.unique(uid_map, return_counts=True)
    chicos = uids[(n_seq >= 3) & (n_seq <= 150)]  # usuarios livianos, pero con varios chunks
    elegidos = list(chicos[:: max(len(chicos) // N_UIDS, 1)][:N_UIDS])
    cols = ["uid", "time", "type", "id", "location_country"]
    ev = pd.concat([pd.read_parquet(f, columns=cols, filters=[("uid", "in", elegidos)])
                    for f in sorted(PROCESSED.glob("clean_valid_*.parquet"))], ignore_index=True)
    ev = ev.sort_values(["uid", "time", "id"], kind="mergesort").reset_index(drop=True)
    return elegidos, ev, uid_map


def test_isoforest_v2_paridad(muestra):
    import numpy as np
    import pandas as pd

    elegidos, ev, _ = muestra
    off = pd.read_parquet(V2 / "isoforest_features.parquet")
    off = off[off["uid"].isin(elegidos)].astype({"date": str}).sort_values(["uid", "date"]).reset_index(drop=True)
    cols = FEATURE_SETS["v2"][0]
    filas = []
    for uid, g in ev.groupby("uid", sort=True):
        acc = None
        for t, tipo, pais in zip(g["time"], g["type"], g["location_country"]):
            s = t.strftime("%Y-%m-%dT%H:%M:%SZ")
            if acc is None or acc.date != s[:10]:
                if acc is not None:
                    filas.append({"uid": uid, "date": acc.date, **acc.as_feature_dict("v2")})
                acc = DailyAggregateAccumulator(date=s[:10])
            acc.add_event({"time": s, "type": tipo, "location": {"countryCode": pais}}, "v2", "Europe/Vienna")
        filas.append({"uid": uid, "date": acc.date, **acc.as_feature_dict("v2")})
    prod = pd.DataFrame(filas).sort_values(["uid", "date"]).reset_index(drop=True)
    assert prod[["uid", "date"]].equals(off[["uid", "date"]])
    escalado = _pk("scaler_isoforest.pkl").transform(prod[cols])
    assert np.abs(escalado - off[cols].to_numpy()).max() == 0.0


def test_lstm_v2_paridad(muestra):
    import numpy as np

    elegidos, ev, uid_map = muestra
    seqs = np.load(V2 / "lstm_sequences.npy", mmap_mode="r")
    scaler, te = _pk("scaler_lstm.pkl"), _pk("type_encoding.pkl")
    peor = 0.0
    for uid, g in ev.groupby("uid", sort=True):
        last, vecs = (None, None, None), []
        for t, tipo, pais in zip(g["time"].dt.to_pydatetime(), g["type"], g["location_country"]):
            pais = location_country({"location": {"countryCode": pais}})
            f = compute_lstm_event_features(t, tipo, pais, *last, te, "v2")
            last = (t, pais, tipo)
            vecs.append(f.as_vector("v2"))
        n = len(vecs) // 50
        prod = scaler.transform(np.array(vecs[: n * 50], dtype=float)).reshape(n, 50, -1)
        off = seqs[np.flatnonzero(uid_map == uid)]
        assert off.shape == prod.shape, uid
        peor = max(peor, float(np.abs(prod - off).max()))
    assert peor == 0.0, f"max|diff| = {peor:.3e}"

"""F2: el pipeline de la API con SCORING_TERCER_MODELO=markov, reproducido offline sobre DEV (sin pais).

Score del dia = markov_calibrar(max(risk_iso, percentil Markov contra llr_ref), nudos) como en hybrid_service (sin
perfil Markov, risk_iso tal cual: cobertura parcial); despues
el decaimiento de produccion (vida media 3 dias) sobre la linea de tiempo real de cada usuario, y para cada mundo S1/S2/S3
desde el ancla del ultimo dia real anterior a T. Nivel >= alto = score >= 70, con y sin regla de piso (ISO anomalo o
Markov >= percentil 95). Referencia: hibrido_decay y nivel_decay de produccion en las mismas filas.
Solo lectura. Salida: data/sandbox/20261028/f2/pipeline_offline_dev.json

    python scripts/analysis/markov_api_offline.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1]))
import _score_common as sc  # noqa: E402

S = Path("data/sandbox/20261028")
REF = S / "f2/models/score_hibrido/markov_reference.json"
VIDA = 3.0


def main():
    ref = json.loads(REF.read_text())
    llr_ref, nudos = np.array(ref["llr_ref"]), ref["nudos"]
    mk = pd.read_parquet(S / "f1/scores_elegida_xai.parquet", columns=["world_id", "uid", "date", "label", "nd", "llr_a1.0"])
    mk = mk.rename(columns={"llr_a1.0": "llr"})
    pct = lambda x: np.where(np.isnan(x), 0.0, sc.to_risk_percentile(np.nan_to_num(x), llr_ref, True))  # noqa: E731

    real = pd.read_parquet("data/benchmark/ampliado/dias_v1.parquet", columns=["uid", "date", "risk_iso", "anom_iso"])
    real["date"] = real["date"].astype(str)
    real = real.merge(mk[mk.label == 0][["uid", "date", "llr"]], on=["uid", "date"], how="left")
    real["pmk"] = pct(real["llr"].to_numpy())
    real["dia"] = np.where(real.llr.isna(), real.risk_iso, sc.markov_calibrar(np.maximum(real.risk_iso, real.pmk), nudos))
    real = real.sort_values(["uid", "date"])
    real["dec"] = np.concatenate([sc.apply_temporal_decay(g.date, g.dia, VIDA) for _, g in real.groupby("uid", sort=False)])

    sv = pd.read_parquet("data/benchmark/ampliado/scores_v1.parquet")
    sv = sv[sv.pais.isin(["sin_pais", "original"])].assign(date=lambda d: d.date.astype(str))
    mundos = pd.read_parquet("data/benchmark/ampliado/mundos.parquet")
    dev = mundos[(mundos.bench == "DEV") & (mundos.pais == "sin_pais")]
    vict = set(dev.victima)
    pos = sv[(sv.label == 1) & sv.world_id.isin(dev.world_id)].merge(
        mk[mk.label == 1][["world_id", "uid", "date", "llr"]], on=["world_id", "uid", "date"], how="left")
    pos["pmk"] = pct(pos["llr"].to_numpy())
    pos["dia"] = np.where(pos.llr.isna(), pos.risk_iso, sc.markov_calibrar(np.maximum(pos.risk_iso, pos.pmk), nudos))
    T = dict(zip(dev.world_id, dev["T"].dt.date.astype(str)))
    filas = []
    for w, g in pos.sort_values("date").groupby("world_id"):
        u = g.uid.iloc[0]
        prev = real[(real.uid == u) & (real.date < T[w])].tail(1)
        fechas = ([prev.date.iloc[0]] if len(prev) else []) + g.date.tolist()
        vals = ([prev.dec.iloc[0]] if len(prev) else []) + g.dia.tolist()
        dec = sc.apply_temporal_decay(fechas, vals, VIDA)[len(prev):]
        filas.append(g.assign(dec=dec))
    pos = pd.concat(filas)
    neg = sv[(sv.label == 0) & sv.uid.isin(vict) & (pd.to_datetime(sv.date) > pd.Timestamp(sc.CORTE_TEMPORAL))]
    neg = neg.merge(real[["uid", "date", "dec", "pmk", "llr"]], on=["uid", "date"], how="left")
    res = {"nudos": nudos, "negativos": int(len(neg)), "victimas": int(neg.uid.nunique())}
    for nom, d in (("negativos", neg), *pos.groupby("escenario")):
        alto = d.dec >= 70
        piso = alto | d.anom_iso.astype(bool) | (d.pmk >= 95)
        res[nom] = {"n": int(len(d)), "candidato_alto": round(float(alto.mean()), 4),
                    "candidato_alto_con_piso": round(float(piso.mean()), 4),
                    "candidato_critico": round(float((d.dec >= 90).mean()), 4),
                    "produccion_alto_sin_piso": round(float((d.hibrido_decay >= 70).mean()), 4),
                    "produccion_nivel_alto_o_mas": round(float(d.nivel_decay.isin(["alto", "critico"]).mean()), 4),
                    "produccion_critico": round(float((d.nivel_decay == "critico").mean()), 4)}
    (S / "f2/pipeline_offline_dev.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()

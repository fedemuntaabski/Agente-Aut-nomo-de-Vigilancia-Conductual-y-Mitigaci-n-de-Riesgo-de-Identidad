"""G3 y G2 del segundo /goal: variantes del pipeline del flag Markov, offline sobre CLUE DEV sin pais.

Parte de markov_api_offline.py (16_ §3, mismo calculo que la API) y mide, con el protocolo 11b_protocolo_goal2.md:
  base         maximo calibrado + decaimiento de 3 dias (= la API con el flag)
  sin_decay    maximo calibrado, sin decaimiento (score del dia)
  or_50_50     OR con umbral por detector, presupuesto 5 % repartido ISO 2,5 % / Markov 2,5 % (sin decaimiento)
  or_65_35     idem, ISO 3,25 % / Markov 1,75 %
  movil_30d    base, pero "alto" = score >= cuantil 95 % de los scores reales de todos los usuarios en los 30 dias
               anteriores (umbral por cuantil movil, G2); cold start: cuantil de los dias reales de train
Variante (b) "sin blend del baseline personal": el benchmark ya es dia cerrado sin Fase 2a, asi que coincide con base.
Solo lectura. Salida: data/sandbox/20261028b/g3/variantes_dev.json

    python scripts/analysis/markov_pipeline_variantes.py [TAG]

TAG (default v1) elige los scores ISO de data/benchmark/ampliado/{dias,scores}_TAG.parquet: con `g6_comp` mide el
camino del flag sobre el candidato reentrenado `comp` (G6, 32_promocion_real.md).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1]))
import _score_common as sc  # noqa: E402

S = Path("data/sandbox/20261028")
OUT = Path("data/sandbox/20261028b/g3")
REF = S / "f2/models/score_hibrido/markov_reference.json"
VIDA = 3.0
VENTANA_MOVIL = 30
P_MOVIL = 0.05


def main(tag="v1"):
    OUT.mkdir(parents=True, exist_ok=True)
    ref = json.loads(REF.read_text())
    llr_ref, nudos = np.array(ref["llr_ref"]), ref["nudos"]
    mk = pd.read_parquet(S / "f1/scores_elegida_xai.parquet", columns=["world_id", "uid", "date", "label", "llr_a1.0"])
    mk = mk.rename(columns={"llr_a1.0": "llr"})
    pct = lambda x: np.where(np.isnan(x), 0.0, sc.to_risk_percentile(np.nan_to_num(x), llr_ref, True))  # noqa: E731
    dia_score = lambda d: np.where(d.llr.isna(), d.risk_iso, sc.markov_calibrar(np.maximum(d.risk_iso, d.pmk), nudos))  # noqa: E731

    real = pd.read_parquet(f"data/benchmark/ampliado/dias_{tag}.parquet", columns=["uid", "date", "risk_iso", "anom_iso"])
    real["date"] = real["date"].astype(str)
    real = real.merge(mk[mk.label == 0][["uid", "date", "llr"]], on=["uid", "date"], how="left")
    real["pmk"] = pct(real["llr"].to_numpy())
    real["dia"] = dia_score(real)
    real = real.sort_values(["uid", "date"])
    real["dec"] = np.concatenate([sc.apply_temporal_decay(g.date, g.dia, VIDA) for _, g in real.groupby("uid", sort=False)])

    # umbral movil: por fecha, cuantil 1-P de los `dec` reales (todos los usuarios) de los VENTANA_MOVIL dias previos
    fechas = pd.to_datetime(real.date)
    corte = pd.Timestamp(sc.CORTE_TEMPORAL)
    q_train = float(np.quantile(real.dec[fechas <= corte], 1 - P_MOVIL))
    por_dia = real.assign(f=fechas).groupby("f").dec.apply(np.array)
    umbral = {}
    for f in sorted(por_dia.index):
        if f <= corte:
            continue
        v = [por_dia[g] for g in por_dia.index if f - pd.Timedelta(days=VENTANA_MOVIL) <= g < f]
        v = np.concatenate(v) if v else np.array([])
        umbral[f.date().isoformat()] = float(np.quantile(v, 1 - P_MOVIL)) if len(v) >= 50 else q_train

    sv = pd.read_parquet(f"data/benchmark/ampliado/scores_{tag}.parquet")
    sv = sv[sv.pais.isin(["sin_pais", "original"])].assign(date=lambda d: d.date.astype(str))
    mundos = pd.read_parquet("data/benchmark/ampliado/mundos.parquet")
    dev = mundos[(mundos.bench == "DEV") & (mundos.pais == "sin_pais")]
    vict = set(dev.victima)
    pos = sv[(sv.label == 1) & sv.world_id.isin(dev.world_id)].merge(
        mk[mk.label == 1][["world_id", "uid", "date", "llr"]], on=["world_id", "uid", "date"], how="left")
    pos["pmk"] = pct(pos["llr"].to_numpy())
    pos["dia"] = dia_score(pos)
    T = dict(zip(dev.world_id, dev["T"].dt.date.astype(str)))
    filas = []
    for w, g in pos.sort_values("date").groupby("world_id"):
        u = g.uid.iloc[0]
        prev = real[(real.uid == u) & (real.date < T[w])].tail(1)
        fs = ([prev.date.iloc[0]] if len(prev) else []) + g.date.tolist()
        vals = ([prev.dec.iloc[0]] if len(prev) else []) + g.dia.tolist()
        filas.append(g.assign(dec=sc.apply_temporal_decay(fs, vals, VIDA)[len(prev):]))
    pos = pd.concat(filas)
    neg = sv[(sv.label == 0) & sv.uid.isin(vict) & (pd.to_datetime(sv.date) > corte)]
    neg = neg.merge(real[["uid", "date", "dec", "dia", "pmk", "llr"]], on=["uid", "date"], how="left")

    def variantes(d):
        piso = d.anom_iso.astype(bool) | (d.pmk >= 95)
        um = d.date.map(umbral).fillna(q_train)
        return {
            "base": (d.dec >= 70) | piso,
            "sin_decay": (d.dia >= 70) | piso,
            "or_50_50": (d.risk_iso >= 97.5) | (d.pmk >= 97.5),
            "or_65_35": (d.risk_iso >= 96.75) | (d.pmk >= 98.25),
            "movil_30d": d.dec >= um,
            "movil_30d_con_piso": (d.dec >= um) | piso,
        }

    res = {"tag": tag, "protocolo": "11b_protocolo_goal2.md G2/G3", "negativos": int(len(neg)), "victimas": int(neg.uid.nunique()),
           "umbral_movil_cold_start": round(q_train, 2),
           "umbral_movil_rango": [round(min(umbral.values()), 2), round(max(umbral.values()), 2)],
           "variantes": {}}
    grupos = (("FPR_negativos", neg), *pos.groupby("escenario"))
    for nom, d in grupos:
        for var, alto in variantes(d).items():
            res["variantes"].setdefault(var, {})[nom] = round(float(alto.mean()), 4)
    (OUT / ("variantes_dev.json" if tag == "v1" else f"variantes_dev_{tag}.json")).write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])

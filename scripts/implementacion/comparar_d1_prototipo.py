"""Fase 3: la implementacion de D1+D5 (puntuar.py con el default) contra el prototipo (columna D1 de
data/sandbox/20261207/d/alertas_variantes.parquet) en los dias DEV, y D5 contra scores_rev_d5 / rev_vigente.

    python scripts/implementacion/comparar_d1_prototipo.py --tag impl_d1d5
"""
import argparse
import json
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
B = REPO / "data/benchmark/ampliado"
A = ["alto", "critico"]
ap = argparse.ArgumentParser()
ap.add_argument("--tag", default="impl_d1d5")
a = ap.parse_args()
imp = pd.read_parquet(B / f"scores_{a.tag}.parquet")
proto = pd.read_parquet(REPO / "data/sandbox/20261207/d/alertas_variantes.parquet")
vig = pd.read_parquet(B / "scores_rev_vigente.parquet")
d5 = pd.read_parquet(B / "scores_rev_d5.parquet")
m = proto[["uid", "date", "vigente", "D1"]].merge(imp[["uid", "date", "nivel_decay", "nivel_decay_sin_puerta", "hibrido_decay"]],
                                                    on=["uid", "date"], how="outer", indicator=True, validate="1:1")
m["impl"] = m.nivel_decay.isin(A)
m["impl_sin_puerta"] = m.nivel_decay_sin_puerta.isin(A)
s = m.merge(d5[["uid", "date", "hibrido_decay", "nivel_decay"]].rename(columns={"hibrido_decay": "d5_score", "nivel_decay": "d5_nivel"}), on=["uid", "date"])
s = s.merge(vig[["uid", "date", "hibrido_decay", "nivel_decay"]].rename(columns={"hibrido_decay": "vig_score", "nivel_decay": "vig_nivel"}), on=["uid", "date"])
r = {"dias": len(m), "solo_un_lado": int((m._merge != "both").sum()),
     "alertas_prototipo_D1": int(m.D1.sum()), "alertas_impl": int(m.impl.sum()),
     "diferencias_alerta_D1": int((m.D1 != m.impl).sum()),
     "diferencias_alerta_sin_puerta_vs_vigente": int((m.vigente != m.impl_sin_puerta).sum()),
     "max_delta_score_vs_prototipo_d5": float((s.hibrido_decay - s.d5_score).abs().max()),
     "niveles_sin_puerta_distintos_de_d5": int((s.nivel_decay_sin_puerta != s.d5_nivel).sum()),
     "max_delta_score_d5_vs_vigente": float((s.hibrido_decay - s.vig_score).abs().max()),
     "niveles_d5_distintos_del_vigente": int((s.nivel_decay_sin_puerta != s.vig_nivel).sum())}
out = REPO / "reports/implementacion_20261208"
out.mkdir(parents=True, exist_ok=True)
(out / f"comparar_d1_prototipo_{a.tag}.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
print(json.dumps(r, indent=1))
print(m[m.D1 != m.impl][["uid", "date", "vigente", "D1", "impl"]].to_string())

"""B1: arma la clave del vigente para los 403 casos y verifica la reproduccion.

- Control: scores_rev_control_1111 (artefactos del 11/11, novedad al nivel, sin regla de ubicacion) tiene que
  reproducir la columna `alerta` de docs/etiquetado/clave.csv en los 403 casos.
- Reproducibilidad: scores_rev_vigente contra scores_t4c_final_dev (la corrida del default del 16/11).
- Salida: data/sandbox/20261207/clave_vigente.csv con las columnas de la clave (estrato y peso del diseno original;
  alerta, nivel y score del vigente) mas el componente que produce cada alerta.

    python scripts/revision/b1_clave_vigente.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
B = REPO / "data/benchmark/ampliado"
SB = REPO / "data/sandbox/20261207"
ALERTA = ["alto", "critico"]

clave = pd.read_csv(REPO / "docs/etiquetado/clave.csv", dtype={"alerta": str})
clave["alerta"] = clave["alerta"] == "True"
ctl = pd.read_parquet(B / "scores_rev_control_1111.parquet")
vig = pd.read_parquet(B / "scores_rev_vigente.parquet")
t4c = pd.read_parquet(B / "scores_t4c_final_dev.parquet")
for n, d in (("control", ctl), ("vigente", vig), ("t4c", t4c)):
    assert d["dev"].all() and not d["holdout"].any(), n
    print(f"{n}: {len(d)} usuario-dias DEV, alertas {int(d.nivel_decay.isin(ALERTA).sum())} ({d.nivel_decay.isin(ALERTA).mean():.4%})")

k = clave.merge(ctl[["uid", "date", "nivel_decay", "hibrido_decay"]], on=["uid", "date"], how="left", suffixes=("", "_ctl"))
assert k["nivel_decay_ctl"].notna().all()
rep = (k["nivel_decay_ctl"].isin(ALERTA) == k["alerta"])
print(f"control 11/11: alerta reproducida en {int(rep.sum())}/{len(k)} casos; nivel igual en {int((k.nivel_decay_ctl == k.nivel_decay).sum())}; "
      f"max|delta hibrido_decay|={np.abs(k.hibrido_decay_ctl - k.hibrido_decay).max():.2e}")

j = vig.merge(t4c, on=["uid", "date"], suffixes=("", "_t4c"))
print(f"vigente vs t4c_final_dev: {len(j)} filas cruzadas; nivel igual {int((j.nivel_decay == j.nivel_decay_t4c).sum())}; "
      f"max|delta hibrido_decay|={np.abs(j.hibrido_decay - j.hibrido_decay_t4c).max():.2e}")

v = vig.copy()
v["alerta_v"] = v.nivel_decay.isin(ALERTA)
v["nivel_sin_ubicacion"] = v["nivel_decay"].where(v["pais_nuevo"].isna(), None) if "pais_nuevo" in v else v["nivel_decay"]
# componente: ubicacion si la regla fijo el piso; arrastre si el dia no alerta sin decaimiento pero si con el; IF si no
nivel_dia = v["nivel"]  # sin decaimiento (hibrido del dia)
v["componente"] = np.select(
    [~v.alerta_v, v.get("pais_nuevo", pd.Series(index=v.index)).notna(), ~nivel_dia.isin(ALERTA)],
    ["", "ubicacion", "arrastre_decaimiento"], "iso_dia")
cv = clave[["caso_id", "usuario", "uid", "date", "estrato", "peso"]].merge(
    v[["uid", "date", "alerta_v", "nivel_decay", "nivel", "hibrido_decay", "hibrido", "risk_iso", "anom_iso", "componente"]],
    on=["uid", "date"], how="left", validate="1:1").rename(columns={"alerta_v": "alerta"})
assert cv["alerta"].notna().all() and len(cv) == 403
cv["origen"] = cv["componente"]
cv["nivel_decay_sin_novedad"] = cv["nivel_decay"]
cv["novedad_alerta"] = False
cols = ["caso_id", "usuario", "uid", "date", "estrato", "peso", "alerta", "origen", "nivel_decay", "nivel_decay_sin_novedad",
        "hibrido_decay", "risk_iso", "anom_iso", "novedad_alerta", "nivel", "hibrido", "componente"]
cv[cols].to_csv(SB / "clave_vigente.csv", index=False)
print(f"clave_vigente: alertas {int(cv.alerta.sum())} de 403; por componente {cv.loc[cv.alerta, 'componente'].value_counts().to_dict()}")
print("cruce 11/11 vs vigente (alerta):")
print(pd.crosstab(clave.set_index("caso_id").alerta.rename("alerta_1111"), cv.set_index("caso_id").alerta.rename("alerta_vigente")))

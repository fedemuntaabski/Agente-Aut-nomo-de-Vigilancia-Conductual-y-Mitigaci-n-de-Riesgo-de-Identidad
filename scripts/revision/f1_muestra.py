"""F, entrega 1: muestra de 500 usuario-dias de CLUE DEV para la segunda ronda de la analista. No muestra scores: escribe en --out

  casos.csv       caso_id (R001...), usuario enmascarado (misma mascara que la ronda 1), fecha; orden barajado
  mapa_uid.csv    copia de la ronda 1 (lo lee fichas.py)
  clave_f1.csv    bloque, scorers, estrato, peso, alerta y scores del vigente y del 11/11; SELLADA hasta congelar
  clave_f1.sha256

    python scripts/revision/f1_muestra.py --out data/sandbox/20261207/f1
"""
import argparse
import hashlib
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "etiquetado"))
import etiquetas  # noqa: E402


REPO = Path(__file__).resolve().parents[2]
B = REPO / "data/benchmark/ampliado"
R1 = REPO / "data/sandbox/20261111/etiquetado"
SEMILLA, N_POOL, TOPE, TOTAL_NUEVOS, MIN_ESTRATO = 20261207, 150, 12, 460, 25
ALERTA = ["alto", "critico"]

ap = argparse.ArgumentParser()
ap.add_argument("--out", type=Path, required=True)
a = ap.parse_args()
a.out.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(SEMILLA)

vig = pd.read_parquet(B / "scores_rev_vigente.parquet")
ctl = pd.read_parquet(B / "scores_rev_control_1111.parquet")[["uid", "date", "hibrido_decay", "nivel_decay"]]
assert vig["dev"].all() and not vig["holdout"].any() and len(vig) == 6132
clave1 = pd.read_csv(REPO / "docs/etiquetado/clave.csv")
fin1 = etiquetas.finales_r1()
mapa = pd.read_csv(R1 / "mapa_uid.csv")
u2m = dict(zip(mapa.uid, mapa.usuario))

s = vig.merge(ctl, on=["uid", "date"], suffixes=("", "_1111"), validate="1:1")
s["alerta"] = s.nivel_decay.isin(ALERTA)
s["etiquetado_r1"] = [k in set(zip(clave1.uid, clave1.date)) for k in zip(s.uid, s.date)]
u = s[~s.etiquetado_r1].copy()
assert len(u) == 5729

def top(col):
    out, cnt = [], {}
    for i in u.sort_values([col, "uid", "date"], ascending=[False, True, True]).index:
        uid = u.at[i, "uid"]
        if cnt.get(uid, 0) >= TOPE:
            continue
        out.append(i)
        cnt[uid] = cnt.get(uid, 0) + 1
        if len(out) >= N_POOL:
            break
    return out

u["bloque"] = ""
u["scorers"] = ""
u.loc[u.alerta, "bloque"] = "A"
for nombre, col in (("vigente", "hibrido_decay"), ("iso_sin_calibrar", "risk_iso"), ("default_1111", "hibrido_decay_1111")):
    idx = top(col)
    u.loc[idx, "scorers"] = u.loc[idx, "scorers"].str.cat([nombre] * len(idx), sep="|").str.strip("|")
    u.loc[[i for i in idx if u.at[i, "bloque"] == ""], "bloque"] = "B"
u["peso"] = np.where(u.bloque != "", 1.0, np.nan)

# C: estratos nivel del vigente x usuario con/sin alertas del vigente en DEV
con = set(s.loc[s.alerta, "uid"])
resto = u[u.bloque == ""].copy()
resto["estrato"] = resto.uid.isin(con).map({True: "usuario_con_alertas", False: "usuario_sin_alertas"}) + "/" + resto.nivel_decay
n_c = TOTAL_NUEVOS - int((u.bloque != "").sum())
tam = resto.estrato.value_counts().sort_index()
cupo = np.maximum(MIN_ESTRATO, np.floor(tam / tam.sum() * n_c)).astype(int).clip(upper=tam)
while cupo.sum() > n_c:  # ajusta el mas grande hasta cerrar el total
    cupo[cupo.idxmax()] -= 1
while cupo.sum() < n_c:
    cupo[(tam - cupo).idxmax()] += 1
elegidos = []
for e, n in cupo.items():
    g = resto[resto.estrato == e]
    elegidos += list(g.sample(n=int(n), random_state=int(rng.integers(1 << 31))).index)
u.loc[elegidos, "bloque"] = "C"
u.loc[elegidos, "estrato"] = resto.loc[elegidos, "estrato"]
u.loc[elegidos, "peso"] = [tam[resto.at[i, "estrato"]] / cupo[resto.at[i, "estrato"]] for i in elegidos]
nuevos = u[u.bloque != ""].copy()
nuevos["estrato"] = nuevos["estrato"].where(nuevos.bloque == "C", "certeza_" + nuevos.bloque)
assert len(nuevos) == TOTAL_NUEVOS, len(nuevos)

# D: 14 positivos + 26 negativos de la ronda 1
pos = fin1[fin1.veredicto_final == "merece_revision"].caso_id.tolist()
neg = fin1[fin1.veredicto_final == "no_merece"].caso_id
neg = neg.sample(n=26, random_state=int(rng.integers(1 << 31))).tolist()
rep = clave1[clave1.caso_id.isin(pos + neg)][["caso_id", "uid", "date"]].rename(columns={"caso_id": "caso_r1"})
rep = rep.merge(s, on=["uid", "date"], validate="1:1")
rep["bloque"], rep["estrato"], rep["peso"], rep["scorers"] = "D", "repetido_r1", np.nan, ""
assert len(rep) == 40

m = pd.concat([nuevos.assign(caso_r1=""), rep], ignore_index=True)
m = m.sample(frac=1, random_state=int(rng.integers(1 << 31))).reset_index(drop=True)
m["caso_id"] = [f"R{i + 1:03d}" for i in range(len(m))]
m["usuario"] = m.uid.map(u2m)
assert m.usuario.notna().all() and not m.duplicated(["uid", "date"]).any() and len(m) == 500
m["fecha"] = m["date"]
m[["caso_id", "usuario", "fecha"]].to_csv(a.out / "casos.csv", index=False)
shutil.copy(R1 / "mapa_uid.csv", a.out / "mapa_uid.csv")
cols = ["caso_id", "usuario", "uid", "date", "bloque", "scorers", "estrato", "peso", "caso_r1", "alerta", "nivel_decay",
        "nivel", "hibrido_decay", "hibrido", "risk_iso", "anom_iso", "nivel_decay_1111", "hibrido_decay_1111"]
m[cols].to_csv(a.out / "clave_f1.csv", index=False)
h = hashlib.sha256((a.out / "clave_f1.csv").read_bytes()).hexdigest()
(a.out / "clave_f1.sha256").write_text(f"{h}  clave_f1.csv\n", encoding="utf-8")
# Solo conteos de diseno (no hay etiquetas de esta ronda que contaminar)
print("bloques:", m.bloque.value_counts().sort_index().to_dict(), "| usuarios:", m.uid.nunique())
print("estratos C:", cupo.to_dict())
print("pesos C reconstruyen", round(float(m.loc[m.bloque == 'C', 'peso'].sum()), 3), "de", int(tam.sum()))
print("clave_f1 sha256", h)

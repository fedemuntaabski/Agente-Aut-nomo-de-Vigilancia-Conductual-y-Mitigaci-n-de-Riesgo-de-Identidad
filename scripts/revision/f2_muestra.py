"""F, entrega 2: ~100 usuario-dias de CLUE DEV (diseno en docs/revision_modelos_20261207/05_propuestas.md).
Excluye la ronda 1 y la entrega 1. Escribe en --out: casos.csv, mapa_uid.csv, clave_f2.csv (SELLADA) y su sha256.

    python scripts/revision/f2_muestra.py --out data/sandbox/20261207/f2
"""
import argparse
import hashlib
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from linea_base import linea_base  # noqa: E402

B = REPO / "data/benchmark/ampliado"
R1 = REPO / "data/sandbox/20261111/etiquetado"
SEMILLA, N, TOPE, TOTAL = 20261208, 35, 8, 100
ap = argparse.ArgumentParser()
ap.add_argument("--out", type=Path, required=True)
a = ap.parse_args()
a.out.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(SEMILLA)

al = pd.read_parquet(REPO / "data/sandbox/20261207/d/alertas_variantes.parquet")
vig = pd.read_parquet(B / "scores_rev_vigente.parquet")[["uid", "date", "nivel_decay", "hibrido_decay"]]
mapa = pd.read_csv(R1 / "mapa_uid.csv")
clave1 = pd.read_csv(REPO / "docs/etiquetado/clave.csv")
f1 = pd.read_csv(REPO / "data/sandbox/20261207/f1/casos.csv").merge(mapa, on="usuario")
etq = set(zip(clave1.uid, clave1.date)) | set(zip(f1.uid, f1.fecha))
al = al.merge(vig, on=["uid", "date"])
al["libre"] = [k not in etq for k in zip(al.uid, al.date)]
u = al[al.libre].copy()
u["bloque"], u["scorers"] = "", ""
E = u.D1b | u.D3
u.loc[E, "bloque"] = "E"
u.loc[E, "scorers"] = [("alerta_D1b" if x else "") + ("|alerta_D3" if y else "") for x, y in zip(u.loc[E, "D1b"], u.loc[E, "D3"])]
u["scorers"] = u["scorers"].str.strip("|")

lb = linea_base()
r = np.zeros(len(lb))
for c in ("lecturas", "borrados"):
    ok = lb[c] >= 100
    q = (lb[c] / lb[f"{c}_p90"].replace(0, np.nan)).fillna(np.inf)
    r = np.maximum(r, np.where(ok, q, 0))
lb["ratio_d1b"] = np.where(lb.dias_previos >= 5, r, 0)
rank = {"D2": pd.read_parquet(B / "scores_rev_d2.parquet")[["uid", "date", "hibrido_decay"]].rename(columns={"hibrido_decay": "s"}),
        "D3": pd.read_parquet(B / "scores_rev_d3.parquet")[["uid", "date", "hibrido_decay"]].rename(columns={"hibrido_decay": "s"}),
        "D1b_ratio": lb[["uid", "date", "ratio_d1b"]].rename(columns={"ratio_d1b": "s"})}
idx = u.set_index(["uid", "date"]).index
for nombre, p in rank.items():
    p = p[[k in set(idx) for k in zip(p.uid, p.date)]].sort_values(["s", "uid", "date"], ascending=[False, True, True])
    cnt, n = {}, 0
    for uid, d in zip(p.uid, p.date):
        if cnt.get(uid, 0) >= TOPE:
            continue
        m = (u.uid == uid) & (u.date == d)
        u.loc[m, "scorers"] = (u.loc[m, "scorers"] + "|" + nombre).str.strip("|")
        u.loc[m & (u.bloque == ""), "bloque"] = "F"
        cnt[uid] = cnt.get(uid, 0) + 1
        n += 1
        if n >= N:
            break
sel = u[u.bloque != ""].copy()
sel["peso"] = 1.0
falta = TOTAL - len(sel)
if falta > 0:
    resto = u[u.bloque == ""]
    tam = resto.nivel_decay.value_counts()
    cupo = (tam / tam.sum() * falta).round().astype(int)
    cupo[cupo.idxmax()] += falta - cupo.sum()
    g = pd.concat([resto[resto.nivel_decay == e].sample(n=int(k), random_state=int(rng.integers(1 << 31))) for e, k in cupo.items() if k > 0])
    g["bloque"], g["peso"] = "G", g.nivel_decay.map(lambda e: tam[e] / cupo[e])
    sel = pd.concat([sel, g])
sel = sel.sample(frac=1, random_state=int(rng.integers(1 << 31))).reset_index(drop=True)
sel["caso_id"] = [f"S{i + 1:03d}" for i in range(len(sel))]
sel["usuario"] = sel.uid.map(dict(zip(mapa.uid, mapa.usuario)))
assert sel.usuario.notna().all() and not sel.duplicated(["uid", "date"]).any()
assert not any(k in etq for k in zip(sel.uid, sel.date))
sel["fecha"] = sel["date"]
sel[["caso_id", "usuario", "fecha"]].to_csv(a.out / "casos.csv", index=False)
shutil.copy(R1 / "mapa_uid.csv", a.out / "mapa_uid.csv")
cols = ["caso_id", "usuario", "uid", "date", "bloque", "scorers", "peso", "vigente", "D1", "D1b", "D2", "D3", "D4", "D5",
        "nivel_decay", "hibrido_decay"]
sel[cols].to_csv(a.out / "clave_f2.csv", index=False)
h = hashlib.sha256((a.out / "clave_f2.csv").read_bytes()).hexdigest()
(a.out / "clave_f2.sha256").write_text(f"{h}  clave_f2.csv\n", encoding="utf-8")
print("bloques:", sel.bloque.value_counts().sort_index().to_dict(), "| casos:", len(sel), "| usuarios:", sel.uid.nunique())
print("clave_f2 sha256", h)

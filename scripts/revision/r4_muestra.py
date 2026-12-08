"""Ronda 4 para la analista: 1.000 dias-usuario de DEV sin etiquetar (ni R1, ni R2, ni R3; HOLDOUT sin usar), en 10 entregas
de 100 con la misma composicion de estratos, para que una entrega terminada sea valida aunque no se hagan todas.

Estratos (sobre los 4.942 dias sin etiqueta, todos en nivel bajo o medio):
  M: todos los dias en nivel medio (censo, peso 1).
  T: los N_T dias en nivel bajo con risk_iso mas alto (censo de la cola, peso 1): risk_iso es lo que mejor ordena
     (ROC-AUC 0,856 con R1+R2+R3), asi la ronda busca positivos donde es mas probable encontrarlos.
  R: aleatorio en el resto de los dias bajo, estratificado por region (A: usuario con algun link publico; B: sin),
     con peso = tamano / cupo, para que el recall ponderado siga siendo estimable.
No muestra scores. Escribe en --out: casos.csv (V0001...), mapa_uid.csv, clave_r4.csv (SELLADA) y clave_r4.sha256, y
bloques/bNN/casos.csv para el empaquetado por entrega.

    python scripts/revision/r4_muestra.py --out data/sandbox/20261208/r4
"""
import argparse
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h_muestra as h  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SEMILLA, N_TOTAL, N_T, N_BLOQUES, MIN_REGION = 20261208, 1000, 300, 10, 100


def etiquetados():
    k3 = pd.read_csv(REPO / "data/sandbox/20261209/h/analista/clave_h.csv")
    return h.etiquetados() | set(zip(k3.uid, k3.date))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rng = np.random.default_rng(SEMILLA)
    sem = lambda: int(rng.integers(1 << 31))  # noqa: E731
    s = h.universo()
    etq = etiquetados()
    u = s[[k not in etq for k in zip(s.uid, s.date)]].copy()
    assert len(u) == 4942 and set(u.nivel_decay) <= {"bajo", "medio"}, (len(u), set(u.nivel_decay))

    m = u[u.nivel_decay == "medio"].assign(estrato="M", peso=1.0)
    bajo = u[u.nivel_decay == "bajo"].sort_values(["risk_iso", "uid", "date"], ascending=[False, True, True])
    t = bajo.head(N_T).assign(estrato="T", peso=1.0)
    resto = bajo.iloc[N_T:]
    n_r = N_TOTAL - len(m) - len(t)
    tam = resto.region.value_counts().sort_index()
    cupo = np.maximum(MIN_REGION, np.floor(tam / tam.sum() * n_r)).astype(int).clip(upper=tam)
    while cupo.sum() > n_r:
        cupo[cupo.idxmax()] -= 1
    while cupo.sum() < n_r:
        cupo[(tam - cupo).idxmax()] += 1
    r = pd.concat([resto[resto.region == g].sample(n=int(n), random_state=sem()) for g, n in cupo.items()])
    r = r.assign(estrato="R/" + r.region)
    r["peso"] = r.region.map(tam / cupo)

    # Entregas: dentro de cada estrato se baraja y se reparte por turnos, asi cada entrega tiene la misma composicion.
    partes = []
    for _, g in pd.concat([m, t, r]).groupby("estrato", sort=True):
        g = g.sample(frac=1, random_state=sem()).reset_index(drop=True)
        partes.append(g.assign(entrega=[i % N_BLOQUES + 1 for i in range(len(g))]))
    v = pd.concat(partes)
    v = pd.concat([b.sample(frac=1, random_state=sem()) for _, b in v.groupby("entrega", sort=True)]).reset_index(drop=True)
    v["caso_id"] = [f"V{i + 1:04d}" for i in range(len(v))]
    mapa = pd.read_csv(h.R1 / "mapa_uid.csv")
    v["usuario"] = v.uid.map(dict(zip(mapa.uid, mapa.usuario)))
    v["fecha"] = v["date"]
    assert len(v) == N_TOTAL and v.usuario.notna().all() and not v.duplicated(["uid", "date"]).any()
    assert not any(k in etq for k in zip(v.uid, v.date)), "la ronda 4 repite dias ya etiquetados"
    assert not v.holdout.any()

    d = a.out
    d.mkdir(parents=True, exist_ok=True)
    v[["caso_id", "usuario", "fecha"]].to_csv(d / "casos.csv", index=False)
    shutil.copy(h.R1 / "mapa_uid.csv", d / "mapa_uid.csv")
    cols = ["caso_id", "entrega", "uid", "date", "estrato", "peso", "region", "nivel_decay", "hibrido_decay", "risk_iso",
            "publico", "usuario"]
    sha = h.sellar(v[cols], d, "clave_r4")
    for b, g in v.groupby("entrega"):
        db = d / "bloques" / f"b{b:02d}"
        db.mkdir(parents=True, exist_ok=True)
        g[["caso_id", "usuario", "fecha"]].to_csv(db / "casos.csv", index=False)
    comp = v.groupby(["entrega", "estrato"]).size().unstack(fill_value=0)
    print("estratos:", v.estrato.value_counts().sort_index().to_dict(), "| usuarios:", v.uid.nunique())
    print("cupos R:", cupo.to_dict(), "| pesos R reconstruyen", round(float(r.peso.sum()), 3), "de", int(tam.sum()))
    print("umbral risk_iso de T:", round(float(t.risk_iso.min()), 2))
    print(comp.to_string())
    print("clave_r4 sha256", sha)


if __name__ == "__main__":
    main()

"""Ronda 5 para la analista: censo de los dias-usuario con operaciones de identidad o permisos
(preregistro: docs/evaluacion_comparticion_20261209/16_censo_identidad.md).

Poblacion: dias UTC de los 63 usuarios DEV (sin HOLDOUT), de cualquier fecha, sin etiquetar en R1-R4, con al menos un
evento de TIPOS. Censo con peso 1 (si pasara de TOPE: todos los de identidad y un aleatorio de permission_changed).
No muestra scores. Escribe en --out: casos.csv (I001...), mapa_uid.csv, eventos_dev.parquet (copia, para fichas.py),
clave_r5.csv (SELLADA) y clave_r5.sha256.

    python scripts/revision/r5_muestra.py --out data/sandbox/20261209/r5
"""
import argparse
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h_muestra as h  # noqa: E402
import r4_muestra  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SEMILLA, TOPE = 20261209, 150
IDENTIDAD = ["email_changed", "user_deleted", "user_added_to_group", "user_removed_from_group"]
TIPOS = IDENTIDAD + ["permission_changed"]
CORTE = "2021-08-02"


def etiquetados_r1_r4():
    k4 = pd.read_csv(REPO / "data/sandbox/20261208/r4/clave_r4.csv")
    return r4_muestra.etiquetados() | set(zip(k4.uid, k4.date))


def poblacion():
    ev = pd.read_parquet(h.R1 / "eventos_dev.parquet", columns=["uid", "time", "type"])
    ev["date"] = ev["time"].dt.strftime("%Y-%m-%d")
    ops = ev[ev.type.isin(TIPOS)]
    p = ops.groupby(["uid", "date"]).type.agg(lambda t: ",".join(sorted(set(t)))).rename("tipos").reset_index()
    p["identidad"] = p.tipos.str.split(",").map(lambda t: bool(set(t) & set(IDENTIDAD)))
    etq = etiquetados_r1_r4()
    p["etiquetado"] = [k in etq for k in zip(p.uid, p.date)]
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rng = np.random.default_rng(SEMILLA)
    p = poblacion()
    mapa = pd.read_csv(h.R1 / "mapa_uid.csv")
    assert set(p.uid) <= set(mapa.uid), "usuarios fuera de DEV"
    print("dias con TIPOS:", len(p), "| ya etiquetados R1-R4:", int(p.etiquetado.sum()),
          p.loc[p.etiquetado, ["date", "tipos"]].to_dict("records"))
    u = p[~p.etiquetado].copy()
    if len(u) > TOPE:
        ident, perm = u[u.identidad], u[~u.identidad]
        cupo = TOPE - len(ident)
        elegidos = perm.sample(n=cupo, random_state=int(rng.integers(1 << 31)))
        u = pd.concat([ident.assign(peso=1.0), elegidos.assign(peso=len(perm) / cupo)])
    else:
        u["peso"] = 1.0
    s = h.universo()[["uid", "date", "nivel_decay", "hibrido_decay", "risk_iso"]]
    u = u.merge(s, on=["uid", "date"], how="left")
    u["periodo"] = np.where(u.date > CORTE, "post_corte", "pre_corte")
    u["en_universo"] = u.nivel_decay.notna()
    u = u.sample(frac=1, random_state=int(rng.integers(1 << 31))).reset_index(drop=True)
    u["caso_id"] = [f"I{i + 1:03d}" for i in range(len(u))]
    u["usuario"] = u.uid.map(dict(zip(mapa.uid, mapa.usuario)))
    u["fecha"] = u["date"]
    assert u.usuario.notna().all() and not u.duplicated(["uid", "date"]).any()

    d = a.out
    d.mkdir(parents=True, exist_ok=True)
    u[["caso_id", "usuario", "fecha"]].to_csv(d / "casos.csv", index=False)
    shutil.copy(h.R1 / "mapa_uid.csv", d / "mapa_uid.csv")
    if not (d / "eventos_dev.parquet").exists():
        shutil.copy(h.R1 / "eventos_dev.parquet", d / "eventos_dev.parquet")
    cols = ["caso_id", "uid", "date", "usuario", "tipos", "identidad", "periodo", "en_universo", "peso",
            "nivel_decay", "hibrido_decay", "risk_iso"]
    sha = h.sellar(u[cols], d, "clave_r5")
    print("casos:", len(u), "| identidad:", int(u.identidad.sum()), "| permission_changed solo:", int((~u.identidad).sum()),
          "| periodo:", u.periodo.value_counts().to_dict(), "| en universo puntuado:", int(u.en_universo.sum()),
          "| usuarios:", u.uid.nunique())
    print("clave_r5 sha256", sha)


if __name__ == "__main__":
    main()

"""Muestra ciega de usuario-dias de CLUE DEV para etiquetar (docs/revision_modelos_20261028/76_, 11j_).

Solo lectura sobre los scores del default vigente. Escribe en --out:
  casos.csv     lo unico que ve quien etiqueta: caso_id, usuario enmascarado, fecha
  mapa_uid.csv  usuario enmascarado -> uid real (lo lee fichas.py; quien etiqueta no lo abre)
  clave.csv     estrato, peso, alerta, origen y score de cada caso. No se abre hasta congelar etiquetas
  clave.sha256  para probar que la clave no cambio entre el muestreo y el cruce
  piloto.csv    con --piloto N: dias previos al corte, fuera del universo evaluado

    python scripts/etiquetado/muestra.py --out data/sandbox/20261111/etiquetado --piloto 20
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
SCORES = RAIZ / "data/benchmark/ampliado/scores_g9_iso.parquet"  # default vigente: ISO + novedad (73_)
ALERTA = ["alto", "critico"]
N_POR_ESTRATO = 60
PROHIBIDAS = {"nivel", "nivel_decay", "hibrido", "hibrido_decay", "risk_iso", "anom_iso", "novedad_alerta",
              "estrato", "peso", "alerta", "origen", "uid"}


def muestrear(s: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    s = s.copy()
    s["alerta"] = s["nivel_decay"].isin(ALERTA)
    s["origen"] = np.where(~s["alerta"], "", np.where(s["nivel_decay_sin_novedad"].isin(ALERTA), "iso", "novedad"))
    con_alerta = set(s.loc[s["alerta"], "uid"])
    grupo = s["uid"].isin(con_alerta).map({True: "usuario_con_alertas", False: "usuario_sin_alertas"})
    s["estrato"] = (grupo + "/" + s["nivel_decay"].astype(str)).where(~s["alerta"], "alerta")
    no = s[~s["alerta"]]
    tam = no.groupby("estrato").size()
    cupo = {e: min(N_POR_ESTRATO, n) for e, n in tam.items()}
    falta = N_POR_ESTRATO * len(tam) - sum(cupo.values())
    while falta > 0:  # un estrato corto reparte su resto entre los que tienen de donde sacar
        libres = [e for e in cupo if cupo[e] < tam[e]]
        if not libres:
            break
        for e in libres:
            if falta > 0:
                cupo[e] += 1
                falta -= 1
    elegidos = [s[s["alerta"]]] + [g.sample(n=cupo[e], random_state=int(rng.integers(1 << 31)))
                                  for e, g in no.groupby("estrato")]
    m = pd.concat(elegidos)
    m["peso"] = np.where(m["alerta"], 1.0, m["estrato"].map(lambda e: tam.get(e, 1) / cupo.get(e, 1)))
    return m


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=20261111)
    ap.add_argument("--piloto", type=int, default=0)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    assert not (a.out / "clave.csv").exists(), "ya hay una clave: no se vuelve a muestrear"
    rng = np.random.default_rng(a.seed)

    s = pd.read_parquet(SCORES)
    s = s[s["dev"]]
    n_alerta = int(s["nivel_decay"].isin(ALERTA).sum())
    assert len(s) == 6132 and n_alerta == 163 and round(n_alerta / len(s), 4) == 0.0266, (len(s), n_alerta)

    m = muestrear(s, rng)
    assert m["alerta"].sum() == n_alerta and not m.duplicated(["uid", "date"]).any()
    assert abs(m.loc[~m["alerta"], "peso"].sum() - (len(s) - n_alerta)) < 1e-6  # los pesos reconstruyen los 5.969

    uids = sorted(s["uid"].unique())
    mapa = pd.DataFrame({"usuario": [f"U{i + 1:02d}" for i in range(len(uids))], "uid": rng.permutation(uids)})
    m = m.sample(frac=1, random_state=int(rng.integers(1 << 31))).reset_index(drop=True)
    m.insert(0, "caso_id", [f"C{i + 1:03d}" for i in range(len(m))])
    m = m.merge(mapa, on="uid")
    m = m.sort_values("caso_id")

    casos = m[["caso_id", "usuario", "date"]].rename(columns={"date": "fecha"})
    assert not PROHIBIDAS & set(casos.columns)
    casos.to_csv(a.out / "casos.csv", index=False)
    mapa.to_csv(a.out / "mapa_uid.csv", index=False)
    clave = m[["caso_id", "usuario", "uid", "date", "estrato", "peso", "alerta", "origen", "nivel_decay",
               "nivel_decay_sin_novedad", "hibrido_decay", "risk_iso", "anom_iso", "novedad_alerta"]]
    clave.to_csv(a.out / "clave.csv", index=False)
    sha = hashlib.sha256((a.out / "clave.csv").read_bytes()).hexdigest()
    (a.out / "clave.sha256").write_text(sha + "\n")
    # A proposito no se imprime nada por estrato: el tamano de cada uno queda en la clave.
    print(f"casos: {len(casos)} de {casos['usuario'].nunique()} usuarios; clave sha256 {sha}")

    if a.piloto:
        import duckdb  # dias previos al corte: fuera del universo evaluado, no dicen nada de las alertas
        ev = duckdb.connect().execute(
            """select uid, cast(time as date) fecha, count(*) n,
                      count(*) filter (where type not like 'file_%' and type not like 'log%'
                                       and type not in ('user_data_viewed','admin_settings_changed')) sensibles
               from read_parquet(?, union_by_name=true)
               where uid in (select unnest(?)) and time >= '2020-08-01' and time < '2021-08-02'
               group by 1, 2""",
            [(RAIZ / "data/processed/clean_valid_*.parquet").as_posix(), uids]).df()
        azar = ev.sample(n=a.piloto // 2, random_state=a.seed)
        resto = ev.drop(azar.index)
        cargados = pd.concat([resto.nlargest(a.piloto, "sensibles"), resto.nlargest(a.piloto, "n")]).drop_duplicates()
        p = pd.concat([azar, cargados.sample(n=a.piloto - len(azar), random_state=a.seed)]).merge(mapa, on="uid")
        p = p.sample(frac=1, random_state=a.seed).reset_index(drop=True)
        p.insert(0, "caso_id", [f"P{i + 1:02d}" for i in range(len(p))])
        p["fecha"] = p["fecha"].astype(str).str[:10]
        p[["caso_id", "usuario", "fecha"]].to_csv(a.out / "piloto.csv", index=False)
        print(f"piloto: {len(p)} dias previos al corte")


if __name__ == "__main__":
    main()

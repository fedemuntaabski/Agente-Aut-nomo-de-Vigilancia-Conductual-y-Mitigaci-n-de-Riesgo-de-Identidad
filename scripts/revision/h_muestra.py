"""H: muestra de la tercera ronda de la analista (diseno en docs/evaluacion_comparticion_20261209/01_diseno.md).
No muestra scores. Escribe en --out/analista: casos.csv (T001...), mapa_uid.csv, clave_h.csv (SELLADA) y clave_h.sha256.

    python scripts/revision/h_muestra.py --out data/sandbox/20261209/h
"""
import argparse
import hashlib
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
SB = REPO / "data/sandbox"
R1 = SB / "20261111/etiquetado"
SEMILLA, N_H2, MIN_ESTRATO = 20261209, 150, 25
PUBLICO = ["shared_link", "public_share_update_permission", "public_share_password_changed", "public_share_expiration_date_changed"]
ALERTA = ["alto", "critico"]


def dias_publico():
    ev = pd.read_parquet(R1 / "eventos_dev.parquet", columns=["uid", "time", "type"])
    ev = ev[ev.type.isin(PUBLICO)]
    ev["date"] = ev["time"].dt.strftime("%Y-%m-%d")
    return ev.groupby(["uid", "date"]).size().rename("publico").reset_index()


def etiquetados():
    ks = [pd.read_csv(REPO / "docs/etiquetado/clave.csv"), pd.read_csv(SB / "20261207/f1/clave_f1.csv"),
          pd.read_csv(SB / "20261207/f2/clave_f2.csv")]
    return set().union(*(set(zip(k.uid, k.date)) for k in ks))


def universo():
    s = pd.read_parquet(REPO / "data/benchmark/ampliado/scores_impl_3d.parquet")
    assert s["dev"].all() and not s["holdout"].any() and len(s) == 6132
    s = s.merge(dias_publico(), on=["uid", "date"], how="left").fillna({"publico": 0})
    s["alerta"] = s.nivel_decay.isin(ALERTA)
    etq = etiquetados()
    s["etiquetado"] = [k in etq for k in zip(s.uid, s.date)]
    con_pub = set(s.loc[s.publico > 0, "uid"])
    s["usuario_con_publico"] = s.uid.isin(con_pub)
    s["region"] = np.select([s.etiquetado, s.publico > 0, s.alerta, s.usuario_con_publico], ["etiquetado", "censo", "alerta", "A"], "B")
    return s


def sellar(df, d, nombre):
    p = d / f"{nombre}.csv"
    df.to_csv(p, index=False, lineterminator="\n")
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    (d / f"{nombre}.sha256").write_text(f"{h}  {nombre}.csv\n", encoding="utf-8")
    return h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rng = np.random.default_rng(SEMILLA)
    mapa = pd.read_csv(R1 / "mapa_uid.csv")
    u2m = dict(zip(mapa.uid, mapa.usuario))
    s = universo()
    assert not (s.region == "alerta").any(), "hay alertas sin etiqueta fuera del censo: revisar el diseno"

    # Analista: H1 censo + H2 aleatorio estratificado en la region A
    h1 = s[s.region == "censo"].assign(bloque="H1", estrato="censo", peso=1.0)
    assert len(h1) == 77, len(h1)
    ra = s[s.region == "A"]
    tam = ra.nivel_decay.value_counts().sort_index()
    cupo = np.maximum(MIN_ESTRATO, np.floor(tam / tam.sum() * N_H2)).astype(int).clip(upper=tam)
    while cupo.sum() > N_H2:
        cupo[cupo.idxmax()] -= 1
    while cupo.sum() < N_H2:
        cupo[(tam - cupo).idxmax()] += 1
    h2 = pd.concat([ra[ra.nivel_decay == e].sample(n=int(n), random_state=int(rng.integers(1 << 31))) for e, n in cupo.items()])
    h2 = h2.assign(bloque="H2", estrato="A/" + h2.nivel_decay)
    h2["peso"] = h2.nivel_decay.map(tam / cupo)
    v = pd.concat([h1, h2]).sample(frac=1, random_state=int(rng.integers(1 << 31))).reset_index(drop=True)
    v["caso_id"] = [f"T{i + 1:03d}" for i in range(len(v))]


    cols = ["caso_id", "uid", "date", "bloque", "estrato", "peso", "alerta", "nivel_decay", "hibrido_decay", "risk_iso",
            "exposicion", "publico", "pais_nuevo", "usuario"]
    d = a.out / "analista"
    d.mkdir(parents=True, exist_ok=True)
    v["usuario"] = v.uid.map(u2m)
    v["fecha"] = v["date"]
    assert v.usuario.notna().all() and not v.duplicated(["uid", "date"]).any()
    v[["caso_id", "usuario", "fecha"]].to_csv(d / "casos.csv", index=False)
    shutil.copy(R1 / "mapa_uid.csv", d / "mapa_uid.csv")
    h = sellar(v[cols], d, "clave_h")
    etq = etiquetados()
    assert not any(k in etq for k in zip(v.uid, v.date)), "la ronda 3 repite dias ya etiquetados"
    print("analista:", v.bloque.value_counts().sort_index().to_dict(), "| estratos H2:", cupo.to_dict(), "| usuarios:", v.uid.nunique())
    print("pesos H2 reconstruyen", round(float(h2.peso.sum()), 3), "de", int(tam.sum()))
    print("clave_h sha256", h)


if __name__ == "__main__":
    main()

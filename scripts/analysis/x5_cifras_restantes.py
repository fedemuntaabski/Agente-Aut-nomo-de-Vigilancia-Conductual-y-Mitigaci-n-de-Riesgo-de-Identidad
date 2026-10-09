"""E75 / X5: cifras restantes del documento formal con el juego de modelos vigente
(corrida del 02/09 + referencias del 06/10). Informe: docs/e75/x5_cifras_restantes.md.

Solo lectura salvo la figura (docs/e75/figuras/curva_umbral_vigente.{pdf,png}).
No reentrena ni ejecuta notebooks; carga el .keras solo para count_params().
    1. Validacion por escenarios (10.6) desde reports/validacion_escenarios/, que dejan
       validacion_escenarios.py (--n-uids 15 --seed 42) y curva_umbral.py.
    2. Figura de la curva con curva_umbral.grafico (mismo estilo).
    3. Tamanos de entrenamiento desde los artefactos del 02/09 (data/feature/, scripts/models/).
    4. Eventos de entrada: lineas de clue.json y clue_combinado.json, y que son las extra.

    .venv/Scripts/python scripts/analysis/x5_cifras_restantes.py [--sin-conteo-json]
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import pickle
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "scripts" / "analysis"), str(REPO / "scripts"), str(REPO / "api")]

import tensorflow as tf  # noqa: E402  (antes que pandas en Windows)
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from app.scoring.features import ISOFOREST_FEATURE_COLS, LSTM_SEQUENCE_FEATURES  # noqa: E402
from curva_umbral import ESC, grafico  # noqa: E402
from export_clue_combinado import motivo_exclusion  # noqa: E402

VAL = REPO / "reports" / "validacion_escenarios"
FIG = REPO / "docs" / "e75" / "figuras" / "curva_umbral_vigente"


def validacion() -> None:
    r = pd.read_csv(VAL / "resultados.csv")
    c = pd.read_csv(VAL / "curva_umbral.csv")
    dn = pd.read_csv(VAL / "dias_normales.csv")
    print("== 1. validacion por escenarios ==")
    print(f"casos={len(r)} uids={r.uid.nunique()}")
    r["suba"] = r.score_max - r.score_previo
    g = r.groupby("escenario")
    t = pd.DataFrame({"mediana_suba": g.suba.median(),
                      "dif_medianas": g.score_max.median() - g.score_previo.median(),
                      "mediana_previo": g.score_previo.median(), "mediana_max": g.score_max.median()})
    print(t.round(2).to_string())
    print("(a) suba mediana: %.1f a %.1f; (b) maximo mediano: %.1f a %.1f"
          % (t.mediana_suba.min(), t.mediana_suba.max(), t.mediana_max.min(), t.mediana_max.max()))
    print("(c) modelo_explicador:", r.modelo_explicador.value_counts().to_dict())
    feats = r.top_features.dropna().str.split("; ").explode().str.replace(r"\(.*\)$", "", regex=True)
    print("    variables usadas:", feats.value_counts().to_dict())
    print("    de IsoForest:", feats.isin(ISOFOREST_FEATURE_COLS).sum(), "de LSTM:", feats.isin(LSTM_SEQUENCE_FEATURES).sum(),
          "otras:", (~feats.isin(ISOFOREST_FEATURE_COLS + LSTM_SEQUENCE_FEATURES)).sum())
    sin = r[r.modelo_explicador == "sin_explicacion"]
    print(f"(d) sin explicacion: {len(sin)}/{len(r)}", sin.escenario.value_counts().to_dict())
    f40 = c[c.umbral == 40].iloc[0]
    print("(e) t=40 previo ya >= t (%):", {e: f40[f"{e}_previo_ya_pct"] for e in ESC},
          f"= {round(f40[f'{ESC[0]}_previo_ya_pct'] * 15 / 100)}/15")
    print(f"(f) dias sin inyeccion: {len(dn)}; critico: {(dn.nivel == 'critico').sum()}; "
          f">= alto: {dn.nivel.isin(['alto', 'critico']).sum()}")
    a = r[(r.score_max >= 70) & (r.score_previo < 70)]
    assert a.index.equals(r[r.atribuible_alto].index), "atribuible por score != por nivel"
    alias = {u: f"U{i + 1}" for i, u in enumerate(dict.fromkeys(a.uid))}
    print("(g) atribuibles t=70 (score y nivel coinciden):")
    for x in a.itertuples():
        print(f"    {alias[x.uid]} | {x.escenario} | cobertura={x.cobertura} | previo={x.score_previo:.1f} ({x.nivel_previo})"
              f" -> max={x.score_max:.1f} ({x.nivel_max}) | piso={x.regla_piso} | {x.top_features}")


def figura() -> None:
    FIG.parent.mkdir(parents=True, exist_ok=True)
    grafico(pd.read_csv(VAL / "curva_umbral.csv"), FIG)
    print(f"\n== 2. figura: {FIG.with_suffix('.pdf').relative_to(REPO)} y .png ==")


def entrenamiento() -> None:
    print("\n== 3. entrenamiento (artefactos del 02/09) ==")
    df = pd.read_parquet(REPO / "data/feature/isoforest_features.parquet", columns=["uid", "date"])
    corte = df["date"].sort_values().reset_index(drop=True).quantile(0.8)  # mismo corte que Fase4 celda 2
    tr = int((df["date"] <= corte).sum())
    test = len(pd.read_parquet(REPO / "scripts/models/isoforest_test_results.parquet", columns=["uid"]))
    full = len(pd.read_parquet(REPO / "data/processed/score_hibrido/isoforest_risk_full.parquet", columns=["uid"]))
    print(f"(a) iso features={len(df)} corte={corte} train={tr} test={len(df) - tr} "
          f"(test_results={test}, risk_full={full}, uids={df.uid.nunique()})")

    uidmap = np.array(pickle.load(open(REPO / "data/feature/sequence_uid_map.pkl", "rb")))
    split = pickle.load(open(REPO / "scripts/models/lstm_split_users.pkl", "rb"))
    via_pkl = {k: int(np.isin(uidmap, list(v)).sum()) for k, v in split.items()}
    via_parquet = pd.read_parquet(REPO / "data/processed/score_hibrido/lstm_risk_full.parquet",
                                  columns=["split"])["split"].value_counts().to_dict()
    print(f"(b) secuencias={len(uidmap)} usuarios={ {k: len(v) for k, v in split.items()} }")
    print(f"    via lstm_split_users.pkl: {via_pkl}")
    print(f"    via lstm_risk_full.split: {via_parquet}")

    m = tf.keras.models.load_model(REPO / "scripts/models/lstm_autoencoder.keras", compile=False)
    print(f"(c) parametros={m.count_params()} (entrenables={sum(int(np.prod(w.shape)) for w in m.trainable_weights)})")


def contar_lineas(p: Path) -> int:
    n = 0
    with open(p, "rb") as f:
        while b := f.read(64 * 1024 * 1024):
            n += b.count(b"\n")
    return n


def eventos(contar: bool) -> None:
    print("\n== 4. eventos de entrada ==")
    clue, comb = REPO / "data/clue.json", REPO / "data/clue_combinado.json"
    if contar:
        n_clue, n_comb = contar_lineas(clue), contar_lineas(comb)
        print(f"lineas clue.json={n_clue} clue_combinado.json={n_comb} extra={n_comb - n_clue}")
        extra = n_comb - n_clue
    else:
        extra = 92
    with open(comb, "rb") as f:  # ultimas `extra` lineas
        f.seek(-min(comb.stat().st_size, 2_000_000), 2)
        cola = f.read().splitlines()[-extra:]
    pay = [json.loads(x) for x in cola]
    mot = collections.Counter((p["uid"], motivo_exclusion(p) or "entraria hoy") for p in pay)
    for (u, mo), n in sorted(mot.items(), key=lambda kv: -kv[1]):
        print(f"    {n:3d}  {u}  -> {mo}")
    uids_extra = {p["uid"] for p in pay}
    n_clean = n_extra = 0
    for f in sorted(glob.glob(str(REPO / "data/processed/clean_valid_*.parquet"))):
        u = pd.read_parquet(f, columns=["uid"])["uid"]
        n_clean += len(u)
        n_extra += int(u.isin(uids_extra - {"digital-harlequin-possum-procuratorfiscal",
                                            "big-maroon-lynx-radiocontroller"}).sum())
    print(f"clean_valid eventos={n_clean}; filas de uids extra no-CLUE en clean_valid={n_extra}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sin-conteo-json", action="store_true", help="no contar lineas de los JSON de 14 GB")
    a = ap.parse_args()
    validacion()
    figura()
    entrenamiento()
    eventos(not a.sin_conteo_json)

"""R3 (ablacion de pais) y R5 (zona horaria) del quinto /goal, 11e_protocolo_goal5.md: el ISO vigente, sin reentrenar, con
variables cambiadas, en dias reales post-corte de CLUE DEV, por el camino de produccion local (risk_markov fijo).

- sin_pais: n_distinct_countries = mediana de train antes del scaler.
- viena: avg_hour y off_hours_ratio en hora de Viena (el dia sigue siendo UTC).

    python scripts/analysis/iso_variantes_clue.py selftest
    python scripts/analysis/iso_variantes_clue.py SCORES_MARKOV SALIDA.json
"""
import glob
import json
import pickle
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import _score_common as sc  # noqa: E402

COLS = ["n_events", "n_distinct_types", "n_distinct_countries", "n_file_events", "n_login_events", "avg_hour",
        "off_hours_ratio", "type_entropy"]
ALTOS = ("alto", "critico")


def nivel_prod(df, X, modelos, cfg, nudos):
    """Como puntuar.hibrido_markov + decay + niveles, con el ISO recalculado sobre X."""
    iso, scaler, ref = modelos
    x = scaler.transform(X)
    raw, anom = iso.decision_function(x), iso.predict(x) == -1
    risk = sc.to_risk_percentile(raw, ref, False)
    con = df["risk_markov"].notna().to_numpy()
    h = np.where(con, sc.markov_calibrar(np.maximum(risk, df["risk_markov"].fillna(0).to_numpy()), nudos), risk)
    d = df[["uid", "date"]].assign(h=h, an=anom, am=df["anom_lstm"].to_numpy())
    umbrales = {k: tuple(v) for k, v in cfg["umbrales"].items()}
    piso = cfg["regla_piso"]["nivel_minimo"]
    nivel = pd.Series(index=d.index, dtype=object)
    for _, g in d.groupby("uid", sort=False):
        dec = sc.apply_temporal_decay(list(g["date"]), list(g["h"]), cfg["vida_media_dias"])
        nivel[g.index] = [sc.assign_nivel_con_piso(s, a, m, umbrales, piso) for s, a, m in zip(dec, g["an"], g["am"])]
    return nivel.to_numpy(), anom


def horas_viena(usuarios, corte):
    """(uid, date UTC) -> avg_hour y off_hours_ratio en hora de Viena."""
    fs = sorted(glob.glob(str(REPO / "data/processed/clean_valid_*.parquet"))) + \
        sorted(glob.glob(str(REPO / "data/processed/clean_low_activity_*.parquet")))
    ev = pd.concat([pd.read_parquet(f, columns=["uid", "time", "id"], filters=[("uid", "in", usuarios)]) for f in fs], ignore_index=True)
    ev = ev.drop_duplicates("id")
    ev = ev[ev["time"].dt.date.astype(str) >= corte]
    h = ev["time"].dt.tz_convert(sc.TZ_DATOS).dt.hour
    t = pd.DataFrame({"uid": ev["uid"].to_numpy(), "date": ev["time"].dt.date.astype(str).to_numpy(), "h": h.to_numpy()})
    t["off"] = (t.h < 7) | (t.h > 20)
    return t.groupby(["uid", "date"]).agg(avg_v=("h", "mean"), off_v=("off", "mean"), n_v=("h", "size")).reset_index()


def comparar(df, base, nv, anom0, anom):
    a0, a1 = np.isin(base, ALTOS), np.isin(nv, ALTOS)
    sem = pd.to_datetime(df["date"]).dt.to_period("W").to_numpy()
    return {"fpr": round(float(a1.mean()), 4), "alertas": int(a1.sum()), "p90_semanal": round(float(pd.Series(a1).groupby(sem).mean().quantile(.9)), 4),
            "dias_cambian_nivel": int((base != nv).sum()), "pct_dias_cambian_nivel": round(float((base != nv).mean()), 4),
            "solo_base": int((a0 & ~a1).sum()), "solo_variante": int((~a0 & a1).sum()),
            "critico": round(float((nv == "critico").mean()), 4), "anom_iso": round(float(anom.mean()), 4), "anom_iso_base": round(float(anom0.mean()), 4)}


def main(p_mk, salida):
    cfg = json.loads((REPO / "models/score_hibrido/config_score_hibrido.json").read_text(encoding="utf-8"))
    nudos = json.loads((REPO / "models/score_hibrido/markov_reference.json").read_text(encoding="utf-8"))["nudos"]
    with open(REPO / "data/feature/scaler_isoforest.pkl", "rb") as f:
        scaler = pickle.load(f)
    with open(REPO / "models/score_hibrido/iso_train_reference.pkl", "rb") as f:
        ref = pickle.load(f)
    modelos = (joblib.load(REPO / "scripts/models/isolation_forest.joblib"), scaler, ref)
    df = pd.read_parquet(p_mk).sort_values(["uid", "date"]).reset_index(drop=True)
    full = pd.read_parquet(REPO / "data/processed/score_hibrido/isoforest_risk_full.parquet", columns=["date", "n_distinct_countries"])
    # isoforest_risk_full guarda variables escaladas: se desescala la mediana
    i = COLS.index("n_distinct_countries")
    med = float(full.loc[full["date"].astype(str) <= sc.CORTE_TEMPORAL, "n_distinct_countries"].median()) * scaler.scale_[i] + scaler.mean_[i]
    X = df[COLS].to_numpy(float)
    n0, a0 = nivel_prod(df, X, modelos, cfg, nudos)
    # el decay arranca en el corte (43_ §4): base y variantes igual, la comparacion entre ellas no cambia
    assert (n0 == df["nivel_decay"].to_numpy()).mean() > 0.95, "control: nivel recalculado != camino Markov"
    res = {"filas": len(df), "control_coincide": float((n0 == df["nivel_decay"].to_numpy()).mean()), "mediana_paises_train": med,
           "base": comparar(df, n0, n0, a0, a0)}
    Xp = X.copy()
    Xp[:, COLS.index("n_distinct_countries")] = med
    np_, ap = nivel_prod(df, Xp, modelos, cfg, nudos)
    res["sin_pais"] = comparar(df, n0, np_, a0, ap)
    res["dias_con_mas_de_un_pais"] = int((df["n_distinct_countries"] > 1).sum())
    v = df[["uid", "date", "n_events"]].merge(horas_viena(sorted(df.uid.unique()), str(df["date"].min())), on=["uid", "date"], how="left")
    res["n_coincide_viena"] = float((v["n_v"] == v["n_events"]).mean())
    Xv = X.copy()
    ok = v["avg_v"].notna().to_numpy()
    Xv[ok, COLS.index("avg_hour")] = v.loc[ok, "avg_v"]
    Xv[ok, COLS.index("off_hours_ratio")] = v.loc[ok, "off_v"]
    nv, av = nivel_prod(df, Xv, modelos, cfg, nudos)
    res["viena"] = comparar(df, n0, nv, a0, av)
    Path(salida).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


def selftest():
    df = pd.DataFrame({"date": ["2021-01-01"] * 4})
    b = np.array(["bajo", "alto", "alto", "critico"], dtype=object)
    n = np.array(["bajo", "alto", "medio", "alto"], dtype=object)
    r = comparar(df, b, n, np.zeros(4), np.ones(4))
    assert r["dias_cambian_nivel"] == 2 and r["solo_base"] == 1 and r["solo_variante"] == 0 and r["fpr"] == 0.5
    print("selftest OK")


if __name__ == "__main__":
    selftest() if sys.argv[1] == "selftest" else main(sys.argv[1], sys.argv[2])

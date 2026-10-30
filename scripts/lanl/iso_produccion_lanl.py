"""R3 del quinto /goal (11e_protocolo_goal5.md): las 8 variables del ISO de produccion mapeadas a autenticacion, LANL 2015
DEV, contra el ISO por tasa de 18b_. HOLDOUT no se evalua. Exploratorio.

    python scripts/lanl/iso_produccion_lanl.py selftest
    python scripts/lanl/iso_produccion_lanl.py features SALIDA.parquet [WORKERS]
    python scripts/lanl/iso_produccion_lanl.py evaluar FEATURES.parquet SALIDA.json
"""
import glob
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).parent))
import evaluar_lanl as E  # noqa: E402

COLS = ["n_events", "n_distinct_types", "n_distinct_countries", "n_file_events", "n_login_events", "avg_hour",
        "off_hours_ratio", "type_entropy"]


def variables(df):
    """Una fila por usuario. `df`: tuplas agregadas de extraer_auth.py (n = repeticiones)."""
    df = df.assign(par=df["logon_type"] + "|" + df["auth_type"], hn=df["hour"] * df["n"],
                   off=df["n"] * ((df["hour"] < 7) | (df["hour"] > 20)), login=df["n"] * (df["orient"] == "LogOn"))
    g = df.groupby("user")
    out = pd.DataFrame({"n_events": g["n"].sum().astype(float), "n_distinct_types": g["par"].nunique().astype(float),
                        "n_login_events": g["login"].sum().astype(float)})
    out["avg_hour"] = g["hn"].sum() / out["n_events"]
    out["off_hours_ratio"] = g["off"].sum() / out["n_events"]
    pares = df.groupby(["user", "par"])["n"].sum()
    p = pares / pares.groupby("user").transform("sum")
    out["type_entropy"] = (-(p * np.log2(p))).groupby("user").sum()
    out["n_distinct_countries"], out["n_file_events"] = 1.0, 0.0  # sin analogo en autenticacion
    return out[COLS].reset_index()


def un_dia(f):
    df = pd.read_parquet(f, columns=["user", "day", "hour", "auth_type", "logon_type", "orient", "n"])
    df = df[df["user"].str.match(E.ES_U)]
    d = int(df["day"].iloc[0])
    return variables(df).assign(day=d)


def features(salida, workers=8):
    fs = sorted(glob.glob(str(E.DIR / "auth" / "auth_dia_*.parquet")))
    with Pool(workers) as p:
        x = pd.concat(p.map(un_dia, fs), ignore_index=True)
    x.to_parquet(salida, index=False)
    print(len(x), "usuario-dias")


def evaluar(feat, salida):
    base = pd.read_parquet(E.DIR / "dias.parquet")
    x = base.merge(pd.read_parquet(feat), on=["user", "day"], how="left", validate="1:1")
    assert x[COLS].notna().all(None), "usuario-dia sin variables"
    cal = x[x.day <= E.CAL]
    iso = IsolationForest(n_estimators=200, random_state=42, n_jobs=-1).fit(cal[COLS].to_numpy())
    x["iso_prod"] = -iso.score_samples(x[COLS].to_numpy())
    E.DET = ["iso", "markov", "rareza", "iso_prod"]
    res = {}
    for split in ("T_DEV", "U_DEV"):
        c = E.conjunto(x, split).reset_index(drop=True)
        r, W, y = E.metricas(c)
        s_p, s_i = c["iso_prod"].to_numpy(), c["iso"].to_numpy()
        d = [roc_auc_score(y, s_p, sample_weight=w) - roc_auc_score(y, s_i, sample_weight=w) for w in W]
        r["dif_auc_iso_prod-iso"] = [round(roc_auc_score(y, s_p) - roc_auc_score(y, s_i), 4), *np.percentile(d, [2.5, 97.5]).round(4).tolist()]
        res[split] = r
    # solo para control de la lectura: indicador de volumen puro, sin ajuste
    Path(salida).write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: {"control_iso_tasa": v["detectores"]["iso"]["roc_auc"], "iso_prod": v["detectores"]["iso_prod"],
                          "dif": v["dif_auc_iso_prod-iso"]} for k, v in res.items()}, indent=1))


def selftest():
    df = pd.DataFrame({"user": ["U1@D"] * 3, "hour": [1, 1, 9], "auth_type": ["NTLM", "Kerberos", "NTLM"],
                       "logon_type": ["Network", "Network", "Network"], "orient": ["LogOn", "LogOff", "LogOn"], "n": [2, 2, 4]})
    f = variables(df).iloc[0]
    assert f.n_events == 8 and f.n_distinct_types == 2 and f.n_login_events == 6
    assert abs(f.avg_hour - 5.0) < 1e-12 and abs(f.off_hours_ratio - 0.5) < 1e-12
    assert abs(f.type_entropy - (-(0.75 * np.log2(0.75) + 0.25 * np.log2(0.25)))) < 1e-12
    print("selftest OK")


if __name__ == "__main__":
    a = sys.argv
    if a[1] == "selftest":
        selftest()
    elif a[1] == "features":
        features(a[2], int(a[3]) if len(a) > 3 else 8)
    else:
        evaluar(a[2], a[3])

"""R1 del quinto /goal (11e_protocolo_goal5.md): ablacion de detectores en dias reales post-corte de CLUE DEV.

Sin etiquetas: toda alerta cuenta como falso positivo. Dice cuanto ruido agrega cada detector, no cual detecta mejor.

    python scripts/analysis/ablacion_clue.py selftest
    python scripts/analysis/ablacion_clue.py SCORES_MARKOV SCORES_V1 SALIDA.json
"""
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import _score_common as sc  # noqa: E402

ISO_COLS = ["n_events", "n_distinct_types", "n_distinct_countries", "n_file_events", "n_login_events", "avg_hour",
            "off_hours_ratio", "type_entropy"]
ALTOS = ("alto", "critico")
Z_MIN = 1.0  # explainability.Z_SCORE_MINIMO


def nivel_variante(df, col, anom, cfg):
    """Decay por usuario sobre los dias con score y nivel con piso; sin score = no alerta."""
    umbrales = {k: tuple(v) for k, v in cfg["umbrales"].items()}
    piso = cfg["regla_piso"]["nivel_minimo"]
    al = pd.Series(False, index=df.index)
    for _, g in df[df[col].notna()].groupby("uid", sort=False):
        dec = sc.apply_temporal_decay(list(g["date"]), list(g[col]), cfg["vida_media_dias"])
        al[g.index] = [sc.assign_nivel_con_piso(s, a, False, umbrales, piso) in ALTOS for s, a in zip(dec, g[anom])]
    return al.to_numpy()


def fpr_semanal_p90(df, al):
    sem = pd.to_datetime(df["date"]).dt.to_period("W")
    return float(pd.Series(al).groupby(sem.to_numpy()).mean().quantile(0.9))


def resumen(df, al, z_alta):
    conteo = pd.Series(al).groupby(df["uid"].to_numpy()).sum().sort_values(ascending=False)
    rho = pd.Series(al.astype(float)).corr(np.log1p(df["n_events"]).reset_index(drop=True), method="spearman")
    return {"fpr": round(float(al.mean()), 4), "alertas": int(al.sum()), "p90_semanal": round(fpr_semanal_p90(df, al), 4),
            "pct_top5_usuarios": round(float(conteo.head(5).sum() / max(al.sum(), 1)), 4),
            "usuarios_con_alerta": int((conteo > 0).sum()), "spearman_log_volumen": round(float(rho), 4),
            "pct_con_explicacion_z": round(float(z_alta[al].mean()), 4) if al.any() else None}


def jaccard(a, b):
    return float((a & b).sum() / max((a | b).sum(), 1))


def main(p_mk, p_v1, salida):
    cfg = json.loads((REPO / "models/score_hibrido/config_score_hibrido.json").read_text(encoding="utf-8"))
    nudos = json.loads((REPO / "models/score_hibrido/markov_reference.json").read_text(encoding="utf-8"))["nudos"]
    df = pd.read_parquet(p_mk).sort_values(["uid", "date"]).reset_index(drop=True)
    v1 = pd.read_parquet(p_v1)
    v1 = (v1[v1["world_id"] == -1] if "world_id" in v1 else v1)[["uid", "date", "nivel_decay", "anom_lstm", "risk_lstm"]]
    df = df.merge(v1, on=["uid", "date"], how="left", suffixes=("", "_v1"), validate="1:1")
    assert df["nivel_decay_v1"].notna().all() and len(df) == 6132, len(df)
    assert (df["risk_lstm"].fillna(-1) == df["risk_lstm_v1"].fillna(-1)).all()
    df["mk_cal"] = np.where(df.risk_markov.notna(), sc.markov_calibrar(df.risk_markov.fillna(0).to_numpy(), nudos), np.nan)
    df["anom_mk"] = df.risk_markov.fillna(0) >= 95
    df["anom_lstm_v1"] = df["anom_lstm_v1"].astype(bool)
    scaler = joblib.load(REPO / "data/feature/scaler_isoforest.pkl")
    z = np.abs(scaler.transform(df[ISO_COLS].to_numpy()))
    z_alta = (z >= Z_MIN).any(1)
    al = {"iso": nivel_variante(df, "risk_iso", "anom_iso", cfg),
          "lstm": nivel_variante(df, "risk_lstm", "anom_lstm_v1", cfg),
          "markov": nivel_variante(df, "mk_cal", "anom_mk", cfg),
          "iso_lstm_v1": df["nivel_decay_v1"].isin(ALTOS).to_numpy(),
          "iso_markov_prod": df["nivel_decay"].isin(ALTOS).to_numpy()}
    res = {"filas": len(df), "usuarios": int(df.uid.nunique()), "cobertura_lstm": round(float(df.risk_lstm.notna().mean()), 4),
           "cobertura_markov": round(float(df.risk_markov.notna().mean()), 4), "variantes": {k: resumen(df, v, z_alta) for k, v in al.items()}}
    solos = ("iso", "lstm", "markov")
    res["exclusivas"] = {}
    varios_paises = df["n_distinct_countries"].to_numpy() > 1
    p80_vol = df["n_events"].quantile(0.8)
    for k in solos:
        ex = al[k].copy()
        for o in solos:
            if o != k:
                ex &= ~al[o]
        res["exclusivas"][k] = {"n": int(ex.sum()), "pct_de_sus_alertas": round(float(ex.sum() / max(al[k].sum(), 1)), 4),
                                "pct_con_mas_de_un_pais": round(float(varios_paises[ex].mean()), 4) if ex.any() else None,
                                "pct_volumen_top20": round(float((df["n_events"].to_numpy()[ex] >= p80_vol).mean()), 4) if ex.any() else None,
                                "pct_con_explicacion_z": round(float(z_alta[ex].mean()), 4) if ex.any() else None}
    res["jaccard"] = {f"{a}-{b}": round(jaccard(al[a], al[b]), 4) for i, a in enumerate(solos) for b in solos[i + 1:]}
    res["jaccard"]["v1-prod"] = round(jaccard(al["iso_lstm_v1"], al["iso_markov_prod"]), 4)
    # muestra de alertas exclusivas para R6 (sin columna de detector en la planilla del analista)
    filas = pd.concat([df.loc[al[k] & ~np.logical_or.reduce([al[o] for o in solos if o != k]), ["uid", "date"]].assign(detector=k) for k in solos])
    filas.to_csv(Path(salida).with_name("alertas_exclusivas_r1.csv"), index=False)
    Path(salida).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


def selftest():
    a, b = np.array([1, 1, 0, 0], bool), np.array([1, 0, 1, 0], bool)
    assert abs(jaccard(a, b) - 1 / 3) < 1e-12
    cfg = {"umbrales": {"bajo": [0, 40], "medio": [40, 70], "alto": [70, 90], "critico": [90, 101]},
           "regla_piso": {"nivel_minimo": "alto"}, "vida_media_dias": 3}
    d = pd.DataFrame({"uid": ["u", "u", "v"], "date": ["2021-01-01", "2021-01-02", "2021-01-01"], "s": [95.0, np.nan, 10.0],
                      "a": [False, False, True]})
    assert nivel_variante(d, "s", "a", cfg).tolist() == [True, False, True]  # NaN no alerta; piso sube a alto
    print("selftest OK")


if __name__ == "__main__":
    selftest() if sys.argv[1] == "selftest" else main(*sys.argv[1:4])

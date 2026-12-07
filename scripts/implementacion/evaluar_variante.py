"""Criterios preregistrados (docs/revision_modelos_20261207/04_criterios.md, docs/mejora_matriz_20261207/02_preregistro.md)
para una corrida de puntuar.py: gate RF-21 (FPR >= alto y p90 semanal contra el vigente), R1, R2 y union (sin ponderar y
ponderada, con las funciones de g_consolidar), alertas de U34. Referencia: scores_rev_vigente.parquet.

    python scripts/implementacion/evaluar_variante.py --tag impl_d1d5 [--tag otra ...] [--salida nombre]

Una alerta = nivel_decay alto o critico (o la columna --col si se da, booleana).
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts/revision"))
import g_consolidar as gc  # noqa: E402

B = REPO / "data/benchmark/ampliado"
A = ["alto", "critico"]
OUT = REPO / "reports/implementacion_20261208"


def alertas(tag: str, col: str | None = None) -> pd.DataFrame:
    s = pd.read_parquet(B / f"scores_{tag}.parquet")
    s["alerta"] = s[col].astype(bool) if col else s.nivel_decay.isin(A)
    return s[["uid", "date", "alerta"]]


def evaluar(tags: list[str], col: str | None = None) -> pd.DataFrame:
    u = pd.read_parquet(REPO / "data/sandbox/20261207/g/etiquetas_unidas.parquet")
    u = u[~u.nsps]
    u34 = u.loc[u.usuario == "U34", "uid"].iat[0]
    filas = []
    for tag in ["rev_vigente"] + tags:
        al = alertas(tag, col if tag != "rev_vigente" else None)
        al["semana"] = pd.to_datetime(al.date).dt.to_period("W")
        d = u.drop(columns=[c for c in ("alerta",) if c in u]).merge(al[["uid", "date", "alerta"]], on=["uid", "date"], how="left")
        d["alerta"] = d.alerta.fillna(False).astype(bool)  # dia sin eventos en la variante = sin alerta
        g = {"variante": tag, "dias_dev": len(al), "alertas_dev": int(al.alerta.sum()), "fpr_alto_dev": float(al.alerta.mean()),
             "p90_semanal": float(al.groupby("semana").alerta.mean().quantile(0.9)),
             "alertas_U34": int(al.loc[al.uid == u34, "alerta"].sum())}
        for nombre, dd, pesos in (("R1", d[d.ronda == "R1"], [None, "peso_diseno"]), ("R2", d[d.ronda == "R2"], [None, "peso_union"]),
                                  ("union", d, [None, "peso_union"])):
            for p in pesos:
                e = gc.evaluar(dd, pred="alerta", peso=p)
                suf = f"{nombre}_{'pond' if p else 'sp'}"
                for k in ("TP", "FP", "FN", "TN", "precision", "recall", "f1", "mcc"):
                    g[f"{suf}_{k}"] = e[k]
        filas.append(g)
    t = pd.DataFrame(filas)
    ref = t.iloc[0]
    t["G_gate"] = (t.fpr_alto_dev <= ref.fpr_alto_dev + 0.01) & (t.p90_semanal <= ref.p90_semanal + 0.01)
    t["E1_r1"] = (t.R1_sp_TP >= 10) & (t.R1_sp_FP <= 70)
    t["E2_r2"] = (t.R2_sp_TP >= ref.R2_sp_TP) & (t.R2_sp_FP <= ref.R2_sp_FP)
    t["E5_union_pond"] = t.union_pond_recall >= ref.union_pond_recall - 1e-12
    t["union_sin_perder_TP"] = t.union_sp_TP >= ref.union_sp_TP
    return t


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", action="append", required=True)
    ap.add_argument("--col", default=None)
    ap.add_argument("--salida", default=None)
    a = ap.parse_args()
    t = evaluar(a.tag, a.col)
    OUT.mkdir(parents=True, exist_ok=True)
    nombre = a.salida or "_".join(a.tag)
    t.to_csv(OUT / f"criterios_{nombre}.csv", index=False, float_format="%.4f", lineterminator="\n")
    cols = ["variante", "alertas_dev", "fpr_alto_dev", "p90_semanal", "alertas_U34", "R1_sp_TP", "R1_sp_FP", "R2_sp_TP", "R2_sp_FP",
            "union_sp_TP", "union_sp_FP", "union_sp_FN", "union_sp_precision", "union_sp_recall", "union_pond_recall", "union_sp_f1",
            "union_sp_mcc", "G_gate", "E1_r1", "E2_r2", "E5_union_pond", "union_sin_perder_TP"]
    pd.set_option("display.width", 300)
    print(t[cols].to_string(index=False, float_format=lambda x: f"{x:.4f}"))

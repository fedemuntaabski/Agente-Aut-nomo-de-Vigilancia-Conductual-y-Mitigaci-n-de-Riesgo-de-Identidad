"""I: items 5 (cola de revision de la banda media) y 6 (D1b'), preregistrados.
Escribe reports/evaluacion_comparticion/i_*.

    python scripts/revision/i_cola_d1bp.py          # union R1 + R2
    python scripts/revision/i_cola_d1bp.py --r3     # union R1 + R2 + R3 (h_analisis.py analizar), salidas *_r3
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "etiquetado"))
import etiquetas  # noqa: E402


AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
import g_consolidar as gc  # noqa: E402
from linea_base import linea_base  # noqa: E402

OUT = REPO / "reports/evaluacion_comparticion"
A = ["alto", "critico"]
FACTOR, MIN_VOL, MIN_DIAS = 5, 100, 5


def cola(s, orden, k):
    m = s[s.nivel_decay == "medio"].sort_values([orden, "uid"], ascending=[False, True])
    return m.groupby("date").head(k)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    s = pd.read_parquet(REPO / "data/benchmark/ampliado/scores_impl_3d.parquet")
    s["alerta"] = s.nivel_decay.isin(A)
    u = pd.read_parquet(REPO / "data/sandbox/20261207/g/etiquetas_unidas.parquet")
    suf = ""
    if "--r3" in sys.argv:  # peso = w de h_analisis.py, que reconstruye los dias de DEV
        r3 = etiquetas.unidas_r3().merge(u[["usuario", "uid"]].drop_duplicates(), on="usuario", validate="m:1")
        assert r3.uid.notna().all() and len(r3.drop_duplicates(["uid", "date"])) == len(r3)
        u, suf = r3.rename(columns={"w": "peso_union"}), "_r3"
    u = u[~u.nsps][["uid", "date", "usuario", "y", "ronda", "peso_union", "categoria"]]
    lab = u.set_index(["uid", "date"])
    res = {}

    # item 5
    filas = []
    for k in (1, 2):
        for orden in ("risk_iso", "hibrido_decay"):
            c = cola(s, orden, k)
            j = c.merge(u, on=["uid", "date"], how="left")
            et = j.y.notna()
            filas.append({"k": k, "orden": orden, "elegidos": len(c), "fechas": c.date.nunique(), "con_etiqueta": int(et.sum()),
                          "TP_cola": int(j.y.eq(True).sum()), "precision_entre_etiquetados": float(j.y[et].mean()) if et.any() else None,
                          "positivos_union_en_medio": int(u.merge(s[s.nivel_decay == "medio"][["uid", "date"]], on=["uid", "date"]).y.sum()),
                          "categorias_TP": j[j.y.eq(True)].categoria.value_counts().to_dict()})
    t5 = pd.DataFrame(filas)
    t5.to_csv(OUT / f"i5_cola{suf}.csv", index=False, float_format="%.4f", lineterminator="\n")
    k1 = t5[t5.k == 1].set_index("orden")
    res["item5"] = {"tabla": filas, "criterio": bool(k1.at["risk_iso", "TP_cola"] > k1.at["hibrido_decay", "TP_cola"]
                                                      and k1.at["risk_iso", "TP_cola"] >= 1)}

    # item 6
    lb = linea_base()
    v = s.merge(lb, on=["uid", "date"], how="left", validate="1:1")
    vol = np.zeros(len(v), bool)
    for c in ("lecturas", "borrados"):
        vol |= ((v[c] >= MIN_VOL) & (v[c] > FACTOR * v[f"{c}_p90"])).fillna(False).to_numpy()
    s["d1bp_regla"] = vol & (v.dias_previos >= MIN_DIAS).to_numpy() & s.anom_iso.astype(bool).to_numpy()
    s["D1bp"] = s.alerta | s.d1bp_regla
    x = u.merge(s[["uid", "date", "alerta", "D1bp", "d1bp_regla"]], on=["uid", "date"], validate="1:1")
    filas = []
    for pred in ("alerta", "D1bp"):
        for nombre, d in (("union", x), ("R2", x[x.ronda == "R2"])):
            for p in (None, "peso_union"):
                filas.append(gc.evaluar(d, pred=pred, peso=p, etiqueta={"variante": "default" if pred == "alerta" else "D1b'", "muestra": nombre}))
    t6 = pd.DataFrame(filas)
    t6.to_csv(OUT / f"i6_d1bp{suf}.csv", index=False, float_format="%.4f", lineterminator="\n")
    g = lambda var, m, p="sin_ponderar": t6[(t6.variante == var) & (t6.muestra == m) & (t6.ponderacion == p)].iloc[0]  # noqa: E731
    nuevos = x[x.d1bp_regla & ~x.alerta]
    res["item6"] = {"alertas_dev": {"default": int(s.alerta.sum()), "D1b'": int(s.D1bp.sum())},
                    "fpr_dev_ge_alto": {"default": float(s.alerta.mean()), "D1b'": float(s.D1bp.mean())},
                    "dias_nuevos_dev": int((s.d1bp_regla & ~s.alerta).sum()), "dias_nuevos_etiquetados": len(nuevos),
                    "nuevos_TP": int(nuevos.y.sum()), "nuevos_FP": int((~nuevos.y).sum()),
                    "union": {v_: {k: float(g(v_, "union")[k]) for k in ("TP", "FP", "FN", "precision", "recall")} for v_ in ("default", "D1b'")},
                    "recall_pond": {v_: float(g(v_, "union", "peso_union").recall) for v_ in ("default", "D1b'")},
                    "R2_FP": {v_: int(g(v_, "R2").FP) for v_ in ("default", "D1b'")}}
    res["item6"]["criterio"] = bool(res["item6"]["R2_FP"]["D1b'"] <= 6 and g("D1b'", "union").TP >= g("default", "union").TP)
    (OUT / f"i_resumen{suf}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False, default=float))


if __name__ == "__main__":
    main()

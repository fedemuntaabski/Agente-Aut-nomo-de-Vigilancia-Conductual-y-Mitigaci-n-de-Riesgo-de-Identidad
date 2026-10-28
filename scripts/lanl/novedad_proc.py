"""G1 del segundo /goal: novedad de proceso por usuario en LANL 2015, split T DEV (dias 4-28). Protocolo:
docs/revision_modelos_20261028/11b_protocolo_goal2.md §G1. HOLDOUT de LANL ya usado: no se toca.

nov_proc(u, d) = procesos iniciados por u en d que no inicio en ningun dia anterior (ventana 90 dias = todo LANL),
solo con >= 3 dias previos activos en proc. nov_frac = nov_proc / procesos distintos del dia.
comb = max de percentiles (dentro del conjunto) de rareza de destino y nov_proc.
Reusa metricas() de evaluar_lanl.py (IC bootstrap por usuario, 1.000 replicas).

    python scripts/lanl/novedad_proc.py data/sandbox/20261028b/g1/proc.parquet
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import evaluar_lanl as E  # noqa: E402

OUT = Path("data/sandbox/20261028b/g1")
MIN_DIAS = 3


def novedad(proc: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for user, g in proc.sort_values("day").groupby("user", sort=False):
        vistos, dias = set(), 0
        for day, gd in g.groupby("day", sort=True):
            s = set(gd["proc"])
            nuevos = len(s - vistos)
            if dias >= MIN_DIAS:
                filas.append((user, day, nuevos, nuevos / len(s)))
            vistos |= s
            dias += 1
    return pd.DataFrame(filas, columns=["user", "day", "nov_proc", "nov_frac"])


def main(proc_path):
    proc = pd.read_parquet(proc_path)
    nov = novedad(proc)
    x = pd.read_parquet(E.DIR / "dias.parquet")
    x = x[(x.day > E.CAL) & (x.day <= 28)]  # T DEV
    base = x[x.rareza.notna()]
    cob = {"positivos_T_DEV_con_rareza": int(base.label.sum()),
           "positivos_con_nov_proc": int(base.merge(nov, on=["user", "day"]).label.sum())}
    x = base.merge(nov, on=["user", "day"], how="inner").reset_index(drop=True)
    pct = lambda s: s.rank(pct=True).to_numpy()  # noqa: E731
    x["comb"] = np.maximum(pct(x.rareza), pct(x.nov_proc))
    x["comb_frac"] = np.maximum(pct(x.rareza), pct(x.nov_frac))
    E.DET = ["iso", "markov", "rareza", "nov_proc", "nov_frac", "comb", "comb_frac"]
    x = x[x[E.DET].notna().all(1)].reset_index(drop=True)
    res, W, y = E.metricas(x)
    S = {c: x[c].to_numpy(float) for c in E.DET}
    from sklearn.metrics import roc_auc_score
    for a, b in (("comb", "rareza"), ("comb_frac", "rareza"), ("nov_proc", "iso")):
        v = [roc_auc_score(y, S[a], sample_weight=w) - roc_auc_score(y, S[b], sample_weight=w) for w in W]
        res[f"dif_auc_{a}-{b}"] = [round(roc_auc_score(y, S[a]) - roc_auc_score(y, S[b]), 4),
                                    *np.percentile(v, [2.5, 97.5]).round(4).tolist()]
    res["cobertura"] = cob
    res["protocolo"] = "11b_protocolo_goal2.md G1"
    (OUT / "novedad_proc_T_DEV.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])

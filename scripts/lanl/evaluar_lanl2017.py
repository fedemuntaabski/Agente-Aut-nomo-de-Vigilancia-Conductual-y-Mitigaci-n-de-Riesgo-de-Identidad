"""G5 del segundo /goal: LANL 2017 (host Windows real, sin red team) -> FPR operativa y estabilidad del umbral por
cuantil movil con detectores de novedad. Protocolo: 11b_protocolo_goal2.md §G5 (dias 1-30 calentamiento/DEV,
31-90 evaluacion; se mide con los dias que haya).

Por usuario-dia: nov_destino = equipos destino de logon (4624) nunca usados antes por el usuario; nov_proceso =
procesos (4688) nunca iniciados antes; solo con >= 3 dias previos activos. OR con umbral movil: para el dia d, cada
detector alerta si supera el cuantil 1 - alfa/2 de sus scores en [d-7, d) de todos los usuarios (sin etiquetas).
Sin ataques etiquetados: todo usuario-dia de evaluacion es negativo, la tasa de alerta es la FPR operativa.

    python scripts/lanl/evaluar_lanl2017.py data/sandbox/20261028b/g5/dias
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

MIN_DIAS, VENTANA = 3, 7
INICIO_EVAL = int(os.environ.get("LANL2017_INICIO_EVAL", 31))  # enmienda 2 de 11b_: 15 en el segundo /goal
DET = ["nov_destino", "nov_proceso"]


def novedad(t: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for user, g in t.groupby("user", sort=False):
        vistos = {"destino": set(), "proceso": set()}
        dias = 0
        for day, gd in g.groupby("day", sort=True):
            nuevos = {}
            for clase in ("destino", "proceso"):
                s = set(gd.recurso[gd.clase == clase])
                nuevos[clase] = len(s - vistos[clase])
                vistos[clase] |= s
            if dias >= MIN_DIAS:
                filas.append((user, day, nuevos["destino"], nuevos["proceso"]))
            dias += 1
    return pd.DataFrame(filas, columns=["user", "day", *DET])


def main(dir_dias):
    archivos = sorted(Path(dir_dias).glob("wls_day-*.parquet"))
    t = pd.concat([pd.read_parquet(a) for a in archivos], ignore_index=True)
    t = t[t.user.str.match(r"^User\d+$")]
    dias_disp = sorted(t.day.unique().tolist())
    x = novedad(t.sort_values("day"))
    res = {"protocolo": "11b_protocolo_goal2.md G5", "archivos": len(archivos), "dias": [int(dias_disp[0]), int(dias_disp[-1])],
           "usuarios": int(t.user.nunique()), "usuario_dias_con_score": int(len(x)), "inicio_evaluacion": INICIO_EVAL, "objetivos": {}}
    ev = x[x.day >= INICIO_EVAL]
    res["usuario_dias_evaluacion"] = int(len(ev))
    for alfa in (0.05, 0.01):
        al = np.zeros(len(x), bool); ok = np.zeros(len(x), bool)
        for d in sorted(x.day.unique()):
            ref = x[(x.day >= d - VENTANA) & (x.day < d)]
            sel = (x.day == d).to_numpy()
            if ref.day.nunique() < 2:
                continue
            ok[sel] = True
            for c in DET:
                al[sel] |= (x.loc[sel, c] > ref[c].quantile(1 - alfa / 2)).to_numpy()
        x["al"], x["ok"] = al, ok
        e = x[(x.day >= INICIO_EVAL) & x.ok]
        sem = e.assign(sem=(e.day - INICIO_EVAL) // 7).groupby("sem").al.mean()
        dev = x[(x.day < INICIO_EVAL) & x.ok]
        res["objetivos"][str(alfa)] = {
            "fpr_dev_dias_lt31": round(float(dev.al.mean()), 4) if len(dev) else None,
            "fpr_evaluacion": round(float(e.al.mean()), 4) if len(e) else None,
            "semanas_evaluacion": {int(k): round(float(v), 4) for k, v in sem.items()},
        }
    out = Path("data/sandbox/20261028b/g5/resultados_lanl2017.json")
    out.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])

"""G5 del segundo /goal: LANL 2017 (host Windows real, sin red team) -> FPR operativa y estabilidad del umbral por
cuantil movil con detectores de novedad. Protocolo: 11b_protocolo_goal2.md §G5 (dias 1-30 calentamiento/DEV,
31-90 evaluacion; se mide con los dias que haya).

Por usuario-dia: nov_destino = equipos destino de logon (4624) nunca usados antes por el usuario; nov_proceso =
procesos (4688) nunca iniciados antes; solo con >= 3 dias previos activos. OR con umbral movil: para el dia d, cada
detector alerta si supera el cuantil 1 - alfa/2 de sus scores en [d-7, d) de todos los usuarios (sin etiquetas).
Sin ataques etiquetados: todo usuario-dia de evaluacion es negativo, la tasa de alerta es la FPR operativa.

    python scripts/lanl/evaluar_lanl2017.py data/sandbox/20261028b/g5/dias
    python scripts/lanl/evaluar_lanl2017.py DIR_DIAS SALIDA.json [--solo-dev]   (tercer /goal, H2/H3: completo())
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


ISO_COLS = ["tot_destino", "tot_proceso", "dist_destino", "dist_proceso"]


def dias_usuario(t: pd.DataFrame) -> pd.DataFrame:
    """Tercer /goal, H2: por usuario-dia, totales y distintos por clase + novedad (MIN_DIAS dias previos activos)."""
    agg = t.groupby(["user", "day", "clase"]).agg(tot=("n", "sum"), dist=("recurso", "nunique")).unstack("clase", fill_value=0)
    agg.columns = [f"{a}_{b}" for a, b in agg.columns]
    agg = agg.reindex(columns=[f"{a}_{b}" for a in ("tot", "dist") for b in ("destino", "proceso")], fill_value=0)
    return novedad(t.sort_values("day")).merge(agg.reset_index(), on=["user", "day"], how="left").fillna(0)


def tipo_dia(x: pd.DataFrame, fin_dev: int) -> dict:
    """11c_: la fecha real de LANL 2017 no se publica; dia no habil = usuarios activos < 60 % de la mediana DEV."""
    n = x.groupby("day").user.nunique()
    med = n[n.index < fin_dev].median()
    return {int(d): ("no_habil" if v < 0.6 * med else "habil") for d, v in n.items()}


def umbral_movil_tipo(x, cols, q, tipo, min_ref=2, ventana=14):
    """Umbral por detector = cuantil q de los dias previos del mismo tipo (habil/no habil) en los ultimos `ventana`
    dias; alerta si score > umbral (estricto, 11c_). Devuelve (alerta OR, ok, alerta por detector)."""
    por = {c: np.zeros(len(x), bool) for c in cols}
    ok = np.zeros(len(x), bool)
    for d in sorted(x.day.unique()):
        dias_ref = [e for e in range(d - ventana, d) if tipo.get(e) == tipo[d]]
        ref = x[x.day.isin(dias_ref)]
        sel = (x.day == d).to_numpy()
        if ref.day.nunique() < min_ref:
            continue
        ok[sel] = True
        for c in cols:
            por[c][sel] = (x.loc[sel, c] > ref[c].quantile(q)).to_numpy()
    al = np.zeros(len(x), bool)
    for c in cols:
        al |= por[c]
    return al, ok, por


def completo(dir_dias, out, solo_dev=False):
    """H2 + H3 del tercer /goal (11c_protocolo_goal3.md). DEV = dias < INICIO_EVAL; evaluacion = dias >= INICIO_EVAL hasta
    el primer hueco. Una sola pasada sobre la evaluacion: solo_dev=True no la mira."""
    from sklearn.ensemble import IsolationForest
    archivos = sorted(Path(dir_dias).glob("wls_day-*.parquet"))
    t = pd.concat([pd.read_parquet(a) for a in archivos], ignore_index=True)
    t = t[t.user.str.match(r"^User\d+$")]
    disp = sorted(int(d) for d in t.day.unique())
    hueco = next((d for d in range(1, max(disp) + 2) if d not in disp), None)  # primer dia faltante
    t = t[t.day < hueco]
    if solo_dev:
        t = t[t.day < INICIO_EVAL]
    x = dias_usuario(t).reset_index(drop=True)
    tipo = tipo_dia(x, INICIO_EVAL)
    dev = x.day < INICIO_EVAL
    iso = IsolationForest(n_estimators=200, random_state=0).fit(np.log1p(x.loc[dev, ISO_COLS]))
    x["iso_host"] = -iso.decision_function(np.log1p(x[ISO_COLS]))
    res = {"protocolo": "11c_protocolo_goal3.md H2/H3", "dias_disponibles": disp, "primer_hueco": hueco,
           "dias_usados": [int(x.day.min()), int(x.day.max())], "inicio_evaluacion": INICIO_EVAL, "solo_dev": solo_dev,
           "usuarios": int(x.user.nunique()), "usuario_dias": int(len(x)),
           "dias_no_habiles": sorted(d for d, v in tipo.items() if v == "no_habil"), "objetivos": {}}
    det = DET + ["iso_host"]
    for alfa in (0.05, 0.01):
        al, ok, por = umbral_movil_tipo(x, det, 1 - alfa / len(det), tipo)
        r = {}
        for nombre, sel in (("dev", dev.to_numpy()), ("evaluacion", ~dev.to_numpy())):
            m = sel & ok
            if not m.any():
                continue
            e = x[m].assign(al=al[m])
            sem = e.groupby((e.day - e.day.min()) // 7).al.mean()
            r[nombre] = {"usuario_dias": int(m.sum()), "fpr": round(float(al[m].mean()), 4),
                         "dentro_1pp": bool(abs(al[m].mean() - alfa) <= 0.01),
                         "fpr_por_detector": {c: round(float(por[c][m].mean()), 4) for c in det},
                         "alertas_por_dia": round(float(e.groupby("day").al.sum().mean()), 1),
                         "fpr_semanal": {int(k): round(float(v), 4) for k, v in sem.items()},
                         "semanas_dentro_50pct": int(((sem - alfa).abs() <= 0.5 * alfa).sum()), "semanas": int(len(sem))}
        res["objetivos"][str(alfa)] = r
    # H3: novedad de destino al nivel (38_): n nuevos > cuantil 0,95 poblacional de los 30 dias previos, >= 50 muestras
    al = np.zeros(len(x), bool); ok = np.zeros(len(x), bool)
    for d in sorted(x.day.unique()):
        ref = x.loc[(x.day >= d - 30) & (x.day < d), "nov_destino"]
        sel = (x.day == d).to_numpy()
        if len(ref) >= 50:
            ok[sel] = True
            al[sel] = x.loc[sel, "nov_destino"].to_numpy() > float(np.quantile(ref, 0.95))
    res["h3_novedad_nivel"] = {n: {"usuario_dias": int((s & ok).sum()), "fpr": round(float(al[s & ok].mean()), 4),
                                   "alertas_por_dia": round(float(pd.Series(al[s & ok]).groupby(x.day[s & ok].to_numpy()).sum().mean()), 1)}
                               for n, s in (("dev", dev.to_numpy()), ("evaluacion", ~dev.to_numpy())) if (s & ok).any()}
    Path(out).write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    if len(sys.argv) > 2:  # tercer /goal: evaluar_lanl2017.py DIR_DIAS SALIDA.json [--solo-dev]
        completo(sys.argv[1], sys.argv[2], "--solo-dev" in sys.argv)
    else:
        main(sys.argv[1])

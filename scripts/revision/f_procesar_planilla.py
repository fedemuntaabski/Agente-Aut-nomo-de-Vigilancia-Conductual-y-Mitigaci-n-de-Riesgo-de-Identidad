"""F: procesa la planilla devuelta por la analista para una entrega de la segunda ronda.

  congelar   valida la planilla (caso_id, usuario y fecha iguales a casos.csv; valores permitidos; severidad solo en
             merece_revision) y escribe reports/revision_modelos/f/etiquetas_eN.csv + .sha256. NO lee la clave.
             Despues: commit "Congelar etiquetas ronda 2 entrega N (sha256 ...)".
  cruzar     verifica los dos sha (etiquetas congeladas y clave sellada) y recien ahi abre la clave:
             matrices del vigente y de las variantes (sin ponderar y con los pesos del diseno), precision@K por
             scorer del pooling y, en la entrega 1, el acuerdo de los 40 repetidos contra la ronda 1.

    python scripts/revision/f_procesar_planilla.py congelar --entrega 1 [--planilla RUTA] [--permitir-incompletos]
    python scripts/revision/f_procesar_planilla.py cruzar --entrega 1
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "etiquetado"))
import etiquetas  # noqa: E402


REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "reports/matriz_confusion"))
import matriz_confusion as mc  # noqa: E402

OUT = REPO / "reports/revision_modelos/f"
V = ["merece_revision", "no_merece", "no_se_puede_saber"]
CATS = ["descarga_masiva", "borrado_masivo", "comparticion_externa", "permisos_admin", "fallos_login", "horario_atipico",
        "recursos_nuevos", "volumen_atipico", "automatizacion", "ninguna"]
VARS = ["vigente", "D1", "D1b", "D2", "D3", "D4", "D5"]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def detener(m):
    sys.exit(f"DETENIDO: {m}")


def rutas(n):
    d = REPO / f"data/sandbox/20261207/f{n}"
    return d / "casos.csv", d / f"clave_f{n}.csv", d / f"clave_f{n}.sha256", OUT / f"etiquetas_e{n}.csv"


def congelar(a):
    casos_p, _, _, etq = rutas(a.entrega)
    planilla = Path(a.planilla or f"G:/Analista/segunda_ronda/entrega_{a.entrega}/planilla_ronda2_entrega_{a.entrega}.csv")
    p = pd.read_csv(planilla, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    c = pd.read_csv(casos_p, dtype=str)
    faltan = [k for k in ["caso_id", "usuario", "fecha", "veredicto", "categoria", "categoria_2", "severidad", "confianza", "comentario"] if k not in p]
    if faltan:
        detener(f"faltan columnas: {faltan}")
    if len(p) != len(c) or p.caso_id.duplicated().any() or set(p.caso_id) != set(c.caso_id):
        detener(f"caso_id distintos de casos.csv ({len(p)} filas contra {len(c)})")
    m = c.merge(p, on="caso_id", suffixes=("", "_p"))
    dif = m[(m.usuario != m.usuario_p) | (m.fecha != m.fecha_p)]
    if len(dif):
        detener(f"usuario/fecha cambiados en {dif.caso_id.tolist()[:20]}")
    err = []
    hecho = p.veredicto != ""
    err += [f"{i} veredicto={v!r}" for i, v in zip(p.caso_id, p.veredicto) if v and v not in V]
    err += [f"{i} categoria={v!r}" for i, v, h in zip(p.caso_id, p.categoria, hecho) if h and v not in CATS]
    err += [f"{i} categoria_2={v!r}" for i, v in zip(p.caso_id, p.categoria_2) if v and v not in CATS]
    err += [f"{i} confianza={v!r}" for i, v, h in zip(p.caso_id, p.confianza, hecho) if h and v not in {"1", "2", "3"}]
    err += [f"{i} severidad={s!r} con {v}" for i, v, s in zip(p.caso_id, p.veredicto, p.severidad)
            if (v == "merece_revision" and s not in {"1", "2", "3"}) or (v and v != "merece_revision" and s not in {"", "0"})]  # protocolo §5: 0 si no merece
    if err:
        detener("valores fuera de dominio:\n  " + "\n  ".join(err[:50]))
    incompletos = int((~hecho).sum())
    if incompletos and not a.permitir_incompletos:
        detener(f"{incompletos} casos sin veredicto (usar --permitir-incompletos para congelar igual; quedan fuera)")
    OUT.mkdir(parents=True, exist_ok=True)
    cols = ["caso_id", "veredicto", "categoria", "categoria_2", "severidad", "confianza", "comentario", "analista", "fecha_etiquetado"]
    p[[k for k in cols if k in p]].sort_values("caso_id").to_csv(etq, index=False, lineterminator="\n", encoding="utf-8")
    h = sha(etq)
    etq.with_suffix(".sha256").write_text(f"{h}  {etq.name}\n", encoding="utf-8")
    print(f"entrega {a.entrega}: {len(p)} casos, {incompletos} sin veredicto; {p.veredicto.value_counts().to_dict()}")
    print(f"planilla sha256 {sha(planilla)}\netiquetas_e{a.entrega} sha256 {h}")


def metricas(d, var, peso="peso"):
    y, pr = d.y.to_numpy(), d[var].to_numpy(bool)
    tp, fp, fn, tn = mc.celdas(pr, y)
    tpw, fpw, fnw, tnw = mc.celdas(pr, y, d[peso])
    lo, hi = mc.wilson(tp, tp + fp)
    return {"variante": var, "n": len(d), "TP": tp, "FP": fp, "FN": fn, "TN": tn,
            "precision": tp / (tp + fp) if tp + fp else np.nan, "precision_lo": lo, "precision_hi": hi,
            "recall": tp / (tp + fn) if tp + fn else np.nan, "f1": 2 * tp / (2 * tp + fp + fn) if tp else 0.0,
            "precision_pond": tpw / (tpw + fpw) if tpw + fpw else np.nan, "recall_pond": tpw / (tpw + fnw) if tpw + fnw else np.nan}


def cruzar(a):
    casos_p, clave_p, clave_sha, etq = rutas(a.entrega)
    if not etq.exists() or sha(etq) != etq.with_suffix(".sha256").read_text(encoding="utf-8").split()[0]:
        detener("etiquetas no congeladas o modificadas")
    if a.clave is None and sha(clave_p) != clave_sha.read_text(encoding="utf-8").split()[0]:
        detener("la clave sellada cambio")
    clave = pd.read_csv(a.clave or clave_p)
    e = pd.read_csv(etq, dtype=str, keep_default_na=False)
    e = e[e.veredicto != ""]
    al = pd.read_parquet(REPO / "data/sandbox/20261207/d/alertas_variantes.parquet")
    d = clave.merge(e, on="caso_id", validate="1:1")
    d = d.drop(columns=[k for k in VARS if k in d]).merge(al[["uid", "date"] + VARS], on=["uid", "date"], how="left")
    d["y"] = d.veredicto == "merece_revision"
    salida = {"entrega": a.entrega, "etiquetados": len(d), "veredictos": d.veredicto.value_counts().to_dict()}
    nuevos = d[d.bloque != "D"].copy() if "bloque" in d else d
    nuevos = nuevos[nuevos.veredicto != "no_se_puede_saber"]
    nuevos["peso"] = nuevos["peso"].fillna(1.0)
    t = pd.DataFrame([metricas(nuevos, v) for v in VARS])
    t.to_csv(OUT / f"e{a.entrega}_matrices.csv", index=False, float_format="%.4f")
    print(t.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    if "scorers" in nuevos:
        filas = []
        for s in sorted({x for v in nuevos.scorers.fillna("") for x in str(v).split("|") if x}):
            g = nuevos[nuevos.scorers.fillna("").str.contains(s, regex=False)]
            filas.append({"scorer": s, "n": len(g), "positivos": int(g.y.sum()), "precision": g.y.mean()})
        pk = pd.DataFrame(filas)
        pk.to_csv(OUT / f"e{a.entrega}_por_scorer.csv", index=False, float_format="%.4f")
        print(pk.to_string(index=False))
    if a.entrega == 1:
        fin = etiquetas.finales_r1()
        rev = etiquetas.planilla_r1(dtype=str, keep_default_na=False)
        r = d[d.bloque == "D"].merge(fin.rename(columns={"caso_id": "caso_r1"}), on="caso_r1") \
            .merge(rev[["caso_id", "veredicto"]].rename(columns={"caso_id": "caso_r1", "veredicto": "propuesta_r1"}), on="caso_r1")
        for ref in ("veredicto_final", "propuesta_r1"):
            tab = pd.crosstab(pd.Categorical(r[ref], V), pd.Categorical(r.veredicto, V), dropna=False)
            ac = mc.acuerdo(tab.to_numpy())
            ac["kappa_ic_inf"], ac["kappa_ic_sup"] = max(-1.0, ac["kappa_ic_inf"]), min(1.0, ac["kappa_ic_sup"])
            tv = tab.to_numpy()
            ac.update({f"acuerdo_especifico_{c}": (2 * tv[i, i] / (tv[i].sum() + tv[:, i].sum())) if (tv[i].sum() + tv[:, i].sum()) else None
                       for i, c in enumerate(V)})
            salida[f"repetidos_vs_{ref}"] = {"n": int(tv.sum()), **{k: (None if v is None else float(v)) for k, v in ac.items()}}
            tab.to_csv(OUT / f"e1_repetidos_vs_{ref}.csv")
        print(json.dumps({k: v for k, v in salida.items() if k.startswith("repetidos")}, indent=1))
    (OUT / f"e{a.entrega}_resumen.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modo", choices=["congelar", "cruzar"])
    ap.add_argument("--entrega", type=int, required=True)
    ap.add_argument("--planilla", default=None)
    ap.add_argument("--permitir-incompletos", action="store_true")
    ap.add_argument("--clave", default=None, help="solo para probar el script con una clave de juguete")
    ap.add_argument("--salida", type=Path, default=None, help="solo para pruebas: carpeta de salida distinta de la del repo")
    a = ap.parse_args()
    if a.salida is not None:
        OUT = a.salida
    {"congelar": congelar, "cruzar": cruzar}[a.modo](a)

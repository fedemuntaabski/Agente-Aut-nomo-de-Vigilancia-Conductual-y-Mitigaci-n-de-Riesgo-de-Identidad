"""H: procesa la planilla de la ronda 3 (diseno en docs/evaluacion_comparticion_20261209/01_diseno.md).

  congelar   valida la planilla contra casos.csv (misma validacion que f_procesar_planilla.py) y escribe
             reports/evaluacion_comparticion/etiquetas_h.csv + .sha256. NO lee la clave.
  analizar   verifica los dos sha, abre la clave y mide el default (D1 + D5 + 3d) con la union R1 + R2 + R3:
             matriz cerrada de las alertas, 3d en el censo, recall de comparticion y recall ponderado con IC.

    python scripts/revision/h_analisis.py congelar --planilla C:/Users/FEDE/Desktop/Etiquetado_ronda3/entrega_1/planilla_ronda3_entrega_1.csv
    python scripts/revision/h_analisis.py analizar
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(REPO / "reports/matriz_confusion"))
import f_procesar_planilla as fp  # noqa: E402
import g_consolidar as gc  # noqa: E402
import h_muestra as hm  # noqa: E402
import matriz_confusion as mc  # noqa: E402

H = REPO / "data/sandbox/20261209/h/analista"
OUT = REPO / "reports/evaluacion_comparticion"
COMP = "comparticion_externa"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def congelar(a):
    fp.OUT = a.salida
    fp.rutas = lambda n: (H / "casos.csv", None, None, a.salida / "etiquetas_h.csv")
    a.entrega = "ronda3"
    fp.congelar(a)


def pesos(x, base):
    """Peso de cada dia etiquetado (ver 01_diseno.md). x: etiquetados con region_dia y estrato_e1."""
    w = np.ones(len(x))
    h2 = (x.bloque == "H2").to_numpy()
    w[h2] = x.loc[h2, "peso"].to_numpy(float)
    c = ((x.bloque == "C") & (x.region_dia == "B")).to_numpy()
    sin = base[base.region == "B"].estrato_e1.value_counts()
    nc = x[c].estrato_e1.value_counts()
    falta = set(sin.index) - set(nc.index)
    assert not falta, f"estratos de la region B sin casos C: {falta}"
    w[c] = x.loc[c, "estrato_e1"].map((sin.add(nc, fill_value=0)) / nc).to_numpy(float)
    assert abs(w.sum() - len(base)) < 1e-6, (w.sum(), len(base))
    return w


def wil(k, n):
    lo, hi = mc.wilson(k, n)
    return {"k": int(k), "n": int(n), "valor": k / n if n else None, "wilson_inf": lo, "wilson_sup": hi}


def analizar(a):
    etq = a.salida / "etiquetas_h.csv"
    if not etq.exists() or sha(etq) != etq.with_suffix(".sha256").read_text(encoding="utf-8").split()[0]:
        sys.exit("DETENIDO: etiquetas no congeladas o modificadas")
    clave_p = Path(a.clave) if a.clave else H / "clave_h.csv"
    if a.clave is None and sha(clave_p) != (H / "clave_h.sha256").read_text(encoding="utf-8").split()[0]:
        sys.exit("DETENIDO: la clave sellada cambio")
    e = pd.read_csv(etq, dtype=str, keep_default_na=False)
    e = e[e.veredicto != ""]
    r3 = pd.read_csv(clave_p).merge(e, on="caso_id", validate="1:1").assign(ronda="R3")
    un, base_old = gc.cargar()
    # universo con regiones fijadas ANTES de la ronda 3 (h_muestra.universo) y estrato de la union
    base = hm.universo().merge(base_old[["uid", "date", "estrato_e1"]], on=["uid", "date"], validate="1:1")
    cols = ["uid", "date", "usuario", "veredicto", "categoria", "categoria_2", "bloque", "peso", "ronda"]
    x = pd.concat([un.rename(columns={"peso_union": "peso"})[cols], r3[cols]], ignore_index=True)
    assert not x.duplicated(["uid", "date"]).any()
    x = x.merge(base[["uid", "date", "alerta", "exposicion", "publico", "usuario_con_publico", "estrato_e1", "nivel_decay"]],
                on=["uid", "date"], validate="1:1")
    x["region_dia"] = np.select([x.publico > 0, x.alerta, x.usuario_con_publico], ["censo", "alerta", "A"], "B")
    x["exposicion"] = x.exposicion.fillna(False).astype(bool)
    x["nsps"] = x.veredicto == "no_se_puede_saber"
    x["y"] = x.veredicto == "merece_revision"
    x["comp"] = x.y & ((x.categoria == COMP) | (x.categoria_2.fillna("") == COMP))
    x["w"] = pesos(x, base)
    ok = x[~x.nsps]
    al, ex, cen = ok[ok.alerta], ok[ok.exposicion], ok[ok.publico > 0]
    r = {"etiquetas_r3": {"n": len(r3), "veredictos": r3.veredicto.value_counts().to_dict(),
                          "positivos_por_bloque": r3[r3.veredicto == "merece_revision"].bloque.value_counts().to_dict()},
         "alertas_sin_etiqueta": int(base.alerta.sum() - x.alerta.sum()),
         "M1_precision_default": wil(al.y.sum(), len(al)),
         "M2_precision_3d": wil(ex.y.sum(), len(ex)),
         "M2_censo_link_publico": {k: int(v) for k, v in zip(("TP", "FP", "FN", "TN"), mc.celdas(cen.alerta.to_numpy(), cen.y.to_numpy()))},
         "M3_recall_comparticion": wil((ok.comp & ok.alerta).sum(), ok.comp.sum())}
    filas = [gc.evaluar(ok, pred="alerta", peso=p, etiqueta={"muestra": "R1+R2+R3"}) for p in (None, "w")]
    sens = x.assign(y=x.y & ~x.nsps)
    filas.append(gc.evaluar(sens, pred="alerta", peso="w", etiqueta={"muestra": "R1+R2+R3, no_se_puede_saber como negativo"}))
    filas.append(gc.evaluar(ok[ok.usuario != "U34"], pred="alerta", peso="w", etiqueta={"muestra": "R1+R2+R3 sin U34"}))
    t = pd.DataFrame(filas)
    p = t.iloc[1]
    r["M4_recall_ponderado"] = {"valor": p.recall, "boot_inf": p.recall_boot_inf, "boot_sup": p.recall_boot_sup,
                                "ancho": p.recall_boot_sup - p.recall_boot_inf}
    r["criterios"] = {"C1_precision_3d_ge_default": bool(r["M2_precision_3d"]["valor"] is not None and r["M1_precision_default"]["valor"] is not None
                                                         and r["M2_precision_3d"]["valor"] >= r["M1_precision_default"]["valor"]),
                      "C2_recall_comparticion_publicado": True,
                      "C3_ancho_ic_recall_ponderado_le_0_30": bool(r["M4_recall_ponderado"]["ancho"] <= 0.30)}
    a.salida.mkdir(parents=True, exist_ok=True)
    t.to_csv(a.salida / "matrices_r3.csv", index=False, float_format="%.4f", lineterminator="\n")
    x.drop(columns=["uid"]).to_csv(a.salida / "etiquetas_unidas_r3.csv", index=False, float_format="%.6f", lineterminator="\n")
    (a.salida / "resumen_r3.json").write_text(json.dumps(r, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    print(json.dumps(r, indent=1, ensure_ascii=False, default=float))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modo", choices=["congelar", "analizar"])
    ap.add_argument("--planilla", default=None)
    ap.add_argument("--permitir-incompletos", action="store_true")
    ap.add_argument("--clave", default=None, help="solo para probar con una clave de juguete")
    ap.add_argument("--salida", type=Path, default=OUT, help="solo para pruebas: carpeta distinta de la del repo")
    a = ap.parse_args()
    {"congelar": congelar, "analizar": analizar}[a.modo](a)

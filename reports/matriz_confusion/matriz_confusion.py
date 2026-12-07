"""Matriz de confusion del detector contra la revision de la analista.

Uso (desde la raiz del repo):
  python reports/matriz_confusion/matriz_confusion.py congelar   # pasos 1-2, no lee la clave
  python reports/matriz_confusion/matriz_confusion.py matriz     # pasos 3-6, despues del commit de congelado
"""
import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
SALIDA = Path(__file__).resolve().parent
REVISION = RAIZ / "planilla_revision_analista.csv"
ORIGINAL = RAIZ / "docs/etiquetado/planilla_analista.csv"
CLAVE = RAIZ / "docs/etiquetado/clave.csv"
FINALES = SALIDA / "etiquetas_finales.csv"
FINALES_SHA = SALIDA / "etiquetas_finales.sha256"

N_CASOS = 403
ALERTAS_ESPERADAS = 163
VEREDICTOS = {"merece_revision", "no_merece", "no_se_puede_saber"}
CATEGORIAS = {
    "descarga_masiva", "borrado_masivo", "comparticion_externa", "permisos_admin", "fallos_login",
    "horario_atipico", "recursos_nuevos", "volumen_atipico", "automatizacion", "ninguna",
}
COLS_PROPUESTA = ["veredicto", "categoria", "categoria_2", "severidad", "confianza", "motivo", "evidencia"]


def detener(msg):
    sys.exit(f"DETENIDO: {msg}")


def leer(path):
    return pd.read_csv(path, encoding="utf-8-sig", dtype=str, keep_default_na=False)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validar():
    rev, ori = leer(REVISION), leer(ORIGINAL)
    for nombre, df in (("revision", rev), ("original", ori)):
        if len(df) != N_CASOS or df.caso_id.nunique() != N_CASOS:
            detener(f"{nombre}: {len(df)} filas, {df.caso_id.nunique()} caso_id unicos (esperado {N_CASOS})")
    if set(rev.caso_id) != set(ori.caso_id):
        detener(f"caso_id distintos: solo revision {sorted(set(rev.caso_id) - set(ori.caso_id))}, "
                f"solo original {sorted(set(ori.caso_id) - set(rev.caso_id))}")
    faltan = [c for c in COLS_PROPUESTA + ["usuario", "fecha", "analista_confirma", "veredicto_analista",
                                           "categoria_analista", "comentario"] if c not in rev.columns]
    if faltan:
        detener(f"faltan columnas en la revision: {faltan}")
    r, o = rev.set_index("caso_id"), ori.set_index("caso_id").loc[rev.caso_id]
    for c in COLS_PROPUESTA + ["usuario", "fecha"]:
        dif = r.index[r[c] != o[c]].tolist()
        if dif:
            detener(f"columna {c} cambio respecto de la planilla original en {len(dif)} casos: {dif[:20]}")
    errores = []
    errores += [f"{i} veredicto={v!r}" for i, v in r.veredicto.items() if v not in VEREDICTOS]
    errores += [f"{i} categoria={v!r}" for i, v in r.categoria.items() if v not in CATEGORIAS]
    errores += [f"{i} categoria_2={v!r}" for i, v in r.categoria_2.items() if v and v not in CATEGORIAS]
    errores += [f"{i} analista_confirma={v!r}" for i, v in r.analista_confirma.items() if v not in {"si", "no", ""}]
    errores += [f"{i} veredicto_analista={v!r}" for i, v in r.veredicto_analista.items() if v and v not in VEREDICTOS]
    errores += [f"{i} categoria_analista={v!r}" for i, v in r.categoria_analista.items() if v and v not in CATEGORIAS]
    no = r[r.analista_confirma == "no"]
    errores += [f"{i} analista_confirma=no sin veredicto/categoria del analista" for i, x in no.iterrows()
                if not x.veredicto_analista or not x.categoria_analista]
    if errores:
        detener("valores fuera de dominio:\n  " + "\n  ".join(errores))
    return rev


def congelar():
    rev = validar()
    conf = rev.analista_confirma
    origen = np.select([conf == "si", conf == "no"], ["confirmada", "corregida"], "no_revisada")
    corr = conf == "no"
    fin = pd.DataFrame({
        "caso_id": rev.caso_id,
        "veredicto_final": rev.veredicto.where(~corr, rev.veredicto_analista),
        "categoria_final": rev.categoria.where(~corr, rev.categoria_analista),
        "origen": origen,
    })
    SALIDA.mkdir(parents=True, exist_ok=True)
    fin.to_csv(FINALES, index=False, lineterminator="\n", encoding="utf-8")
    h = sha256(FINALES)
    FINALES_SHA.write_text(f"{h}  etiquetas_finales.csv\n", encoding="utf-8")
    c = fin.origen.value_counts()
    print(f"revisados={int((conf != '').sum())} confirmados={c.get('confirmada', 0)} "
          f"corregidos={c.get('corregida', 0)} no_revisados={c.get('no_revisada', 0)}")
    print("veredicto_final:", fin.veredicto_final.value_counts().to_dict())
    print("sha256", h)


if __name__ == "__main__":
    {"congelar": congelar}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()

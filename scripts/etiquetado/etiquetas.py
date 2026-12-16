"""Lectura de las etiquetas de CLUE DEV desde docs/etiquetado/etiquetas_finales.csv, la única fuente de etiquetas.

Cada función devuelve la vista que usan los scripts de análisis:

- provisionales(): etiquetado provisional (caso_id, veredicto, categoria, categoria_2, severidad, confianza, motivo, evidencia).
- finales_r1(): etiqueta validada de la ronda 1 (caso_id, veredicto_final, categoria_final, origen).
- planilla_r1(): etiqueta provisional de la ronda 1 con el comentario de la revisión.
- ronda(r): etiquetas de una ronda (R3, R4 o R5) con el formato de la planilla de esa ronda.
- entrega_r2(n): etiquetas de la entrega n de la ronda 2 (1: ids R…, con los 40 repetidos; 2: ids S…).
- unidas_r3() / unidas_r4(): unión de rondas con el diseño de muestra (pesos y alertas) de reports/evaluacion_comparticion/.

Los kwargs se pasan a pandas.read_csv, así cada script recibe los tipos que esperaba.
"""
import io
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
ARCHIVO = REPO / "docs" / "etiquetado" / "etiquetas_finales.csv"
DISENO = REPO / "reports" / "evaluacion_comparticion"
COMP = "comparticion_externa"
PLANILLA = ["veredicto", "categoria", "categoria_2", "severidad", "confianza", "comentario"]


def todas():
    return pd.read_csv(ARCHIVO, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def _releer(df, **kw):
    return pd.read_csv(io.StringIO(df.to_csv(index=False)), **kw)


def _ronda(r):
    e = todas()
    return e[e.ronda == r]


def provisionales(**kw):
    e = _ronda("R1")
    cols = {c: c[: -len("_provisional")] for c in e.columns if c.endswith("_provisional")}
    return _releer(e[["caso_id", *cols]].rename(columns=cols), **kw)


def finales_r1(**kw):
    e = _ronda("R1")[["caso_id", "veredicto", "categoria", "revision"]]
    return _releer(e.rename(columns={"veredicto": "veredicto_final", "categoria": "categoria_final", "revision": "origen"}), **kw)


def planilla_r1(**kw):
    e = _ronda("R1")
    cols = {c + "_provisional": c for c in ["veredicto", "categoria", "categoria_2", "severidad", "confianza", "motivo", "evidencia"]}
    return _releer(e[["caso_id", "usuario", "fecha", *cols, "comentario"]].rename(columns=cols), **kw)


def ronda(r, **kw):
    return _releer(_ronda(r)[["caso_id", "usuario", "fecha", *PLANILLA]], **kw)


def entrega_r2(n, **kw):
    e = _ronda("R2")
    e = e[e.caso_id.str.startswith("R" if n == 1 else "S")][["caso_id", *PLANILLA]]
    if n == 1:
        rep = _ronda("R1")
        rep = rep[rep.repeticion_caso_id != ""]
        rep = rep[["repeticion_caso_id", *("repeticion_" + c for c in PLANILLA)]]
        rep.columns = ["caso_id", *PLANILLA]
        e = pd.concat([e, rep])
    return _releer(e.sort_values("caso_id"), **kw)


def _union(archivo, rondas, orden):
    d = pd.read_csv(DISENO / archivo)
    e = todas()
    e = e[e.ronda.isin(rondas)][["usuario", "fecha", "veredicto", "categoria", "categoria_2"]].rename(columns={"fecha": "date"})
    x = d.merge(_releer(e), on=["usuario", "date"], how="left", validate="1:1")
    x["nsps"] = x.veredicto == "no_se_puede_saber"
    x["y"] = x.veredicto == "merece_revision"
    x["comp"] = x.y & ((x.categoria == COMP) | (x.categoria_2.fillna("") == COMP))
    return x[orden]


def unidas_r3():
    return _union("diseno_muestra_r3.csv", ["R1", "R2", "R3"],
                  ["date", "usuario", "veredicto", "categoria", "categoria_2", "bloque", "peso", "ronda", "alerta", "exposicion",
                   "publico", "usuario_con_publico", "estrato_e1", "nivel_decay", "region_dia", "nsps", "y", "comp", "w"])


def unidas_r4():
    return _union("diseno_muestra_r4.csv", ["R1", "R2", "R3", "R4"],
                  ["date", "usuario", "y", "nsps", "veredicto", "categoria", "categoria_2", "ronda", "w4", "alerta",
                   "hibrido_decay", "risk_iso"])

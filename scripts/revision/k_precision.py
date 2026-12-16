"""Fase A del análisis del 09/12: precision del default (preregistrada).

    python scripts/revision/k_precision.py
Escribe reports/evaluacion_comparticion/k_*.csv y k_resumen.json. No cambia nada del default.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "etiquetado"))
import etiquetas  # noqa: E402


AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import g_consolidar  # noqa: E402
import j_puntos  # noqa: E402

REPO = AQUI.parents[1]
OUT = REPO / "reports/evaluacion_comparticion"
EV = REPO / "data/sandbox/20261111/etiquetado/eventos_dev.parquet"
BANDA_ALTO = (70.0, 90.0)
TIPOS_LDAP_LOGIN = {"admin_settings_changed", "login_successful", "login_attempt", "login_failed", "logout_occured"}


def _vacio(serie):
    return serie.isna() | (serie.astype(str).str.strip().isin(["", "None", "nan"]))


def mascara_a1(s):
    return ((s.nivel_decay == "alto")
            & (s.hibrido_decay >= BANDA_ALTO[0]) & (s.hibrido_decay < BANDA_ALTO[1])
            & ~s.anom_iso.astype(bool)
            & _vacio(s.exposicion) & _vacio(s.pais_nuevo)
            & (s.nivel_decay == s.nivel_decay_sin_puerta))


def motivo_j(s):
    """La misma clasificacion de j_puntos.punto2 (2c)."""
    a = s.alerta
    score_alto = s.hibrido_decay >= 70
    m = pd.Series(None, index=s.index, dtype=object)
    m[a & (s.nivel_decay == "critico")] = "critico"
    alto = a & (s.nivel_decay == "alto")
    m[alto & score_alto] = "alto por score"
    m[alto & ~score_alto & ~_vacio(s.exposicion)] = "alto por exposicion (3d)"
    m[alto & ~score_alto & _vacio(s.exposicion) & s.anom_iso.astype(bool)] = "alto por piso anom_iso"
    m[alto & m.isna()] = "alto otro"
    return m


def solo_ldap_login(s):
    ev = pd.read_parquet(EV, columns=["uid", "time", "type"])
    ev["date"] = ev["time"].dt.strftime("%Y-%m-%d")
    tipos = ev.groupby(["uid", "date"])["type"].agg(lambda t: set(t) <= TIPOS_LDAP_LOGIN).rename("solo_ldap_login").reset_index()
    return s.merge(tipos, on=["uid", "date"], how="left").fillna({"solo_ldap_login": False})


def resumen_pred(s, pred):
    """Precision estricta (todas las alertas en el denominador) y matriz sobre las etiquetadas."""
    m = j_puntos.matriz(s, pred)
    alertas = int(s[pred].sum())
    m["precision_estricta"] = round(m["TP"] / alertas, 3) if alertas else None
    m["dias_usuario_alerta"] = alertas
    m["usuarios_con_alerta"] = int(s.loc[s[pred], "uid"].nunique())
    return m


def evaluar(s, pred, peso):
    lab = s[s.etiquetado].copy()
    return g_consolidar.evaluar(lab, pred=pred, y="y", peso=peso, etiqueta={"pred": pred})


def con_r4(s):
    """Sensibilidad: etiquetas R1-R4 con peso w4 (no decide nada)."""
    e = etiquetas.unidas_r4()
    e = e[~e.nsps.astype(bool)]
    base = s.drop(columns=["y", "w", "etiquetado", "categoria", "categoria_2", "veredicto"])
    d = base.merge(e[["usuario", "date", "y", "w4"]], on=["usuario", "date"], how="left")
    d["etiquetado"] = d.y.notna()
    d["y"] = d.y.astype("boolean").fillna(False).astype(bool)
    return d


def main():
    s = j_puntos.datos()
    s = solo_ldap_login(s)
    s["motivo"] = motivo_j(s)
    s["a1"] = mascara_a1(s)
    assert not (s.a1 & (s.nivel_decay == "critico")).any()
    s["pred_default"] = s.alerta
    s["pred_a1"] = s.alerta & ~s.a1

    piso = s.motivo == "alto por piso anom_iso"
    sub = {"A2-1 solo ldap/login": piso & s.solo_ldap_login,
           "A2-2 hibrido_decay < 30": piso & (s.hibrido_decay < 30),
           "A2-3 n_events <= 20": piso & (s.n_events <= 20)}
    for k, m in sub.items():
        s["pred_" + k] = s.alerta & ~m

    res = {"definicion_a1": "nivel alto, 70 <= hibrido_decay < 90, sin anom_iso, sin exposicion, sin pais nuevo, sin D1",
           "alto_por_score_j_puntos": int((s.motivo == "alto por score").sum()),
           "a1_dias": int(s.a1.sum()),
           "a1_dentro_de_alto_por_score_j": int((s.a1 & (s.motivo == "alto por score")).sum()),
           "motivos": s[s.alerta].motivo.value_counts().to_dict()}

    preds = {"default": "pred_default", "A1": "pred_a1", **{k: "pred_" + k for k in sub}}
    filas, mats = [], {}
    for nombre, col in preds.items():
        m = resumen_pred(s, col)
        quitadas = s.alerta & ~s[col]
        m["alertas_quitadas"] = int(quitadas.sum())
        m["tp_perdidos"] = int((quitadas & s.etiquetado & s.y).sum())
        m["quitadas_sin_etiqueta"] = int((quitadas & ~s.etiquetado).sum())
        mats[nombre] = m
        for peso in (None, "w"):
            filas.append({"variante": nombre, **evaluar(s, col, peso)})
    pd.DataFrame(filas).to_csv(OUT / "k_matrices.csv", index=False, float_format="%.4f")
    res["matrices"] = mats

    a1 = mats["A1"]
    res["C-A1"] = {"tp_perdidos": a1["tp_perdidos"], "pasa": a1["tp_perdidos"] == 0}
    res["C-A2"] = {"precision_estricta": a1["precision_estricta"], "precision_etiquetadas": a1["precision"],
                   "pasa": a1["precision_estricta"] is not None and a1["precision_estricta"] >= 0.25}
    res["A2"] = {k: {"alertas_quitadas": mats[k]["alertas_quitadas"], "tp_perdidos": mats[k]["tp_perdidos"],
                     "precision_estricta": mats[k]["precision_estricta"],
                     "cumple_C-A1_y_C-A2": mats[k]["tp_perdidos"] == 0 and (mats[k]["precision_estricta"] or 0) >= 0.25}
                 for k in sub}

    cols = ["usuario", "date", "nivel_decay", "hibrido_decay", "risk_iso", "anom_iso", "n_events", "motivo",
            "a1", "solo_ldap_login", "etiquetado", "y", "veredicto", "categoria", "categoria_2"]
    s[s.alerta].sort_values(["motivo", "usuario", "date"])[cols].to_csv(OUT / "k_alertas.csv", index=False)
    s[s.a1][cols].to_csv(OUT / "k_a1_quitadas.csv", index=False)

    d4 = con_r4(s)
    sens = {}
    for nombre, col in (("default", "pred_default"), ("A1", "pred_a1")):
        m = j_puntos.matriz(d4.assign(w=d4.w4), col)
        sens[nombre] = m
        sens[nombre + "_w4"] = {k: v for k, v in evaluar(d4, col, "w4").items() if not k.endswith(("_inf", "_sup"))}
    res["sensibilidad_r4"] = sens

    (OUT / "k_resumen.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()

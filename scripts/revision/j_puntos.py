"""Puntos 1, 2 y 3 del análisis del 08/12 (preregistrados).

    python scripts/revision/j_puntos.py
Escribe reports/evaluacion_comparticion/j_*.csv y j_resumen.json. No cambia nada del default.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "etiquetado"))
import etiquetas  # noqa: E402


REPO = Path(__file__).resolve().parents[2]
R1 = REPO / "data/sandbox/20261111/etiquetado"
OUT = REPO / "reports/evaluacion_comparticion"
ALERTA = ["alto", "critico"]
FN_U37 = {"2022-01-24", "2022-09-12", "2022-09-08"}


def datos():
    s = pd.read_parquet(REPO / "data/benchmark/ampliado/scores_impl_3d.parquet")
    assert s["dev"].all() and not s["holdout"].any() and len(s) == 6132
    mapa = pd.read_csv(R1 / "mapa_uid.csv")
    s["usuario"] = s.uid.map(dict(zip(mapa.uid, mapa.usuario)))
    e = etiquetas.unidas_r3()
    e = e[e.veredicto != "no_se_puede_saber"]
    s = s.merge(e[["usuario", "date", "y", "w", "categoria", "categoria_2", "veredicto"]], on=["usuario", "date"], how="left")
    s["etiquetado"] = s.y.notna()
    s["y"] = s.y.astype("boolean").fillna(False).astype(bool)
    s["alerta"] = s.nivel_decay.isin(ALERTA)
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import h_muestra
    s = s.merge(h_muestra.dias_publico(), on=["uid", "date"], how="left").fillna({"publico": 0})
    return s


def matriz(df, pred):
    lab = df[df.etiquetado]
    p, y, w = lab[pred].astype(bool), lab.y, lab.w
    tp, fp, fn = int((p & y).sum()), int((p & ~y).sum()), int((~p & y).sum())
    tn = int((~p & ~y).sum())
    return {"TP": tp, "FP": fp, "FN": fn, "TN": tn, "alertas": int(df[pred].sum()), "alertas_sin_etiqueta": int((df[pred] & ~df.etiquetado).sum()),
            "precision": round(tp / (tp + fp), 3) if tp + fp else None, "recall": round(tp / (tp + fn), 3) if tp + fn else None,
            "recall_ponderado": round(float((w * (p & y)).sum() / (w * y).sum()), 3) if y.any() else None}


# ---------- punto 1 ----------
def regla_u37(s, min_rutas=100, max_dias_previos=2):
    ev = pd.read_parquet(R1 / "eventos_dev.parquet", columns=["uid", "time", "type", "path", "params"])
    ev["date"] = ev["time"].dt.strftime("%Y-%m-%d")
    filas = []
    for uid, g in ev.groupby("uid"):
        sl = g[g.type == "shared_link"]
        if sl.empty:
            continue
        prim = g.dropna(subset=["path"]).groupby("path")["date"].min()
        dias_sl = sorted(sl.date.unique())
        for _, r in sl.iterrows():
            try:
                q = json.loads(r.params) if r.params else {}
            except ValueError:
                q = {}
            destino = q.get("fileTarget") or q.get("path")
            if not isinstance(destino, str) or not destino.strip("/"):
                continue
            ultimo = "/" + destino.strip("/").split("/")[-1]
            previas = prim[prim < r.date].index.to_series().astype(str)
            n = int((previas.str.endswith(ultimo) | previas.str.contains(ultimo + "/", regex=False)).sum())
            filas.append({"uid": uid, "date": r.date, "rutas_previas": n, "dias_previos_sl": sum(d < r.date for d in dias_sl)})
    f = pd.DataFrame(filas).groupby(["uid", "date"]).agg(rutas_previas=("rutas_previas", "max"),
                                                         dias_previos_sl=("dias_previos_sl", "min")).reset_index()
    return f


def punto1(s):
    f = regla_u37(s)
    s = s.merge(f, on=["uid", "date"], how="left")
    res = {"base": matriz(s, "alerta")}
    variantes = {}
    for mr in (50, 100, 200):
        for md in (0, 2, 5):
            col = f"r_{mr}_{md}"
            s[col] = (s.rutas_previas >= mr) & (s.dias_previos_sl <= md)
            s[col + "_pred"] = s.alerta | s[col]
            m = matriz(s, col + "_pred")
            m["alertas_nuevas"] = int((s[col] & ~s.alerta).sum())
            u37 = s[(s.usuario == "U37") & s.date.isin(FN_U37)]
            m["fn_u37_recuperados"] = int(u37[col].sum())
            comp = s[s.etiquetado & s.y & ((s.categoria == "comparticion_externa") | (s.categoria_2 == "comparticion_externa"))]
            m["recall_comparticion"] = f"{int(comp[col + '_pred'].sum())}/{len(comp)}"
            variantes[f"rutas>={mr}, dias_previos<={md}"] = m
    res["variantes"] = variantes
    principal = variantes["rutas>=100, dias_previos<=2"]
    res["principal"] = principal
    res["C-a"] = principal["alertas_nuevas"] <= 10
    res["C-b"] = principal["fn_u37_recuperados"] >= 2
    s[s.r_100_2 | (s.usuario == "U37") & s.date.isin(FN_U37)][["usuario", "date", "rutas_previas", "dias_previos_sl", "alerta", "y", "categoria"]] \
        .to_csv(OUT / "j1_regla_u37_dias.csv", index=False)
    return res


# ---------- punto 2 ----------
def punto2(s):
    es_comp = (s.categoria == "comparticion_externa") | (s.categoria_2 == "comparticion_externa")
    res = {"2a": {"completa": matriz(s, "alerta"),
                  "sin_casos_comparticion": matriz(s[~(s.etiquetado & es_comp)], "alerta"),
                  "solo_dias_sin_link_publico": matriz(s[s.publico == 0], "alerta")}}
    users = sorted(set(s.loc[s.etiquetado & (s.y | s.alerta), "usuario"]))
    louo = []
    for u in users:
        m = matriz(s[s.usuario != u], "alerta")
        louo.append({"sin_usuario": u, "positivos_usuario": int((s.etiquetado & s.y & (s.usuario == u)).sum()),
                     "alertas_usuario": int((s.alerta & (s.usuario == u)).sum()), **m})
    lo = pd.DataFrame(louo)
    lo.to_csv(OUT / "j2_por_usuario.csv", index=False)
    res["2b"] = {"recall_min": float(lo.recall.min()), "recall_max": float(lo.recall.max()),
                 "precision_min": float(lo.precision.min()), "precision_max": float(lo.precision.max()),
                 "recall_ponderado_min": float(lo.recall_ponderado.min()), "recall_ponderado_max": float(lo.recall_ponderado.max()),
                 "mas_influyentes_recall": lo.assign(d=(lo.recall - matriz(s, "alerta")["recall"]).abs()).nlargest(3, "d")[["sin_usuario", "recall", "recall_ponderado", "positivos_usuario"]].to_dict("records")}
    a = s[s.alerta].copy()
    a["score_alto"] = a.hibrido_decay >= 70
    a["score_critico"] = a.hibrido_decay >= 90
    a["piso_anom_iso"] = a.anom_iso.astype(bool) & ~a.score_alto
    a["exposicion_3d"] = a.exposicion.astype(bool)
    a["pais_nuevo_regla"] = a.pais_nuevo.astype(bool)
    def motivo(r):
        if r.nivel_decay == "critico":
            return "critico por score" if r.score_critico else ("critico por pais nuevo" if r.pais_nuevo_regla else "critico otro")
        if r.score_alto:
            return "alto por score"
        if r.exposicion_3d:
            return "alto por exposicion (3d)"
        if r.piso_anom_iso:
            return "alto por piso anom_iso"
        if r.pais_nuevo_regla:
            return "alto por pais nuevo"
        return "alto otro"
    a["motivo"] = a.apply(motivo, axis=1)
    tab = a.groupby("motivo").agg(alertas=("uid", "size"), TP=("y", lambda x: int((x & a.loc[x.index, "etiquetado"]).sum())),
                                  etiquetadas=("etiquetado", "sum")).reset_index()
    tab.to_csv(OUT / "j2_motivo_alertas.csv", index=False)
    res["2c"] = tab.to_dict("records")
    return res


# ---------- punto 3 ----------
def punto3(s):
    res = {}
    for col in ("hibrido_decay", "risk_iso"):
        r = s.sort_values([col, "uid", "date"], ascending=[False, True, True]).reset_index(drop=True)
        glob = {}
        for k in (25, 50, 65, 100):
            top = r.head(k)
            glob[f"K={k}"] = {"precision": round(float(top.y.sum() / k), 3), "TP": int(top.y.sum()),
                               "etiquetados": round(float(top.etiquetado.mean()), 3)}
        dia = {}
        for k in (1, 2):
            top = s.sort_values(col, ascending=False).groupby("date").head(k)
            dia[f"k={k}/dia"] = {"precision": round(float(top.y.mean()), 4), "TP": int(top.y.sum()), "revisados": len(top),
                                 "etiquetados": round(float(top.etiquetado.mean()), 3)}
        res[col] = {"global": glob, "por_dia": dia}
    res["dias_calendario"] = int(s.date.nunique())
    return res


def main():
    s = datos()
    resumen = {"punto1": punto1(s), "punto2": punto2(s), "punto3": punto3(s)}
    (OUT / "j_resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(resumen, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()

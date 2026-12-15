"""G, fase B: tabla unida de etiquetas (ronda 1 + entregas 1 y 2 de la ronda 2) y matriz consolidada del vigente.

Pesos de la union (estiman los 6.132 usuario-dias DEV post-corte):
- ronda 1 (403): peso 1 (censo de esos dias; su diseño original solo se usa para la matriz de la ronda 1 sola);
- entrega 1, bloques A y B, y entrega 2, bloques E, F y G: peso 1 (incluidos con certeza o ya etiquetados);
- entrega 1, bloque C: N_h' / n_h, donde N_h' es el estrato original menos los dias que despues entraron en la entrega 2;
- los 40 repetidos (bloque D) no estiman: cuentan con su etiqueta de la ronda 1 (sensibilidad: con la ciega de la ronda 2).

Escribe data/sandbox/20261207/g/etiquetas_unidas.parquet (con uid) y reports/revision_modelos/g/ (sin uid).

    python scripts/revision/g_consolidar.py
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "reports/matriz_confusion"))
import matriz_confusion as mc  # noqa: E402

OUT = REPO / "reports/revision_modelos/g"
SB = REPO / "data/sandbox/20261207/g"
F = REPO / "reports/revision_modelos/f"
B = REPO / "data/benchmark/ampliado"
A = ["alto", "critico"]
VARS = ["vigente", "D1", "D1b", "D2", "D3", "D4", "D5"]
SEMILLA, REPLICAS = 20261207, 2000
SHAS = {REPO / "reports/matriz_confusion/etiquetas_finales.csv": "cbb8e5cc", F / "etiquetas_e1.csv": "bc215fdc",
        F / "etiquetas_e2.csv": "9ab99766", REPO / "data/sandbox/20261207/f1/clave_f1.csv": "7b3db671",
        REPO / "data/sandbox/20261207/f2/clave_f2.csv": "db589f8c"}


def cargar():
    for p, h in SHAS.items():
        assert hashlib.sha256(p.read_bytes()).hexdigest().startswith(h), p
    vig = pd.read_parquet(B / "scores_rev_vigente.parquet")
    al = pd.read_parquet(REPO / "data/sandbox/20261207/d/alertas_variantes.parquet")[["uid", "date"] + VARS]
    vig["alerta"] = vig.nivel_decay.isin(A)
    con_alertas = set(vig.loc[vig.alerta, "uid"])
    vig["estrato_e1"] = pd.Series(np.where(vig.uid.isin(con_alertas), "usuario_con_alertas", "usuario_sin_alertas"), index=vig.index) + "/" + vig.nivel_decay
    # componente que produce la alerta (como b1_clave_vigente.py, con el piso separado del umbral)
    dia_alerta = vig.nivel.isin(A)
    vig["componente"] = np.select([~vig.alerta, vig.get("pais_nuevo", pd.Series(index=vig.index)).notna(), ~dia_alerta,
                                   vig.anom_iso & (vig.hibrido < 70)], ["", "ubicacion", "arrastre_decaimiento", "piso_anomalia"],
                                  "umbral_dia")
    base = vig[["uid", "date", "nivel", "nivel_decay", "hibrido", "hibrido_decay", "risk_iso", "anom_iso", "componente",
                "estrato_e1"]].merge(al, on=["uid", "date"], validate="1:1")

    r1 = pd.read_csv(REPO / "data/sandbox/20261207/clave_vigente.csv")[["caso_id", "usuario", "uid", "date", "estrato", "peso"]]
    r1 = r1.merge(pd.read_csv(REPO / "reports/matriz_confusion/etiquetas_finales.csv"), on="caso_id", validate="1:1")
    plan = pd.read_csv(REPO / "planilla_revision_analista.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False)
    r1 = r1.merge(plan[["caso_id", "comentario"]], on="caso_id", how="left")
    r1 = r1.rename(columns={"veredicto_final": "veredicto", "categoria_final": "categoria", "peso": "peso_diseno"})
    r1["ronda"], r1["bloque"], r1["confianza"] = "R1", "R1:" + r1.estrato.str.replace("usuario_", "", regex=False), np.nan

    k1 = pd.read_csv(REPO / "data/sandbox/20261207/f1/clave_f1.csv")
    e1 = pd.read_csv(F / "etiquetas_e1.csv", dtype=str, keep_default_na=False)
    k2 = pd.read_csv(REPO / "data/sandbox/20261207/f2/clave_f2.csv")
    e2 = pd.read_csv(F / "etiquetas_e2.csv", dtype=str, keep_default_na=False)
    cols = ["caso_id", "usuario", "uid", "date", "bloque", "scorers", "estrato", "peso", "caso_r1", "veredicto", "categoria",
            "categoria_2", "severidad", "confianza", "comentario"]
    r2 = pd.concat([k1.merge(e1, on="caso_id", validate="1:1").assign(entrega=1),
                    k2.merge(e2, on="caso_id", validate="1:1").assign(entrega=2)], ignore_index=True)
    r2 = r2[[c for c in cols if c in r2] + ["entrega"]].rename(columns={"peso": "peso_diseno"})
    r2["ronda"], r2["confianza"] = "R2", r2.confianza.astype(float)

    rep = r2[r2.bloque == "D"][["caso_r1", "veredicto", "categoria", "confianza", "comentario", "caso_id"]].rename(
        columns={"caso_r1": "caso_id", "caso_id": "caso_r2", "veredicto": "veredicto_r2", "categoria": "categoria_r2",
                 "confianza": "confianza_r2", "comentario": "comentario_r2"})
    r1 = r1.merge(rep, on="caso_id", how="left")
    u = pd.concat([r1, r2[r2.bloque != "D"]], ignore_index=True)
    u = u.merge(base, on=["uid", "date"], how="left", validate="1:1")
    assert u.vigente.notna().all() and not u.duplicated(["uid", "date"]).any() and len(u) == 403 + 460 + 100

    # pesos de la union
    u["peso_union"] = 1.0
    pool = base[~base.set_index(["uid", "date"]).index.isin(r1.set_index(["uid", "date"]).index)]
    e1ab = u[(u.ronda == "R2") & u.bloque.isin(["A", "B"])]
    pool = pool[~pool.set_index(["uid", "date"]).index.isin(e1ab.set_index(["uid", "date"]).index)]
    Nh = pool.estrato_e1.value_counts()
    c = u[u.bloque == "C"]
    nh = c.estrato.value_counts()
    assert np.allclose(c.peso_diseno, c.estrato.map(Nh / nh)), "los pesos del bloque C no se reconstruyen"
    e2 = u[(u.ronda == "R2") & (u.entrega == 2)]
    Nh2 = Nh.sub(e2.estrato_e1.value_counts(), fill_value=0)
    u.loc[c.index, "peso_union"] = c.estrato.map(Nh2 / nh)
    assert abs(u.peso_union.sum() - len(base)) < 1e-6, u.peso_union.sum()
    u["y"] = u.veredicto == "merece_revision"
    u["y_r2ciega"] = np.where(u.veredicto_r2.notna(), u.veredicto_r2 == "merece_revision", u.y)
    u["nsps"] = u.veredicto == "no_se_puede_saber"
    u["pooling"] = u.bloque.isin(["A", "B", "E", "F", "R1:alerta"])
    return u, base


def cel(pred, y, w):
    return mc.celdas(pred, y, w)


def mets(tp, fp, fn, tn):
    d = lambda a, b: a / b if b else np.nan  # noqa: E731
    den = np.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    return {"precision": d(tp, tp + fp), "recall": d(tp, tp + fn), "specificity": d(tn, tn + fp),
            "f1": d(2 * tp, 2 * tp + fp + fn), "mcc": d(tp * tn - fp * fn, den), "fpr": d(fp, fp + tn)}


def evaluar(d, pred="vigente", y="y", peso=None, etiqueta=None):
    """Celdas, metricas, Wilson (sin ponderar) y bootstrap por usuario (2000 replicas)."""
    p, r = d[pred].to_numpy(bool), d[y].to_numpy(bool)
    w = np.ones(len(d)) if peso is None else d[peso].to_numpy(float)
    c = cel(p, r, w)
    m = mets(*c)
    fila = {**(etiqueta or {}), "ponderacion": peso or "sin_ponderar", "n": len(d), "usuarios": d.usuario.nunique(),
            "positivos": int(r.sum()), "TP": c[0], "FP": c[1], "FN": c[2], "TN": c[3], **m}
    if peso is None:
        for k, (a, b) in {"precision": (c[0], c[0] + c[1]), "recall": (c[0], c[0] + c[2]), "specificity": (c[3], c[3] + c[1])}.items():
            fila[f"{k}_wilson_inf"], fila[f"{k}_wilson_sup"] = mc.wilson(a, b)
    us, idx = np.unique(d.usuario.to_numpy(), return_inverse=True)
    pu = np.zeros((len(us), 4))
    for j, mk in enumerate((p & r, p & ~r, ~p & r, ~p & ~r)):
        np.add.at(pu[:, j], idx[mk], w[mk])
    rng = np.random.default_rng(SEMILLA)
    bs = {k: [] for k in m}
    for _ in range(REPLICAS):
        for k, v in mets(*pu[rng.integers(0, len(us), len(us))].sum(0)).items():
            bs[k].append(v)
    for k, v in bs.items():
        v = np.asarray(v, float)
        v = v[~np.isnan(v)]
        fila[f"{k}_boot_inf"], fila[f"{k}_boot_sup"] = (np.percentile(v, 2.5), np.percentile(v, 97.5)) if len(v) else (np.nan, np.nan)
    return fila


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    SB.mkdir(parents=True, exist_ok=True)
    u, base = cargar()
    u.to_parquet(SB / "etiquetas_unidas.parquet", index=False)
    u.drop(columns=["uid"]).to_csv(OUT / "etiquetas_unidas.csv", index=False, lineterminator="\n", float_format="%.6f")
    ok = u[~u.nsps]
    r1, r2 = ok[ok.ronda == "R1"], ok[ok.ronda == "R2"]
    e1, e2 = r2[r2.entrega == 1], r2[r2.entrega == 2]
    filas = []
    for nombre, d, pesos in (("R1", r1, [None, "peso_diseno"]), ("R2 entrega 1 (A+B+C)", e1, [None, "peso_diseno"]),
                             ("R2 entrega 2 (E+F+G)", e2, [None]), ("R2 (las dos entregas)", r2, [None, "peso_union"]),
                             ("R1 ∪ R2", ok, [None, "peso_union"])):
        for p in pesos:
            filas.append(evaluar(d, peso=p, etiqueta={"muestra": nombre}))
    r1c = filas[0]
    assert (r1c["TP"], r1c["FP"], r1c["FN"], r1c["TN"]) == (11, 94, 3, 295), "no reproduce la ronda 1 del vigente"
    # recall y precision por bloque: pooling (scores altos o alertas) contra aleatorio (scores bajos)
    for nombre, d in (("union: pooling/alertas", ok[ok.pooling]), ("union: aleatorio y estratos de no alerta", ok[~ok.pooling]),
                      ("R2: pooling (A, B, E, F)", r2[r2.pooling]), ("R2: aleatorio (C, G)", r2[~r2.pooling])):
        filas += [evaluar(d, peso=p, etiqueta={"muestra": nombre}) for p in (None, "peso_union")]
    # sensibilidad
    sens = [("no_se_puede_saber como negativo", u.assign(y=u.y & ~u.nsps), "y"),
            ("positivos con confianza 1 excluidos", ok[~(ok.y & (ok.confianza == 1))], "y"),
            ("repetidos con la etiqueta ciega de la ronda 2", ok, "y_r2ciega"),
            ("sin U34", ok[ok.usuario != "U34"], "y")]
    for nombre, d, y in sens:
        filas += [evaluar(d, y=y, peso=p, etiqueta={"muestra": f"R1 ∪ R2, {nombre}"}) for p in (None, "peso_union")]
    t = pd.DataFrame(filas)
    t.to_csv(OUT / "matrices_vigente.csv", index=False, float_format="%.4f", lineterminator="\n")
    # concentracion
    conc = {}
    for nombre, mk in (("FP", ok.vigente & ~ok.y), ("casos", np.ones(len(ok), bool)), ("positivos", ok.y), ("FN", ~ok.vigente & ok.y)):
        vc = ok[mk].usuario.value_counts()
        conc[nombre] = {"n": int(mk.sum()), "usuarios": int(len(vc)), "top5_share": float(vc.head(5).sum() / max(vc.sum(), 1)),
                        "top5": vc.head(5).to_dict()}
    # score continuo
    pr = {}
    for nombre, d, w in (("R1 ∪ R2", ok, "peso_union"), ("R2", r2, "peso_union"), ("R1", r1, "peso_diseno")):
        pr[nombre] = {"positivos": int(d.y.sum()), "prevalencia_muestra": float(d.y.mean()),
                      "pr_auc": float(average_precision_score(d.y, d.hibrido_decay)),
                      "pr_auc_pond": float(average_precision_score(d.y, d.hibrido_decay, sample_weight=d[w])),
                      "prevalencia_pond": float(np.average(d.y, weights=d[w]))}
    resumen = {"casos": len(u), "por_ronda": u.groupby(["ronda", "veredicto"]).size().astype(int).unstack(fill_value=0).to_dict(orient="index"),
               "positivos_union": int(ok.y.sum()), "peso_union_total": float(u.peso_union.sum()), "concentracion": conc,
               "pr_auc_hibrido_decay": pr,
               "positivos_r2": u[(u.ronda == "R2") & u.y][["caso_id", "usuario", "bloque", "categoria", "confianza", "nivel_decay",
                                                         "hibrido_decay", "componente"] + VARS].to_dict(orient="records")}
    (OUT / "resumen_consolidado.json").write_text(json.dumps(resumen, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    pd.set_option("display.width", 250)
    print(t[["muestra", "ponderacion", "n", "positivos", "TP", "FP", "FN", "TN", "precision", "recall", "f1", "mcc"]].to_string(
        index=False, float_format=lambda x: f"{x:.3f}"))
    print(json.dumps(resumen, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()

"""R4: procesa la planilla de la ronda 4.

  congelar  valida el formato (Q4) y copia la planilla a reports/evaluacion_comparticion/etiquetas_r4.csv + .sha256.
            NO lee la clave.
  control   Q1-Q3 contra las fichas (sin la clave) -> control_r4.json
  analizar  verifica los sha, abre la clave y mide la union R1-R4 con la ponderacion W4.

    python scripts/revision/r4_analisis.py congelar --planilla planilla_ronda4_completa.csv
    python scripts/revision/r4_analisis.py control
    python scripts/revision/r4_analisis.py analizar
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "etiquetado"))
import etiquetas  # noqa: E402


AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[1]
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(REPO / "reports/matriz_confusion"))
import g_consolidar as gc  # noqa: E402
import h_muestra as hm  # noqa: E402
import matriz_confusion as mc  # noqa: E402

R4 = REPO / "data/sandbox/20261208/r4"
OUT = REPO / "reports/evaluacion_comparticion"
ETQ = OUT / "etiquetas_r4.csv"
VEREDICTOS = {"merece_revision", "no_merece", "no_se_puede_saber"}
COMP = "comparticion_externa"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def leer(p):
    return pd.read_csv(p, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def congelar(a):
    e, c = leer(a.planilla), leer(R4 / "casos.csv")
    q4 = {"filas": len(e), "ids_unicos": bool(e.caso_id.is_unique), "mismos_ids": set(e.caso_id) == set(c.caso_id),
          "usuario_fecha_coinciden": bool((e.set_index("caso_id")[["usuario", "fecha"]].sort_index()
                                           == c.set_index("caso_id")[["usuario", "fecha"]].sort_index()).all().all()),
          "veredictos_validos": bool(e.veredicto.isin(VEREDICTOS).all()), "sin_vacios": bool((e.veredicto != "").all())}
    q4["pasa"] = all(v for k, v in q4.items() if k != "filas") and q4["filas"] == len(c)
    print(json.dumps(q4, indent=1))
    if not q4["pasa"]:
        sys.exit("DETENIDO: Q4 no pasa")
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(a.planilla, ETQ)
    shutil.copyfile(a.planilla, R4 / "etiquetas_r4.csv")
    s = sha(ETQ)
    ETQ.with_suffix(".sha256").write_text(f"{s}  etiquetas_r4.csv\n", encoding="utf-8")
    print("etiquetas_r4 sha256", s)


def ficha(cid):
    t = (R4 / "fichas" / f"{cid}.md").read_text(encoding="utf-8")
    ev = int(re.search(r"^- Eventos: (\d+)", t, re.M).group(1))
    ldap = re.search(r"ldap/ldap_settings_changed (\d+)", t)
    fila = re.search(r"^\| compartir \| (\d+) \|", t, re.M)
    sens = re.search(r"## Operaciones sensibles\n(.*?)\n## ", t, re.S)
    ops = set()
    if sens:
        ops = set(re.findall(r"\x60([a-z_]+)\x60", sens.group(1))) - {"admin_settings_changed"}
    b = re.search(r"^\| borrados \| (\d+) \|[^|]*\|[^|]*\|[^|]*\| (\S+) \|", t, re.M)
    masivo = bool(b and int(b.group(1)) > 0 and b.group(2) == "0")  # nunca borro tanto antes
    if not masivo:
        ops = ops - {"file_deleted"}
    return {"eventos": ev, "ldap": int(ldap.group(1)) if ldap else None, "compartir": int(fila.group(1)) if fila else 0, "ops": ops}


def control(a):
    e = leer(ETQ)
    q1, q2, q3 = [], [], []
    for r in e.itertuples():
        f, com = ficha(r.caso_id), r.comentario.lower()
        m = re.search(r"ldap \((\d+)\)(?! eventos)|ldap (\d+)", com)
        m = m and next(g for g in m.groups() if g)
        if m:
            q1.append((r.caso_id, "ldap", int(m), f["ldap"]))
        m = re.search(r"\((\d+) eventos\)", com)
        if m:
            q1.append((r.caso_id, "eventos", int(m.group(1)), f["eventos"]))
        if f["compartir"] > 0:
            q2.append((r.caso_id, bool(re.search(r"link|compart|p[uú]blic|share", com))))
        ops = {o for o in f["ops"] if o != "file_renamed"}  # Q3 literal: file_renamed no esta en la lista; file_deleted solo masivo
        if ops:
            f["ops"] = ops
            pal = [o.replace("_", " ") for o in f["ops"]] + list(f["ops"]) + ["email", "usuario", "grupo", "contrase", "borr", "permis", "admin"]
            q3.append((r.caso_id, sorted(f["ops"]), any(p in com for p in pal)))
    ok1 = [x for x in q1 if x[2] == x[3]]
    res = {"Q1": {"n": len(q1), "coinciden": len(ok1), "tasa": len(ok1) / len(q1) if q1 else None,
                  "no_coinciden": [x for x in q1 if x[2] != x[3]][:30]},
           "Q2": {"n": len(q2), "mencionan": sum(x[1] for x in q2), "no_mencionan": [x[0] for x in q2 if not x[1]]},
           "Q3": {"n": len(q3), "mencionan": sum(x[2] for x in q3), "no_mencionan": [(x[0], x[1]) for x in q3 if not x[2]]}}
    res["Q2"]["tasa"] = res["Q2"]["mencionan"] / len(q2) if q2 else None
    res["Q3"]["tasa"] = res["Q3"]["mencionan"] / len(q3) if q3 else None
    res["pasa"] = {"Q1": (res["Q1"]["tasa"] or 0) >= 0.95, "Q2": q2 == [] or res["Q2"]["tasa"] >= 0.80,
                   "Q3": q3 == [] or res["Q3"]["tasa"] >= 0.80}
    (OUT / "control_r4.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=list), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False, default=list))


def auc(score, y, w):
    o = np.argsort(-score, kind="mergesort")
    s, y, w = score[o], y[o], w[o]
    pos, neg = (w * y).sum(), (w * ~y).sum()
    # AUC ponderada con empates a mitad
    df = pd.DataFrame({"s": s, "p": w * y, "n": w * ~y}).groupby("s", sort=False).sum().sort_index(ascending=False)
    n_debajo = df.n[::-1].cumsum()[::-1] - df.n  # negativos con score menor
    return float(((df.p * (n_debajo + df.n / 2)).sum()) / (pos * neg)) if pos and neg else None


def wil(k, n):
    lo, hi = mc.wilson(k, n)
    return {"k": int(k), "n": int(n), "valor": k / n if n else None, "wilson_inf": lo, "wilson_sup": hi}


def analizar(a):
    if sha(ETQ) != ETQ.with_suffix(".sha256").read_text(encoding="utf-8").split()[0]:
        sys.exit("DETENIDO: etiquetas_r4 no congeladas o modificadas")
    if sha(R4 / "clave_r4.csv") != (R4 / "clave_r4.sha256").read_text(encoding="utf-8").split()[0]:
        sys.exit("DETENIDO: la clave sellada cambio")
    incluir = a.incluir_r4
    e = leer(ETQ)
    k = pd.read_csv(R4 / "clave_r4.csv")
    r4 = k.drop(columns=["usuario"]).merge(e, on="caso_id", validate="1:1")
    r4["y"] = r4.veredicto == "merece_revision"
    r4["nsps"] = r4.veredicto == "no_se_puede_saber"
    base = hm.universo()
    res = {"incluye_r4_en_union": incluir, "r4_veredictos": r4.veredicto.value_counts().to_dict()}
    est = {}
    for g, d in r4[~r4.nsps].groupby("estrato"):
        est[g] = {**wil(d.y.sum(), len(d)), "peso_total": float(d.peso.sum()),
                  "positivos": d.loc[d.y, ["caso_id", "usuario", "date", "categoria", "risk_iso", "hibrido_decay"]].to_dict("records")}
    ok4 = r4[~r4.nsps]
    res["r4_por_estrato"] = est
    res["prevalencia_ponderada_sin_etiquetar"] = float((ok4.peso * ok4.y).sum() / ok4.peso.sum())
    res["peso_r4_reconstruye"] = float(r4.peso.sum())
    hd = r4[r4.hibrido_decay >= 70]
    res["alt3_r4_hibrido_ge_70"] = {"dias": len(hd), "positivos": int(hd.y.sum())}
    # union
    un = etiquetas.unidas_r3()
    mapa = pd.read_csv(R4 / "mapa_uid.csv")
    un["uid"] = un.usuario.map(dict(zip(mapa.usuario, mapa.uid)))
    cols = ["uid", "date", "usuario", "y", "nsps", "veredicto", "categoria", "categoria_2", "ronda"]
    r4["ronda"] = "R4"
    x = pd.concat([un[cols].assign(w4=1.0), r4.assign(w4=r4.peso)[cols + ["w4"]]] if incluir else [un[cols].assign(w4=1.0)],
                  ignore_index=True)
    assert not x.duplicated(["uid", "date"]).any()
    x = x.merge(base[["uid", "date", "alerta", "hibrido_decay", "risk_iso"]], on=["uid", "date"], validate="1:1")
    x["y"] = x.y.astype(bool)
    x["nsps"] = x.nsps.astype(bool)
    ok = x[~x.nsps]
    res["union"] = {"n": len(x), "positivos": int(ok.y.sum()), "usuarios": int(x.usuario.nunique()),
                    "peso_total_w4": float(x.w4.sum()) if incluir else None}
    filas = [gc.evaluar(ok, pred="alerta", peso=None, etiqueta={"muestra": "R1-R4" if incluir else "R1-R3"})]
    if incluir:
        filas.append(gc.evaluar(ok, pred="alerta", peso="w4", etiqueta={"muestra": "R1-R4 W4"}))
        filas.append(gc.evaluar(x.assign(y=x.y & ~x.nsps), pred="alerta", peso="w4", etiqueta={"muestra": "R1-R4 W4, nsps negativo"}))
    t = pd.DataFrame(filas)
    p = t.iloc[-2] if incluir else t.iloc[0]
    res["M4_recall_ponderado_w4"] = {"valor": float(p.recall), "boot_inf": float(p.recall_boot_inf), "boot_sup": float(p.recall_boot_sup),
                                     "ancho": float(p.recall_boot_sup - p.recall_boot_inf)}
    res["C3_ancho_le_0_30"] = bool(res["M4_recall_ponderado_w4"]["ancho"] <= 0.30)
    w = ok.w4.to_numpy(float) if incluir else np.ones(len(ok))
    res["roc_auc"] = {c: auc(ok[c].to_numpy(float), ok.y.to_numpy(bool), w) for c in ("risk_iso", "hibrido_decay")}
    t.to_csv(OUT / "matrices_r4.csv", index=False, float_format="%.4f", lineterminator="\n")
    x.drop(columns=["uid"]).to_csv(OUT / "etiquetas_unidas_r4.csv", index=False, float_format="%.6f", lineterminator="\n")
    (OUT / "resumen_r4.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False, default=float))
    print(t[["muestra", "ponderacion", "n", "positivos", "TP", "FP", "FN", "TN", "precision", "recall", "specificity", "f1", "mcc"]].to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modo", choices=["congelar", "control", "analizar"])
    ap.add_argument("--planilla", type=Path)
    ap.add_argument("--incluir-r4", action=argparse.BooleanOptionalAction, default=True)
    a = ap.parse_args()
    {"congelar": congelar, "control": control, "analizar": analizar}[a.modo](a)

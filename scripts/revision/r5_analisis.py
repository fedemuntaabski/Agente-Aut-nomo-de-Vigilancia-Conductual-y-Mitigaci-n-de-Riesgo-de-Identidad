"""R5: procesa la planilla de la ronda 5, censo de operaciones de identidad y permisos
(preregistro: docs/evaluacion_comparticion_20261209/16_censo_identidad.md).

  congelar  valida el formato (Q4) y copia la planilla a reports/evaluacion_comparticion/etiquetas_r5.csv + .sha256.
            NO lee la clave.
  control   Q1-Q3 contra las fichas (sin la clave) -> control_r5.json. Q3 en lectura estricta: cualquier operacion
            de "Operaciones sensibles" distinta de admin_settings_changed (incluye file_renamed y todo file_deleted).
  analizar  verifica los sha, abre la clave y mide positivos y precision del censo -> resumen_r5.json.

    python scripts/revision/r5_analisis.py congelar --planilla G:/Analista/Etiquetado_ronda5/planilla_ronda5_entrega_1.csv
    python scripts/revision/r5_analisis.py control
    python scripts/revision/r5_analisis.py analizar

--dir y --out permiten correrlo sobre una copia de juguete (prueba del control antes de la planilla real).
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import pandas as pd

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[1]
sys.path.insert(0, str(REPO / "reports/matriz_confusion"))
import matriz_confusion as mc  # noqa: E402

R5 = REPO / "data/sandbox/20261209/r5"
OUT = REPO / "reports/evaluacion_comparticion"
VEREDICTOS = {"merece_revision", "no_merece", "no_se_puede_saber"}
MIN_POSITIVOS, MIN_PRECISION = 3, 0.20  # decision fijada en el preregistro
# Positivo de R4 dentro de la ventana puntuada (U54, email_changed, nivel medio): unico dia de identidad con score.
R4_IDENTIDAD = {"usuario": "U54", "date": "2022-01-18", "alertado": False, "hibrido_decay": 41.7}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def leer(p):
    return pd.read_csv(p, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def etq_path(out):
    return out / "etiquetas_r5.csv"


def congelar(a):
    e, c = leer(a.planilla), leer(a.dir / "casos.csv")
    unir = lambda x: x.set_index("caso_id")[["usuario", "fecha"]].sort_index()  # noqa: E731
    mismos = set(e.caso_id) == set(c.caso_id) and len(e) == len(c)
    q4 = {"filas": len(e), "ids_unicos": bool(e.caso_id.is_unique), "mismos_ids": mismos,
          "usuario_fecha_coinciden": bool(mismos and e.caso_id.is_unique and (unir(e) == unir(c)).all().all()),
          "veredictos_validos": bool(e.veredicto.isin(VEREDICTOS).all()), "sin_vacios": bool((e.veredicto != "").all())}
    q4["pasa"] = all(v for k, v in q4.items() if k != "filas")
    print(json.dumps(q4, indent=1))
    if not q4["pasa"]:
        sys.exit("DETENIDO: Q4 no pasa")
    a.out.mkdir(parents=True, exist_ok=True)
    etq = etq_path(a.out)
    shutil.copyfile(a.planilla, etq)
    s = sha(etq)
    etq.with_suffix(".sha256").write_text(f"{s}  etiquetas_r5.csv\n", encoding="utf-8")
    print("etiquetas_r5 sha256", s)
    return q4


def ficha(d, cid):
    t = (d / "fichas" / f"{cid}.md").read_text(encoding="utf-8")
    ev = int(re.search(r"^- Eventos: (\d+)", t, re.M).group(1))
    ldap = re.search(r"ldap/ldap_settings_changed (\d+)", t)
    fila = re.search(r"^\| compartir \| (\d+) \|", t, re.M)
    sens = re.search(r"## Operaciones sensibles\n(.*?)\n## ", t, re.S)
    ops = set(re.findall(r"\x60([a-z_]+)\x60", sens.group(1))) - {"admin_settings_changed"} if sens else set()
    return {"eventos": ev, "ldap": int(ldap.group(1)) if ldap else None, "compartir": int(fila.group(1)) if fila else 0, "ops": ops}


# Sin "usuario" ni "admin" (estaban en R4): casi todo comentario dice "el usuario...", y con eso Q3 pasaba solo.
# Lo detecto la prueba de juguete (r5_prueba_juguete.py) antes de recibir la planilla real.
PALABRAS_Q3 = ["email", "mail", "grupo", "group", "contrase", "borr", "elimin", "permis", "renom", "rename"]


def control(a):
    e = leer(etq_path(a.out))
    q1, q2, q3 = [], [], []
    for r in e.itertuples():
        f, com = ficha(a.dir, r.caso_id), r.comentario.lower()
        m = re.search(r"ldap \((\d+)\)(?! eventos)|ldap (\d+)", com)
        m = m and next(g for g in m.groups() if g)
        if m:
            q1.append((r.caso_id, "ldap", int(m), f["ldap"]))
        m = re.search(r"\((\d+) eventos\)", com)
        if m:
            q1.append((r.caso_id, "eventos", int(m.group(1)), f["eventos"]))
        if f["compartir"] > 0:
            q2.append((r.caso_id, bool(re.search(r"link|compart|p[uú]blic|share|permis", com))))
        if f["ops"]:
            pal = [o.replace("_", " ") for o in f["ops"]] + list(f["ops"]) + PALABRAS_Q3
            q3.append((r.caso_id, sorted(f["ops"]), any(p in com for p in pal)))
    ok1 = [x for x in q1 if x[2] == x[3]]
    res = {"Q1": {"n": len(q1), "coinciden": len(ok1), "tasa": len(ok1) / len(q1) if q1 else None,
                  "no_coinciden": [x for x in q1 if x[2] != x[3]][:30]},
           "Q2": {"n": len(q2), "mencionan": sum(x[1] for x in q2), "no_mencionan": [x[0] for x in q2 if not x[1]]},
           "Q3": {"n": len(q3), "mencionan": sum(x[2] for x in q3), "no_mencionan": [(x[0], x[1]) for x in q3 if not x[2]]}}
    res["Q2"]["tasa"] = res["Q2"]["mencionan"] / len(q2) if q2 else None
    res["Q3"]["tasa"] = res["Q3"]["mencionan"] / len(q3) if q3 else None
    res["pasa"] = {"Q1": not q1 or res["Q1"]["tasa"] >= 0.95, "Q2": not q2 or res["Q2"]["tasa"] >= 0.80,
                   "Q3": not q3 or res["Q3"]["tasa"] >= 0.80}
    res["todos"] = all(res["pasa"].values())
    (a.out / "control_r5.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=list), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False, default=list))
    return res


def wil(k, n):
    lo, hi = mc.wilson(k, n)
    return {"k": int(k), "n": int(n), "valor": k / n if n else None, "wilson_inf": lo, "wilson_sup": hi}


def analizar(a):
    etq = etq_path(a.out)
    if sha(etq) != etq.with_suffix(".sha256").read_text(encoding="utf-8").split()[0]:
        sys.exit("DETENIDO: etiquetas_r5 no congeladas o modificadas")
    if sha(a.dir / "clave_r5.csv") != (a.dir / "clave_r5.sha256").read_text(encoding="utf-8").split()[0]:
        sys.exit("DETENIDO: la clave sellada cambio")
    ctrl_p = a.out / "control_r5.json"
    if not ctrl_p.exists():
        sys.exit("DETENIDO: falta correr control antes de abrir la clave")
    ctrl = json.loads(ctrl_p.read_text(encoding="utf-8"))
    e = leer(etq)
    k = pd.read_csv(a.dir / "clave_r5.csv")
    x = k.drop(columns=["usuario"]).merge(e, on="caso_id", validate="1:1")
    x["y"] = x.veredicto == "merece_revision"
    x["nsps"] = x.veredicto == "no_se_puede_saber"
    x["identidad"] = x.identidad.astype(str).str.lower() == "true"
    ok = x[~x.nsps]
    res = {"veredictos": x.veredicto.value_counts().to_dict(), "control_pasa": ctrl["todos"]}
    res["censo"] = wil(ok.y.sum(), len(ok))
    res["censo_ponderado"] = float((ok.peso * ok.y).sum() / ok.peso.sum()) if len(ok) else None
    res["identidad"] = wil(ok[ok.identidad].y.sum(), int(ok.identidad.sum()))
    res["permission_changed_solo"] = wil(ok[~ok.identidad].y.sum(), int((~ok.identidad).sum()))
    res["positivos"] = ok.loc[ok.y, ["caso_id", "usuario", "date", "tipos", "periodo", "categoria", "categoria_2",
                                     "severidad", "comentario"]].to_dict("records")
    res["categorias_positivos"] = ok.loc[ok.y, "categoria"].value_counts().to_dict()
    # recall del default en la categoria: solo medible en la ventana puntuada (preregistro, punto 2)
    pu = ok[ok.en_universo.astype(str).str.lower() == "true"]
    res["ventana_puntuada"] = {"casos_del_censo": len(pu), "positivos": int(pu.y.sum()),
                               "alertados": int(pu.nivel_decay.isin(["alto", "critico"]).sum()) if len(pu) else 0,
                               "r4_identidad": R4_IDENTIDAD,
                               "nota": "los dias anteriores al corte no tienen score de produccion (entrenamiento del IF)"}
    cumple = res["censo"]["k"] >= MIN_POSITIVOS and (res["censo"]["valor"] or 0) >= MIN_PRECISION
    res["decision"] = ("en suspenso: el control de calidad no paso" if not ctrl["todos"] else
                       "proximo goal: regla de identidad detras de un flag" if cumple else
                       "se cierra la linea y se documenta como limite")
    res["cumple_regla"] = bool(cumple)
    cols = ["caso_id", "usuario", "date", "tipos", "identidad", "periodo", "veredicto", "categoria", "categoria_2", "y"]
    x[cols].to_csv(a.out / "r5_casos_etiquetados.csv", index=False, lineterminator="\n")
    (a.out / "resumen_r5.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False, default=float))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modo", choices=["congelar", "control", "analizar"])
    ap.add_argument("--planilla", type=Path)
    ap.add_argument("--dir", type=Path, default=R5)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    return {"congelar": congelar, "control": control, "analizar": analizar}[a.modo](a)


if __name__ == "__main__":
    main()

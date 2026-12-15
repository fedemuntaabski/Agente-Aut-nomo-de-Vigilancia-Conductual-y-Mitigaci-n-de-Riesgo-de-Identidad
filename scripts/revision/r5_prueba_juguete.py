"""Prueba del analisis de la ronda 5 con una planilla de JUGUETE, antes de recibir la real.

Arma en --tmp una copia con casos.csv y las fichas reales de la ronda 5 (sin la clave real: se arma una clave de
juguete con las mismas columnas) y una planilla escrita a mano por este script, con errores puestos a proposito.
Verifica que congelar / control / analizar detectan lo que tienen que detectar.

    python scripts/revision/r5_prueba_juguete.py --tmp <carpeta temporal>
"""
import argparse
import hashlib
import shutil
import sys
from pathlib import Path

import pandas as pd

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import r5_analisis as r5  # noqa: E402

COLS = ["caso_id", "usuario", "fecha", "veredicto", "categoria", "categoria_2", "severidad", "confianza", "comentario",
        "analista", "fecha_etiquetado"]


def preparar(tmp):
    d = tmp / "r5"
    if tmp.exists():
        shutil.rmtree(tmp)
    (d / "fichas").mkdir(parents=True)
    casos = pd.read_csv(r5.R5 / "casos.csv", dtype=str)
    shutil.copy(r5.R5 / "casos.csv", d / "casos.csv")
    for c in casos.caso_id:
        shutil.copy(r5.R5 / "fichas" / f"{c}.md", d / "fichas" / f"{c}.md")
    fichas = {c: r5.ficha(d, c) for c in casos.caso_id}
    clave = casos.rename(columns={"fecha": "date"}).assign(
        uid="juguete", tipos=[",".join(sorted(fichas[c]["ops"])) for c in casos.caso_id],
        identidad=[bool(fichas[c]["ops"] & set(["email_changed", "user_deleted", "user_added_to_group", "user_removed_from_group"]))
                   for c in casos.caso_id],
        periodo="pre_corte", en_universo=False, peso=1.0, nivel_decay=None, hibrido_decay=None, risk_iso=None)
    clave.to_csv(d / "clave_r5.csv", index=False, lineterminator="\n")
    h = hashlib.sha256((d / "clave_r5.csv").read_bytes()).hexdigest()
    (d / "clave_r5.sha256").write_text(f"{h}  clave_r5.csv\n", encoding="utf-8")
    return d, casos, fichas


def planilla(casos, fichas, n_sin_mencion, n_pos):
    filas = []
    for i, r in enumerate(casos.itertuples()):
        f = fichas[r.caso_id]
        ops = sorted(f["ops"])
        if i < n_sin_mencion:
            com = f"rutina del usuario ({f['eventos']} eventos)"            # no nombra la operacion: Q3 falla aca
        elif i == n_sin_mencion:
            com = f"{ops[0] if ops else 'nada'} ({f['eventos'] + 1} eventos)"  # conteo equivocado: Q1 lo marca
        else:
            com = f"{' y '.join(ops) or 'nada'} ({f['eventos']} eventos)"
        pos = i >= len(casos) - n_pos
        filas.append({"caso_id": r.caso_id, "usuario": r.usuario, "fecha": r.fecha,
                      "veredicto": "merece_revision" if pos else "no_merece", "categoria": "permisos_admin" if pos else "ninguna",
                      "categoria_2": "", "severidad": "2" if pos else "0", "confianza": "3", "comentario": com,
                      "analista": "juguete", "fecha_etiquetado": "2026-12-09"})
    return pd.DataFrame(filas, columns=COLS)


def args(modo, d, out, planilla_p=None):
    v = [modo, "--dir", str(d), "--out", str(out)]
    return v + (["--planilla", str(planilla_p)] if planilla_p else [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tmp", type=Path, required=True)
    a = ap.parse_args()
    d, casos, fichas = preparar(a.tmp)
    out = a.tmp / "out"
    n = len(casos)
    con_ops = sum(bool(f["ops"]) for f in fichas.values())
    resultados = {}

    # 1) planilla con un id de mas: Q4 detiene
    mala = planilla(casos, fichas, 0, 0)
    mala = pd.concat([mala, mala.tail(1).assign(caso_id="I999")])
    p = a.tmp / "mala.csv"
    mala.to_csv(p, index=False, encoding="utf-8-sig")
    try:
        r5.main(args("congelar", d, out, p))
        resultados["Q4 detiene un id de mas"] = False
    except SystemExit:
        resultados["Q4 detiene un id de mas"] = True

    # 2) analizar sin control previo: se detiene
    buena = planilla(casos, fichas, 13, 4)   # 13 sin mencionar: Q3 = (con_ops - 13) / con_ops
    p = a.tmp / "juguete.csv"
    buena.to_csv(p, index=False, encoding="utf-8-sig")
    q4 = r5.main(args("congelar", d, out, p))
    resultados["Q4 pasa con la planilla correcta"] = q4["pasa"]
    try:
        r5.main(args("analizar", d, out))
        resultados["analizar exige el control antes"] = False
    except SystemExit:
        resultados["analizar exige el control antes"] = True

    # 3) control: Q1 marca el conteo equivocado; Q3 da la tasa esperada y no pasa (< 0,80)
    c = r5.main(args("control", d, out))
    esperado_q3 = (con_ops - 13) / con_ops
    resultados["Q1 detecta 1 conteo equivocado"] = c["Q1"]["n"] == n and c["Q1"]["coinciden"] == n - 1
    resultados[f"Q3 = {esperado_q3:.3f} y no pasa"] = abs(c["Q3"]["tasa"] - esperado_q3) < 1e-9 and not c["pasa"]["Q3"]

    # 4) analizar: 4 positivos de 61, decision en suspenso porque el control no paso
    res = r5.main(args("analizar", d, out))
    resultados["censo 4 positivos"] = res["censo"]["k"] == 4 and res["censo"]["n"] == n
    resultados["decision en suspenso si el control falla"] = res["decision"].startswith("en suspenso")

    # 5) planilla que pasa el control: decide con la regla (4 >= 3 pero 4/61 < 0,20 -> se cierra)
    (out / "etiquetas_r5.sha256").unlink()
    buena2 = planilla(casos, fichas, 0, 4)
    buena2.loc[0, "comentario"] = buena2.loc[1, "comentario"].split(" (")[0]  # sin conteo, para no fallar Q1
    buena2.to_csv(p, index=False, encoding="utf-8-sig")
    r5.main(args("congelar", d, out, p))
    c2 = r5.main(args("control", d, out))
    res2 = r5.main(args("analizar", d, out))
    resultados["control pasa con la planilla buena"] = c2["todos"]
    resultados["4/61 cierra la linea"] = res2["decision"].startswith("se cierra")

    # 6) la planilla congelada no se puede tocar despues
    with open(out / "etiquetas_r5.csv", "a", encoding="utf-8") as fh:
        fh.write("\n")
    try:
        r5.main(args("analizar", d, out))
        resultados["detecta planilla modificada"] = False
    except SystemExit:
        resultados["detecta planilla modificada"] = True

    print("\n=== prueba de juguete ===")
    for k, v in resultados.items():
        print(("OK   " if v else "FALLA"), k)
    if not all(resultados.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()

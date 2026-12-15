"""F: paquete de la segunda ronda para la analista, en modo ciego (sin etiqueta propuesta).

Lee casos.csv y las fichas de --dir (de scripts/revision/f1_muestra.py y scripts/etiquetado/fichas.py). No lee la
clave ni ningun score. Escribe en --destino:
  revision.html       un archivo, sin internet; guarda en el navegador, exporta e importa CSV
                      (plantilla: scripts/revision/f_revision_ciega.html)
  LEEME.md            una pagina (plantilla: scripts/revision/f_leeme_ciego.md)
  criterios.md        protocolo §3 a §5 y §9 (casos ancla)
  planilla_rondaR.csv alternativa a mano (R = --ronda)
  fichas/
y un zip entrega_N.zip al lado.

    python scripts/revision/f_paquete_ciego.py --dir data/sandbox/20261207/f1 --destino G:/Analista/segunda_ronda/entrega_1 --entrega 1
"""
import argparse
import html as htmllib
import json
import re
import shutil
import zipfile
from pathlib import Path

import pandas as pd

AQUI = Path(__file__).resolve().parent
REPO = AQUI.parents[1]
PROTOCOLO = REPO / "docs/etiquetado/protocolo_etiquetado.md"
PROHIBIDAS = ("score", "nivel", "hibrido", "risk_", "alerta", "estrato", "novedad")  # las de fichas.py
CATS = ["descarga_masiva", "borrado_masivo", "comparticion_externa", "permisos_admin", "fallos_login", "horario_atipico",
        "recursos_nuevos", "volumen_atipico", "automatizacion", "ninguna"]
COLS = ["caso_id", "usuario", "fecha", "veredicto", "categoria", "categoria_2", "severidad", "confianza", "comentario",
        "analista", "fecha_etiquetado"]
BT = chr(96)


def md_a_html(md: str) -> str:
    """Conversor minimo para el panel de criterios: titulos, tablas con |, parrafos."""
    out, tabla = [], []

    def inline(s):
        s = htmllib.escape(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        return re.sub(BT + r"(.+?)" + BT, r"<code>\1</code>", s)

    def cerrar():
        if tabla:
            filas = [t for t in tabla if not re.match(r"^\|[-| :]+\|\s*$", t)]
            celdas = [[inline(c.strip()) for c in f.strip().strip("|").split("|")] for f in filas]
            out.append("<table>" + "".join(
                "<tr>" + "".join(f"<{'th' if i == 0 else 'td'}>{c}</{'th' if i == 0 else 'td'}>" for c in fila) + "</tr>"
                for i, fila in enumerate(celdas)) + "</table>")
            tabla.clear()

    for linea in md.splitlines():
        if linea.startswith("|"):
            tabla.append(linea)
            continue
        cerrar()
        if linea.startswith("#"):
            out.append(f"<h3>{inline(linea.lstrip('# '))}</h3>")
        elif linea.strip():
            out.append(f"<p>{inline(linea.lstrip('- '))}</p>")
    cerrar()
    return "\n".join(out)


def criterios() -> str:
    t = PROTOCOLO.read_text(encoding="utf-8")
    keep = [s for s in re.split(r"(?m)^(?=## )", t) if re.match(r"## (3|4|5|9)\.", s)]
    texto = "\n".join(keep)
    texto = re.sub(r"Fichas en " + BT + "[^" + BT + "]+" + BT + r"\.", "", texto)  # ruta interna del piloto
    texto = re.sub(r"(?m)^La versión anterior está en el commit.*$", "", texto)
    return "# Criterios (protocolo de etiquetado, §3 a §5 y casos ancla)\n\n" + texto


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True)
    ap.add_argument("--destino", type=Path, required=True)
    ap.add_argument("--entrega", default="1")
    ap.add_argument("--ronda", default="2")
    a = ap.parse_args()
    casos = pd.read_csv(a.dir / "casos.csv", dtype=str)
    filas = casos.to_dict("records")
    for f in filas:
        f["ficha"] = (a.dir / "fichas" / f"{f['caso_id']}.md").read_text(encoding="utf-8")
        bajo = f["ficha"].lower()
        assert not any(w in bajo for w in PROHIBIDAS), (f["caso_id"], [w for w in PROHIBIDAS if w in bajo])
    crit = criterios()
    assert "clave.csv" not in crit and "score" not in crit.lower(), "criterios con referencias internas"
    dest = a.destino
    if dest.exists() and any(dest.glob(f"planilla_ronda{a.ronda}_entrega_*.csv")):
        raise SystemExit(f"{dest} ya tiene una planilla devuelta: no se regenera")
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "fichas").mkdir(parents=True)
    plantilla = (AQUI / "f_revision_ciega.html").read_text(encoding="utf-8")
    html = (plantilla.replace("__RONDA__", a.ronda).replace("__ENTREGA__", a.entrega).replace("__CRITERIOS__", md_a_html(crit))
            .replace("__CATS__", json.dumps(CATS)).replace("__COLS__", json.dumps(COLS))
            .replace("__DATOS__", json.dumps(filas, ensure_ascii=False).replace("</", "<\\/")))
    (dest / "revision.html").write_text(html, encoding="utf-8")
    leeme = (AQUI / "f_leeme_ciego.md").read_text(encoding="utf-8")
    (dest / "LEEME.md").write_text(leeme.replace("__RONDA__", a.ronda).replace("__ENTREGA__", a.entrega).replace("__N__", str(len(filas))), encoding="utf-8")
    (dest / "criterios.md").write_text(crit, encoding="utf-8")
    plan = casos.copy()
    for c in COLS[3:]:
        plan[c] = ""
    plan.to_csv(dest / f"planilla_ronda{a.ronda}.csv", index=False, encoding="utf-8-sig")
    for c in casos.caso_id:
        shutil.copy(a.dir / "fichas" / f"{c}.md", dest / "fichas" / f"{c}.md")
    zp = dest.parent / f"entrega_{a.entrega}.zip"
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(dest.rglob("*")):
            if p.is_file():
                z.write(p, f"entrega_{a.entrega}/" + p.relative_to(dest).as_posix())
        nombres = z.namelist()
    assert not any(("clave" in n or "mapa" in n) for n in nombres), nombres
    assert sum(n.startswith(f"entrega_{a.entrega}/fichas/") for n in nombres) == len(filas)
    print(f"{len(filas)} casos; revision.html {(dest / 'revision.html').stat().st_size // 1024} KB; zip {zp} {zp.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()

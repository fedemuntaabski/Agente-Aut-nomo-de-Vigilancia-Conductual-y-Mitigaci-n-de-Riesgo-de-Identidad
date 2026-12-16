"""Cruza las etiquetas de triage con las alertas del default. Correr SOLO con las etiquetas congeladas.

  python scripts/etiquetado/cruzar.py > docs/etiquetado/cruce.md

veredicto_final = el del analista si llenó la planilla (planilla_analista.csv), si no la etiqueta provisional: el mismo
script sirve antes y después de la confirmación. Las cifras son juicio de revisión sobre CLUE DEV, no verdad
de ataque: se llaman "precisión de alertas frente al juicio de revisión" y "días sin alerta que merecían
revisión". Los días sin alerta son una muestra estratificada: todo lo que se dice de ellos va ponderado.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "etiquetado"))
import etiquetas  # noqa: E402


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark"))
from clasificacion import confusion, tasas  # noqa: E402

DOC = Path("docs/etiquetado")
CLAVE = Path("data/sandbox/20261111/etiquetado/clave.csv")
SEMILLA, REPS = 20261112, 2000
M, N, Q = "merece_revision", "no_merece", "no_se_puede_saber"


def precision(d):
    """merece / (merece + no_merece) entre las alertas; los no_se_puede_saber quedan fuera."""
    d = d[d.alerta & d.veredicto.isin([M, N])]
    return tasas(confusion(d.veredicto == M, d.alerta))["precision"]


def tasa_sin_alerta(d):
    """Proporción ponderada de días sin alerta con veredicto merece_revision."""
    d = d[~d.alerta]
    return float(np.average(d.veredicto == M, weights=d.peso)) if len(d) else float("nan")


def ic(d, f):
    """IC 95 % por percentiles, remuestreando usuarios enteros (los días de un usuario no son independientes)."""
    rng, grupos = np.random.default_rng(SEMILLA), [g for _, g in d.groupby("usuario")]
    v = [f(pd.concat([grupos[i] for i in rng.integers(len(grupos), size=len(grupos))])) for _ in range(REPS)]
    lo, hi = np.nanpercentile(v, [2.5, 97.5])
    return lo, hi


def linea(nombre, d, f, escala=1.0, fmt="{:.1%}"):
    lo, hi = ic(d, f)
    # sin ningún caso positivo (o todos) el remuestreo no varía: no es un intervalo de ancho cero
    rango = "no informa (sin variación en la muestra)" if lo == hi else f"{fmt.format(lo * escala)} a {fmt.format(hi * escala)}"
    return f"| {nombre} | {fmt.format(f(d) * escala)} | {rango} |"


def cargar():
    e = etiquetas.provisionales(dtype=str).fillna("")
    p = DOC / "planilla_analista.csv"
    if p.exists():
        a = pd.read_csv(p, dtype=str, encoding="utf-8-sig").fillna("").set_index("caso_id")
        va = e.caso_id.map(a.veredicto_analista).fillna("")
        assert set(va) <= {"", M, N, Q}, "veredicto_analista con valores fuera del protocolo"
        e["revisado"] = e.caso_id.map(a.analista_confirma).fillna("") != ""
        e["cambiado"] = (va != "") & (va != e.veredicto)
        e["veredicto"] = va.where(va != "", e.veredicto)
    else:
        e["revisado"] = e["cambiado"] = False
    k = pd.read_csv(CLAVE)
    d = e.merge(k[["caso_id", "usuario", "estrato", "peso", "alerta", "origen"]], on="caso_id", validate="1:1")
    assert len(d) == len(k) == 403 and d.alerta.sum() == 163 and round(d[~d.alerta].peso.sum()) == 5969
    return d


def autochequeo():
    t = pd.DataFrame({"usuario": list("aabbcc"), "alerta": [True, True, True, False, False, False],
                      "veredicto": [M, N, Q, M, N, N], "peso": [1, 1, 1, 10, 30, 60]})
    assert precision(t) == 0.5 and tasa_sin_alerta(t) == 0.1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # en Windows la redirección a archivo saldría en cp1252
    autochequeo()
    d = cargar()
    al, sin = d[d.alerta], d[~d.alerta]
    total_sin = sin.peso.sum()
    print(f"# Cruce de etiquetas contra las alertas del default (ISO + novedad), CLUE DEV\n")
    print(f"Casos {len(d)} (alertas {len(al)}, sin alerta {len(sin)} que representan {total_sin:.0f} días). "
          f"Revisados por el analista: {int(d.revisado.sum())}; veredictos cambiados: {int(d.cambiado.sum())}.\n")

    print("## Alertas: veredicto\n\n| grupo | alertas | merece_revision | no_merece | no_se_puede_saber |\n|---|---|---|---|---|")
    for nombre, g in [("todas", al), ("origen ISO", al[al.origen == "iso"]), ("solo novedad", al[al.origen == "novedad"])]:
        c = g.veredicto.value_counts()
        print(f"| {nombre} | {len(g)} | {c.get(M, 0)} | {c.get(N, 0)} | {c.get(Q, 0)} |")

    print("\n## Precisión de alertas frente al juicio de revisión\n\n| grupo | valor | IC 95 % (bootstrap por usuario) |\n|---|---|---|")
    top = al.usuario.value_counts().index[0]
    print(linea("todas las alertas", d, precision))
    print(linea("origen ISO", d[d.origen == "iso"], precision))
    print(linea("solo novedad", d[d.origen == "novedad"], precision))
    print(linea(f"sin el usuario con más alertas ({top}, {int((al.usuario == top).sum())})", d[d.usuario != top], precision))
    print(linea("solo etiquetas con confianza 2 o 3", d[d.confianza.astype(int) >= 2], precision))

    print("\n## Días sin alerta que merecían revisión (estimación ponderada)\n\n| grupo | valor | IC 95 % (bootstrap por usuario) |\n|---|---|---|")
    print(linea("proporción de los días sin alerta", d, tasa_sin_alerta, fmt="{:.2%}"))
    print(linea(f"días estimados sobre {total_sin:.0f}", d, tasa_sin_alerta, escala=total_sin, fmt="{:.0f}"))
    print("\n| estrato | muestra | merece_revision | días que representa cada caso |\n|---|---|---|---|")
    for est, g in sin.groupby("estrato"):
        print(f"| {est} | {len(g)} | {int((g.veredicto == M).sum())} | {g.peso.iloc[0]:.1f} |")

    print("\n## Categoría principal\n\n| categoría | en alertas | en la muestra sin alerta | de ellas merece_revision (alerta / sin alerta) |\n|---|---|---|---|")
    for cat in d.categoria.value_counts().index:
        g = d[d.categoria == cat]
        print(f"| {cat} | {int(g.alerta.sum())} | {int((~g.alerta).sum())} | {int((g.alerta & (g.veredicto == M)).sum())} / {int((~g.alerta & (g.veredicto == M)).sum())} |")

    print("\n## Casos merece_revision y no_se_puede_saber\n\n| caso | usuario | alerta | origen | veredicto | categoría | severidad | confianza |\n|---|---|---|---|---|---|---|---|")
    for r in d[d.veredicto != N].itertuples():
        print(f"| {r.caso_id} | {r.usuario} | {'sí' if r.alerta else 'no'} | {r.origen if r.alerta else '—'} | {r.veredicto} | {r.categoria} | {r.severidad} | {r.confianza} |")

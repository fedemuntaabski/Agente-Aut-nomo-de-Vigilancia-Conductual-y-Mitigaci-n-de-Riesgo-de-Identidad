"""G: control de calidad de las planillas congeladas de la ronda 2, sin abrir la clave (solo describe).

    python scripts/revision/g_calidad_planilla.py
"""
import json
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
F = REPO / "reports/revision_modelos/f"
salida = {}
for n in (1, 2):
    e = pd.read_csv(F / f"etiquetas_e{n}.csv", dtype=str, keep_default_na=False)
    com = e.comentario.str.strip()
    rep = com[com != ""].value_counts()
    salida[f"entrega_{n}"] = {
        "n": len(e),
        "veredicto": e.veredicto.value_counts().to_dict(),
        "confianza": e.confianza.value_counts().sort_index().to_dict(),
        "confianza_por_veredicto": pd.crosstab(e.veredicto, e.confianza).to_dict(orient="index"),
        "categoria": e.categoria.value_counts().to_dict(),
        "categoria_merece": e[e.veredicto == "merece_revision"].categoria.value_counts().to_dict(),
        "categoria_2_no_vacia": int((e.categoria_2 != "").sum()),
        "severidad_merece": e[e.veredicto == "merece_revision"].severidad.value_counts().to_dict(),
        "comentarios_vacios": int((com == "").sum()),
        "comentarios_distintos": int(com[com != ""].nunique()),
        "comentarios_repetidos_top": rep[rep > 1].head(10).to_dict(),
        "casos_con_comentario_repetido": int(rep[rep > 1].sum()),
        "largo_comentario_mediana": float(com.str.len().median()),
        "no_se_puede_saber": e[e.veredicto == "no_se_puede_saber"][["caso_id", "categoria", "confianza", "comentario"]].to_dict(orient="records"),
        "merece_revision": e[e.veredicto == "merece_revision"][["caso_id", "categoria", "categoria_2", "severidad", "confianza", "comentario"]].to_dict(orient="records"),
        "analista": e.analista.value_counts().to_dict() if "analista" in e else None,
        "fecha_etiquetado": e.fecha_etiquetado.value_counts().to_dict() if "fecha_etiquetado" in e else None,
    }
(F / "calidad_planillas.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps(salida, indent=1, ensure_ascii=False))

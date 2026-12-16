"""T4 (devolucion del 90 %): tabla de opciones a partir de data/benchmark/ampliado/scores_<tag>.parquet.

    python scripts/evidencia/t4_resumen.py t4b_o0 t4b_o1 ... [--holdout]

Por tag: FPR >= alto al cierre del dia y su p90 semanal (las funciones del gate, metricas_service), alertas, alertas de
solo novedad y, contra las etiquetas congeladas de docs/etiquetado/ (DEV, provisionales), cuantas de las alertas que
merecian revision siguen alertando y cuantos dias etiquetados "merece_revision" sin alerta pasan a alertar.
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "api"))
import pandas as pd  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "etiquetado"))
import etiquetas  # noqa: E402


from app.scoring.metricas_service import NIVELES_ALTO, decidir, metricas_benchmark  # noqa: E402

holdout = "--holdout" in sys.argv
tags = [a for a in sys.argv[1:] if not a.startswith("--")]
clave = pd.read_csv(REPO / "docs/etiquetado/clave.csv")
etiq = etiquetas.provisionales()
lab = clave.merge(etiq[["caso_id", "veredicto"]], on="caso_id")
lab["date"] = lab["date"].astype(str)
merece = lab[lab["veredicto"] == "merece_revision"]

filas = []
for tag in tags:
    s = pd.read_parquet(REPO / f"data/benchmark/ampliado/scores_{tag}.parquet")
    col = "holdout" if holdout else "dev"
    neg = s[s[col]].copy()
    neg["date"] = neg["date"].astype(str)
    neg["alerta"] = neg["nivel_decay"].isin(NIVELES_ALTO)
    if holdout:
        alto = neg["alerta"]
        sem = alto.groupby(pd.to_datetime(neg["date"]).dt.to_period("W")).mean()
        m = {"fpr_alto": float(alto.mean()), "fpr_alto_semana_p90": float(sem.quantile(0.9)), "n_neg": len(neg),
             "n_usuarios": int(neg["uid"].nunique())}
    else:
        m = metricas_benchmark(tag)
    sin_nov = neg["nivel_decay_sin_novedad"] if "nivel_decay_sin_novedad" in neg else neg["nivel_decay"]
    solo_nov = neg["alerta"] & ~sin_nov.isin(NIVELES_ALTO)
    critico = neg["nivel_decay"].eq("critico")
    fila = {"tag": tag, **{k: m[k] for k in ("fpr_alto", "fpr_alto_semana_p90", "n_neg", "n_usuarios")},
            "fpr_critico": float(critico.mean()), "alertas": int(neg["alerta"].sum()), "solo_novedad": int(solo_nov.sum())}
    if not holdout:
        j = merece.merge(neg[["uid", "date", "alerta"]], on=["uid", "date"], how="left")
        fila["merece_con_alerta_antes"] = int(j["alerta_x"].sum()) if "alerta_x" in j else int(merece["alerta"].sum())
        fila["merece_con_alerta"] = int(j["alerta_y"].fillna(False).sum()) if "alerta_y" in j else int(j["alerta"].fillna(False).sum())
        fila["merece_total"] = len(merece)
    filas.append(fila)

df = pd.DataFrame(filas)
print(df.to_string(index=False))
if len(filas) > 1 and not holdout:
    base = filas[0]
    for f in filas[1:]:
        print(f["tag"], "vs", base["tag"], "->", decidir(f, base)[1])
salida = REPO / "data/sandbox/20261116/t4" / f"resumen_{'_'.join(tags)}{'_holdout' if holdout else ''}.json"
salida.parent.mkdir(parents=True, exist_ok=True)
salida.write_text(json.dumps(filas, indent=1), encoding="utf-8")

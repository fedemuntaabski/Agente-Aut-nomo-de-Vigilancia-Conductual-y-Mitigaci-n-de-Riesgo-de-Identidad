"""3d en LANL 2017 (WLS, host Windows, 90 dias extraidos): el detector no puede dispararse (no hay accesos a archivos
ni conexiones salientes). Cota superior del FPR: usuario-dias con al menos un destino de logon nuevo (no visto por el
usuario en los dias previos disponibles, ventana 90), desde el dia 8 para que haya historia.

    python scripts/implementacion/lanl2017_destinos_nuevos.py
"""
import json
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
fs = sorted((REPO / "data/sandbox/20261028c/h2/dias").glob("wls_day-*.parquet"))  # 90 dias extraidos (extraer_wls.py)
t = pd.concat([pd.read_parquet(f, columns=["user", "day", "clase", "recurso"]) for f in fs], ignore_index=True)
t = t[t.user.str.match(r"^User\d+$") & (t.clase == "destino")].drop_duplicates(["user", "day", "recurso"])
primera = t.groupby(["user", "recurso"]).day.min().rename("primera").reset_index()
t = t.merge(primera, on=["user", "recurso"])
t["es_nuevo"] = t.primera == t.day
dias = t.groupby(["user", "day"]).es_nuevo.any().rename("nuevo").reset_index()
activos = dias[dias.day >= 8]
r = {"archivos": len(fs), "dias": [int(t.day.min()), int(t.day.max())], "usuario_dias_desde_dia_8": int(len(activos)),
     "con_destino_nuevo": int(activos.nuevo.sum()), "tasa": round(float(activos.nuevo.mean()), 4),
     "nota": "cota superior: el detector exige ademas contenido existente expuesto (archivo abierto por el mismo proceso), que WLS no registra"}
out = REPO / "reports/implementacion_20261208/lanl2017_destinos_nuevos.json"
out.write_text(json.dumps(r, indent=1), encoding="utf-8")
print(json.dumps(r, indent=1))

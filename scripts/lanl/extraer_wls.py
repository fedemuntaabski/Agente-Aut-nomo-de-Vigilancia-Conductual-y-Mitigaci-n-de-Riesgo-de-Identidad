"""LANL 2017 (Unified Host and Network) wls_day-XX.bz2 en streaming -> parquet de tuplas unicas por usuario-dia.

Solo eventos 4624 (logon: recurso = equipo destino, `LogHost`/`Computer`) y 4688 (inicio de proceso: recurso =
`ProcessName`) de cuentas de usuario (`User*`; se excluyen cuentas de maquina `*$` y de sistema). Filtra por substring
antes de parsear el JSON (el archivo de un dia tiene decenas de millones de lineas). dia = Time // 86400 + 1.
Protocolo: docs/revision_modelos_20261028/11b_protocolo_goal2.md §G5.

    python scripts/lanl/extraer_wls.py data/Dataset/lanl2017/wls_day-01.bz2 SALIDA_DIR
"""
import bz2
import json
import sys
import time
from pathlib import Path

import pandas as pd


def main(entrada, salida):
    salida = Path(salida); salida.mkdir(parents=True, exist_ok=True)
    out = salida / (Path(entrada).name.split(".")[0] + ".parquet")
    vistos, n, t0 = {}, 0, time.time()
    with bz2.open(entrada, "rt", encoding="utf-8") as f:
        for linea in f:
            n += 1
            if '"UserName": "User' not in linea or ('4624' not in linea and '4688' not in linea):
                continue
            e = json.loads(linea)
            ev = e.get("EventID")
            if ev == 4624:
                clase, rec = "destino", e.get("LogHost") or e.get("Computer")
            elif ev == 4688:
                clase, rec = "proceso", e.get("ProcessName")
            else:
                continue
            u = e.get("UserName", "")
            if not rec or u.endswith("$"):
                continue
            k = (u, int(e["Time"]) // 86400 + 1, clase, str(rec).lower())
            vistos[k] = vistos.get(k, 0) + 1
    df = pd.DataFrame([(*k, v) for k, v in vistos.items()], columns=["user", "day", "clase", "recurso", "n"])
    df.to_parquet(out, index=False)
    print(f"{Path(entrada).name}: {n:,} lineas, {len(df):,} tuplas, {time.time() - t0:.0f}s", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

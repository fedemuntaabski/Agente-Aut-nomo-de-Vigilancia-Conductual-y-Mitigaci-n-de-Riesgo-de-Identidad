"""LANL 2017 wls_day-XX.bz2 -> parquet de inicios de proceso (4688) por usuario, EN ORDEN dentro del dia.

extraer_wls.py agrega tuplas y pierde el orden; el Markov sobre procesos lo necesita (37_lanl2017_completo.md). Mismo
filtro de cuentas de usuario. Solo dias 1-30: 31-90 fueron pasada unica (11c_, 11d_).

    python scripts/lanl/extraer_wls_orden.py data/Dataset/lanl2017/wls_day-01.bz2 SALIDA_DIR
"""
import bz2
import json
import sys
import time
from pathlib import Path

import pandas as pd


def fila(linea):
    """(user, time, proceso) de una linea, o None si no es un 4688 de una cuenta de usuario."""
    if '"UserName": "User' not in linea or "4688" not in linea:
        return None
    e = json.loads(linea)
    u, rec = e.get("UserName", ""), e.get("ProcessName")
    if e.get("EventID") != 4688 or not rec or u.endswith("$"):
        return None
    return u, int(e["Time"]), str(rec).lower()


def main(entrada, salida):
    dia = int(Path(entrada).name.split("-")[1].split(".")[0])
    assert 1 <= dia <= 30, "dias 31-90: pasada unica, no se repiten"
    salida = Path(salida); salida.mkdir(parents=True, exist_ok=True)
    filas, t0 = [], time.time()
    with bz2.open(entrada, "rt", encoding="utf-8") as f:
        for linea in f:
            r = fila(linea)
            if r:
                filas.append(r)
    df = pd.DataFrame(filas, columns=["user", "time", "proceso"]).sort_values(["user", "time"], kind="stable")
    df.to_parquet(salida / (Path(entrada).name.split(".")[0] + ".parquet"), index=False)
    print(f"{Path(entrada).name}: {len(df):,} procesos, {time.time() - t0:.0f}s", file=sys.stderr)


if __name__ == "__main__":
    assert fila('{"UserName": "User1", "EventID": 4688, "Time": 90000, "ProcessName": "CMD.exe"}') == ("User1", 90000, "cmd.exe")
    assert fila('{"UserName": "User1$", "EventID": 4688, "Time": 1, "ProcessName": "a"}') is None
    assert fila('{"UserName": "User1", "EventID": 4624, "Time": 4688}') is None
    main(sys.argv[1], sys.argv[2])

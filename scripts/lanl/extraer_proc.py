"""LANL 2015 (cyber1) proc.txt.gz en streaming -> parquet con tuplas unicas (user, day, proceso) de inicios.

Mismo criterio que extraer_auth.py: sin cargar el archivo entero (de a CHUNK filas), excluye cuentas de maquina (`*$`)
y `ANONYMOUS LOGON`, dia = (t - 1) // 86400 + 1. Solo eventos `Start`. Insumo del detector de novedad de proceso
(docs/revision_modelos_20261028/28_novedad.md).

    python scripts/lanl/extraer_proc.py data/Dataset/lanl/proc.txt.gz SALIDA.parquet [MAX_FILAS]
"""
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from extraer_auth import humano  # noqa: E402

COLS = ["t", "user", "pc", "proc", "accion"]
CHUNK = 5_000_000


def main(entrada, salida, max_filas=None):
    partes, leidas, t0 = [], 0, time.time()
    for ch in pd.read_csv(entrada, names=COLS, usecols=["t", "user", "proc", "accion"], chunksize=CHUNK,
                          dtype={"t": "int64"}, nrows=max_filas):
        leidas += len(ch)
        ch = ch[(ch.accion == "Start") & humano(ch["user"])]
        ch = ch.assign(day=((ch.t - 1) // 86400 + 1).astype("int16"))[["user", "day", "proc"]].drop_duplicates()
        partes.append(ch)
        if len(partes) >= 20:
            partes = [pd.concat(partes, ignore_index=True).drop_duplicates()]
        print(f"{leidas:,} filas, dia {int(ch.day.max()) if len(ch) else '-'}, {time.time() - t0:.0f}s", file=sys.stderr, flush=True)
    out = pd.concat(partes, ignore_index=True).drop_duplicates()
    out.to_parquet(salida, index=False)
    print(f"FIN filas_leidas={leidas} tuplas={len(out)}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None)

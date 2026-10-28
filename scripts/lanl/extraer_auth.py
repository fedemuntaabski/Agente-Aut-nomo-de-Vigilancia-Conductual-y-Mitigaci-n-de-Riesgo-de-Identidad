"""LANL 2015 (cyber1) auth.txt.gz en streaming -> un parquet por dia con tuplas unicas por usuario-hora.

No carga los ~70 GB descomprimidos: lee de a CHUNK filas (el archivo viene ordenado por tiempo) y, cada vez que un dia
queda completo, agrega y lo escribe. Logica de filtrado (documentada en docs/revision_modelos_20261028/18b_lanl.md):
  - identidad = usuario origen (`src_user@dominio`), la cuenta que se autentica;
  - se excluyen cuentas de maquina (`*$@...`) y `ANONYMOUS LOGON`, que no son personas;
  - dia = (t - 1) // 86400 + 1 y hora = ((t - 1) % 86400) // 3600 (t en segundos desde el inicio, empieza en 1).
Cada fila de salida: user, day, hour, src, dst, auth_type, logon_type, orient, ok, n (eventos), t_min (primer t).

    python scripts/lanl/extraer_auth.py data/Dataset/lanl/auth.txt.gz SALIDA_DIR [MAX_FILAS]
"""
import sys
import time
from pathlib import Path

import pandas as pd

COLS = ["t", "user", "dst_user", "src", "dst", "auth_type", "logon_type", "orient", "ok"]
CLAVE = ["user", "day", "hour", "src", "dst", "auth_type", "logon_type", "orient", "ok"]
CHUNK = 5_000_000


def humano(u: pd.Series) -> pd.Series:
    return ~(u.str.split("@", n=1).str[0].str.endswith("$") | u.str.startswith("ANONYMOUS LOGON"))


def agregar(df: pd.DataFrame) -> pd.DataFrame:
    return df.groupby(CLAVE, sort=False, observed=True).agg(n=("n", "sum"), t_min=("t_min", "min")).reset_index()


def main(entrada, salida, max_filas=None):
    salida = Path(salida); salida.mkdir(parents=True, exist_ok=True)
    pend, leidas, t0 = None, 0, time.time()
    for ch in pd.read_csv(entrada, names=COLS, usecols=[c for c in COLS if c != "dst_user"], chunksize=CHUNK,
                          dtype={"t": "int64"}, nrows=max_filas):
        leidas += len(ch)
        ch = ch[humano(ch["user"])]
        ch = ch.assign(day=((ch.t - 1) // 86400 + 1).astype("int16"), hour=(((ch.t - 1) % 86400) // 3600).astype("int8"),
                       n=1, t_min=ch.t).drop(columns="t")
        ch = agregar(ch)
        pend = ch if pend is None else agregar(pd.concat([pend, ch], ignore_index=True))
        ultimo = int(pend.day.max())
        for d in sorted(pend.day.unique()):
            if d < ultimo:
                pend[pend.day == d].to_parquet(salida / f"auth_dia_{d:02d}.parquet", index=False)
        pend = pend[pend.day == ultimo]
        print(f"{leidas:,} filas, dia {ultimo}, {time.time() - t0:.0f}s", file=sys.stderr, flush=True)
    if pend is not None and len(pend):
        pend.to_parquet(salida / f"auth_dia_{int(pend.day.max()):02d}.parquet", index=False)
    (salida / "FIN.txt").write_text(f"filas_leidas={leidas}\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None)

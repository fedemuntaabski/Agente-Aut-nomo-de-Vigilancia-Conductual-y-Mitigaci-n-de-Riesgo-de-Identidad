"""Piloto OpTC, controles: igual que extraer_ecar.py pero conserva el detalle para deduplicar.

Agrega `clave` (FILE: file_path en minusculas; FLOW: pid|dest_ip|dest_port), `ts_local` (timestamp eCAR
original, con offset) y `flow_primero` (True si el flujo seria el primero de su (host,pid,destino,puerto) en el
orden del archivo, o sea el que conservaba extraer_ecar.py). Filtrando `flow_primero` se reproduce exacto la
extraccion original; sin filtrar quedan todos los FLOW salientes para el control A.

    python scripts/optc/extraer_ecar_detalle.py ENTRADA.gz|ENTRADA.zip SALIDA.parquet
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from extraer_ecar import HUMANO, LOOPBACK, TIPO, abrir, traducir  # noqa: E402


def extraer(entrada: Path) -> pd.DataFrame:
    filas, ids, vistos_flow = [], set(), set()
    n = 0
    with abrir(entrada) as g:
        for linea in g:
            n += 1
            if HUMANO not in linea:
                continue
            e = json.loads(linea)
            usuario = e["principal"].split("\\", 1)[1].lower()
            if usuario.endswith("$") or e["id"] in ids:
                continue
            p = e.get("properties") or {}
            if e["object"] == "FLOW":
                if e["action"] != "START" or p.get("direction") != "outbound" or p.get("dest_ip") in LOOPBACK:
                    continue
                k = (e["hostname"], e.get("pid"), p.get("dest_ip"), p.get("dest_port"))
                primero = k not in vistos_flow
                vistos_flow.add(k)
                tipo, clave = "public_share_accessed", f"{e.get('pid')}|{p.get('dest_ip')}|{p.get('dest_port')}"
            else:
                tipo = traducir(e, vistos_flow)
                if tipo is None:
                    continue
                primero = True
                clave = str(p.get("file_path", "")).lower() if e["object"] == "FILE" else ""
            ids.add(e["id"])
            host = re.sub(r"\.systemia\.com$", "", e["hostname"], flags=re.I)
            filas.append((f"{host}|{usuario}", usuario, host, e["timestamp"], tipo, e["object"], e["action"], e["id"],
                          clave, primero))
    print(f"{entrada.name}: {n} lineas leidas, {len(filas)} eventos", file=sys.stderr)
    df = pd.DataFrame(filas, columns=["uid", "user", "host", "ts_local", "type", "src_object", "src_action", "id",
                                      "clave", "flow_primero"])
    df["time"] = pd.to_datetime(df["ts_local"], utc=True, format="ISO8601")
    df["location_country"] = "unknown"
    return df.sort_values("time", kind="stable").reset_index(drop=True)


if __name__ == "__main__":
    extraer(Path(sys.argv[1])).to_parquet(sys.argv[2], index=False)

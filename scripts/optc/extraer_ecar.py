"""Piloto OpTC, paso 1: eCAR (gz o zip con un gz) -> parquet chico en el vocabulario CLUE-LDS.

Misma tabla de traduccion que agent/collectors.py (archivo creado/escrito/renombrado/borrado,
proceso iniciado/terminado, conexion saliente, login/logout), sin leer ni inventar nada mas:
las lecturas de archivo no generan señal (como en el agente), y se descartan las cuentas de
sistema (NT AUTHORITY\\*, DWM, UMFD, cuentas de maquina `X$`) y los procesos de la denylist de
ruido del agente. Streaming: no descomprime a disco.

    python scripts/optc/extraer_ecar.py ENTRADA.gz|ENTRADA.zip SALIDA.parquet
"""
from __future__ import annotations

import gzip
import json
import re
import sys
import zipfile
from pathlib import Path

import pandas as pd

DENYLIST = (  # agent/config.py:DEFAULT_PROCESS_NOISE_DENYLIST (copiada: agent/ importa psutil)
    "svchost.exe", "explorer.exe", "dllhost.exe", "runtimebroker.exe", "searchindexer.exe", "searchapp.exe",
    "conhost.exe", "dwm.exe", "taskhostw.exe", "wmiprvse.exe", "backgroundtaskhost.exe", "sihost.exe",
    "ctfmon.exe", "textinputhost.exe",
)
TIPO = {
    ("FILE", "CREATE"): "file_created", ("FILE", "MODIFY"): "file_written", ("FILE", "WRITE"): "file_written",
    ("FILE", "RENAME"): "file_renamed", ("FILE", "DELETE"): "file_deleted",
    ("PROCESS", "CREATE"): "app_enabled", ("PROCESS", "TERMINATE"): "app_disabled",
    ("USER_SESSION", "LOGIN"): "login_successful", ("USER_SESSION", "LOGOUT"): "logout_occured",
}
HUMANO = '"principal":"SYSTEMIACOM\\\\'  # prefiltro barato antes del json.loads
LOOPBACK = {"127.0.0.1", "::1", "::", "0.0.0.0"}


def abrir(ruta: Path):
    if ruta.suffix == ".zip":
        z = zipfile.ZipFile(ruta)
        return gzip.open(z.open(z.infolist()[0]), "rt", encoding="utf-8", errors="replace")
    return gzip.open(ruta, "rt", encoding="utf-8", errors="replace")


def traducir(e: dict, vistos_flow: set) -> str | None:
    """Tipo CLUE del evento eCAR, o None si el agente no lo emitiria."""
    obj, acc, p = e["object"], e["action"], e.get("properties") or {}
    if obj == "FLOW":
        if acc != "START" or p.get("direction") != "outbound" or p.get("dest_ip") in LOOPBACK:
            return None
        clave = (e["hostname"], e.get("pid"), p.get("dest_ip"), p.get("dest_port"))  # set-diff del agente
        if clave in vistos_flow:
            return None
        vistos_flow.add(clave)
        return "public_share_accessed"
    tipo = TIPO.get((obj, acc))
    if tipo in ("app_enabled", "app_disabled") and Path(str(p.get("image_path", "")).replace("\\", "/")).name.lower() in DENYLIST:
        return None
    return tipo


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
            tipo = traducir(e, vistos_flow)
            if tipo is None:
                continue
            ids.add(e["id"])
            host = re.sub(r"\.systemia\.com$", "", e["hostname"], flags=re.I)
            filas.append((f"{host}|{usuario}", usuario, host, e["timestamp"], tipo, e["object"], e["action"], e["id"]))
    print(f"{entrada.name}: {n} lineas leidas, {len(filas)} eventos traducidos", file=sys.stderr)
    df = pd.DataFrame(filas, columns=["uid", "user", "host", "ts_local", "type", "src_object", "src_action", "id"])
    df["time"] = pd.to_datetime(df["ts_local"], utc=True, format="ISO8601")
    df["location_country"] = "unknown"  # eCAR no trae pais; CLUE tampoco en el 99,8 %
    return df.drop(columns="ts_local").sort_values("time", kind="stable").reset_index(drop=True)


if __name__ == "__main__":
    extraer(Path(sys.argv[1])).to_parquet(sys.argv[2], index=False)

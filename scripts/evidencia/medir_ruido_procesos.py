"""Ruido de procesos del agente (item 9): que emite ProcessCollector en esta maquina y de donde viene.

Sin requests HTTP: instancia el ProcessCollector real (denylist y coalescencia por defecto de agent/config.py),
sondea cada --intervalo s durante --segundos (en paralelo, sobre el mismo snapshot, el colector con la
coalescencia de consola del item 9, encendida por defecto en el agente nuevo) y clasifica cada senal app_enabled/app_disabled por:
  - dueno: el usuario del agente, otro usuario o SYSTEM/servicio (sin permiso de lectura = "desconocido");
  - sesion de Windows (ProcessIdToSessionId): 0 = servicios, la del agente = interactiva;
  - ancestro terminal: algun ancestro es un shell o terminal (bash, sh, cmd, powershell, pwsh, conhost,
    WindowsTerminal, claude, node, python): proceso lanzado desde una consola, no desde el escritorio.

    python scripts/evidencia/medir_ruido_procesos.py --segundos 180 --out salida.json
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from agent.collectors import PROCESS_STARTED, ProcessCollector  # noqa: E402
from agent.config import (  # noqa: E402
    DEFAULT_PROCESS_COALESCE_LIST,
    DEFAULT_PROCESS_CONSOLE_PARENTS,
    DEFAULT_PROCESS_NOISE_DENYLIST,
)
from agent.process_filter import _normalized_account_name  # noqa: E402

TERMINALES = {"bash.exe", "sh.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "conhost.exe", "windowsterminal.exe",
              "openconsole.exe", "mintty.exe", "claude.exe", "node.exe", "python.exe", "pythonw.exe"}


def sesion(pid: int) -> int | None:
    sid = ctypes.c_ulong()
    try:
        return sid.value if ctypes.windll.kernel32.ProcessIdToSessionId(pid, ctypes.byref(sid)) else None
    except (AttributeError, OSError):
        return None


def describir(pid: int) -> dict:
    info: dict = {"pid": pid, "sesion": sesion(pid)}
    try:
        p = psutil.Process(pid)
        info["nombre"] = p.name()
        try:
            info["dueno"] = _normalized_account_name(p.username())
        except (psutil.Error, OSError):
            info["dueno"] = None
        cadena = []
        try:
            for a in p.parents()[:8]:
                cadena.append(a.name().lower())
        except (psutil.Error, OSError):
            pass
        info["ancestros"] = cadena
    except (psutil.Error, OSError):
        info["vivo"] = False
    return info


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--segundos", type=float, default=180)
    ap.add_argument("--intervalo", type=float, default=1.0)
    ap.add_argument("--etiqueta", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    yo = _normalized_account_name(psutil.Process(os.getpid()).username())
    mi_sesion = sesion(os.getpid())
    iniciales = list(psutil.process_iter())
    # pc = agente sin la coalescencia de consola (item 9); pc_nuevo = con ella, sobre el MISMO snapshot.
    pc = ProcessCollector(DEFAULT_PROCESS_NOISE_DENYLIST, iniciales, coalesce_names=DEFAULT_PROCESS_COALESCE_LIST)
    pc_nuevo = ProcessCollector(DEFAULT_PROCESS_NOISE_DENYLIST, iniciales, coalesce_names=DEFAULT_PROCESS_COALESCE_LIST,
                                console_parents=DEFAULT_PROCESS_CONSOLE_PARENTS)
    senales_nuevo = []
    vistos: dict[int, dict] = {}
    senales = []
    t0 = time.time()
    while time.time() - t0 < a.segundos:
        procesos = list(psutil.process_iter())
        senales_nuevo += [{"t": round(time.time() - t0, 1), "tipo": s.event_type, "proceso": s.params.get("process"),
                           "dedup": s.dedup_key} for s in pc_nuevo.poll(procesos)]
        for s in pc.poll(procesos):
            pid = int(s.dedup_key.split(":")[-1]) if s.dedup_key.split(":")[-1].isdigit() else None
            if s.event_type == PROCESS_STARTED and pid is not None:
                vistos[pid] = describir(pid)
            d = vistos.get(pid, {}) if pid is not None else {}
            dueno = d.get("dueno")
            ses = d.get("sesion")
            senales.append({
                "t": round(time.time() - t0, 1), "tipo": s.event_type, "proceso": s.params.get("process"),
                "padre": s.params.get("padre"), "dedup": s.dedup_key,
                "dueno": "agente" if dueno == yo else ("desconocido" if dueno is None else "otro"),
                "sesion": "interactiva" if ses == mi_sesion else ("servicios" if ses == 0 else str(ses)),
                "terminal": any(x in TERMINALES for x in d.get("ancestros", [])),
            })
        time.sleep(a.intervalo)

    def tabla(clave):
        return dict(Counter(str(x[clave]) for x in senales).most_common())

    resumen = {
        "etiqueta": a.etiqueta, "segundos": a.segundos, "intervalo": a.intervalo, "n_senales": len(senales),
        "por_tipo": tabla("tipo"), "por_dueno": tabla("dueno"), "por_sesion": tabla("sesion"),
        "por_terminal": tabla("terminal"),
        "interactiva_sin_terminal": sum(1 for x in senales if x["sesion"] == "interactiva" and not x["terminal"]),
        "por_proceso": dict(Counter(x["proceso"] for x in senales).most_common(25)),
        "n_senales_con_coalescencia_de_consola": len(senales_nuevo),
        "por_proceso_con_coalescencia_de_consola": dict(Counter(x["proceso"] for x in senales_nuevo).most_common(25)),
        "senales": senales,
        "senales_con_coalescencia_de_consola": senales_nuevo,
    }
    Path(a.out).write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in resumen.items() if not k.startswith("senales")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

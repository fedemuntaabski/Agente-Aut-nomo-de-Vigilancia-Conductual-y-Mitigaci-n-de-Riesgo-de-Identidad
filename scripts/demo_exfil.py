"""Escenario de riesgo para la demo en vivo del agente PEP.

Genera actividad real y anómala sobre la carpeta vigilada (crear, modificar,
renombrar y borrar en ráfaga), imitando una exfiltración. El agente la detecta a
través del sistema de archivos, la envía al PDP y termina este proceso cuando el
nivel de riesgo llega a 'alto': la ventana de consola desaparece en vivo.

El marcador 'demo_exfil' de la línea de comandos es lo que la allowlist del
agente busca. No renombrar el archivo sin actualizar `AgentConfig.process_markers`.

Uso:
    python scripts/demo_exfil.py
    python scripts/demo_exfil.py --vpn RU      # ademas simula salida por otro pais
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from agent.config import COUNTRY_OVERRIDE_FILE, DEFAULT_WATCH_DIR, ISLOCALIP_OVERRIDE_FILE  # noqa: E402

CONTENIDO = "registro confidencial de la organizacion\n" * 50
VIDA_AUXILIAR_SEG = 2.5  # debe superar el --poll-interval del agente


def _lanzar_auxiliar() -> None:
    """Proceso efímero que aporta las señales app_enabled y app_disabled.

    Sin este par de señales el agregado diario se queda en 6 tipos distintos y
    el escenario no llega al nivel 'alto' antes de activar el país simulado.
    """
    subprocess.run([sys.executable, "-c", f"import time; time.sleep({VIDA_AUXILIAR_SEG})"],
                   check=False)


def ciclo_exfiltracion(carpeta: Path, indice: int, pausa: float) -> None:
    """Un ciclo: crear -> modificar -> comprimir -> renombrar -> borrar."""
    origen = carpeta / f"dump_{indice:02d}.dat"

    print(f"  [{indice:02d}] copiando registros...", flush=True)
    origen.write_text(CONTENIDO, encoding="utf-8")
    time.sleep(pausa)

    print(f"  [{indice:02d}] comprimiendo...", flush=True)
    origen.write_text(CONTENIDO * 2, encoding="utf-8")
    time.sleep(pausa)
    _lanzar_auxiliar()

    destino = carpeta / f"dump_{indice:02d}.tmp"
    print(f"  [{indice:02d}] preparando envio...", flush=True)
    origen.rename(destino)
    time.sleep(pausa)

    print(f"  [{indice:02d}] borrando rastros...", flush=True)
    destino.unlink()
    time.sleep(pausa)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Escenario de riesgo para la demo del PEP.")
    p.add_argument("--carpeta", type=Path, default=DEFAULT_WATCH_DIR, help="carpeta vigilada")
    p.add_argument("--ciclos", type=int, default=5, help="ciclos de exfiltracion a simular")
    p.add_argument("--pausa", type=float, default=1.5,
                   help="segundos entre operaciones (da tiempo al agente a reaccionar)")
    p.add_argument("--vpn", default=None,
                   help="codigo de pais a simular como IP de salida (ej. RU)")
    p.add_argument("--vpn-desde-ciclo", type=int, default=1,
                   help="ciclo a partir del cual se activa el pais simulado")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.carpeta.is_dir():
        print(f"ERROR: la carpeta vigilada no existe: {args.carpeta}", file=sys.stderr)
        return 1

    print("=" * 52)
    print("  EXFILTRACION DE DATOS EN CURSO")
    print(f"  origen: {args.carpeta}")
    print("=" * 52, flush=True)

    for indice in range(1, args.ciclos + 1):
        if args.vpn and indice == args.vpn_desde_ciclo:
            COUNTRY_OVERRIDE_FILE.write_text(args.vpn, encoding="utf-8")
            ISLOCALIP_OVERRIDE_FILE.write_text("false", encoding="utf-8")
            print(f"  >> saliendo por VPN ({args.vpn}), fuera de la red corporativa", flush=True)
        try:
            ciclo_exfiltracion(args.carpeta, indice, args.pausa)
        except PermissionError:
            print("  >> ACCESO DENEGADO: el agente restringio la carpeta", flush=True)
            return 2

    print("  exfiltracion completada (el agente no intervino)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

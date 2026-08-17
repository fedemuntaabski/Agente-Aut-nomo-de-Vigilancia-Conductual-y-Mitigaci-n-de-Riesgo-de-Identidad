"""Helper de presentacion compartido por las 6 escenas de demo grabada.

Sin logica de negocio: solo formatea banners de narracion en vivo y abre el
dashboard en el navegador. Pensado para grabacion en camara -- ver
docs/general/hoja_comandos_demo_grabada.md para el guion completo de las 6
escenas que lo importan.
"""
from __future__ import annotations

import argparse
import subprocess
import webbrowser
from pathlib import Path

TOTAL_ESCENAS = 6
DASHBOARD_URL_DEFAULT = "http://localhost:5173"


def banner_escena(n_escena: int, paso: int, texto: str, *, total_escenas: int = TOTAL_ESCENAS) -> None:
    """Banner uniforme de narracion: 'ESCENA n/total - Paso m: texto'."""
    linea = f"ESCENA {n_escena}/{total_escenas} - Paso {paso}: {texto}"
    ancho = max(60, len(linea) + 4)
    print()
    print("=" * ancho)
    print(f"  {linea}")
    print("=" * ancho, flush=True)


def abrir_dashboard(url: str, *, no_abrir: bool = False) -> None:
    """Abre `url` en el navegador default. Nunca rompe la escena si falla."""
    if no_abrir:
        print(f"  (navegador: no se abre, --no-abrir-navegador. URL: {url})", flush=True)
        return
    print(f"  Abriendo dashboard en el navegador: {url}", flush=True)
    try:
        abierto = webbrowser.open(url)
        if not abierto:
            print("  (no se pudo abrir automaticamente; abrir manualmente la URL de arriba)", flush=True)
    except Exception as exc:  # noqa: BLE001 - presentacion, nunca debe romper la demo
        print(f"  (fallo al abrir el navegador automaticamente: {exc}; abrir manualmente)", flush=True)


def agregar_flags_navegador(parser: argparse.ArgumentParser) -> None:
    """Agrega --dashboard-url y --no-abrir-navegador a un parser existente."""
    parser.add_argument("--dashboard-url", default=DASHBOARD_URL_DEFAULT,
                         help="base URL del dashboard frontend (default: %(default)s)")
    parser.add_argument("--no-abrir-navegador", dest="abrir_navegador", action="store_false",
                         default=True,
                         help="no abrir el navegador automaticamente al arrancar la escena")


def abrir_explorer(carpeta: Path, *, no_abrir: bool = False) -> None:
    """Abre el Explorador de Windows en `carpeta`. Nunca rompe la escena si falla.

    Posicion de ventana no se automatiza: Explorer persiste posicion/tamano por
    carpeta entre corridas, asi que alcanza con acomodarla una vez en el ensayo.
    Refresh en vivo tampoco se automatiza: NTFS local refresca solo via
    ReadDirectoryChangesW -- confirmar en corrida real, no asumir.
    """
    if no_abrir:
        print(f"  (explorer: no se abre, --no-abrir-explorer. Carpeta: {carpeta})", flush=True)
        return
    carpeta.mkdir(parents=True, exist_ok=True)
    print(f"  Abriendo Explorador de Windows en: {carpeta}", flush=True)
    try:
        # explorer.exe devuelve returncode 1 incluso al abrir bien (rareza de
        # Windows) -- no chequear returncode, solo capturar fallo de spawn.
        subprocess.Popen(["explorer.exe", str(carpeta)])
    except Exception as exc:  # noqa: BLE001 - presentacion, nunca debe romper la demo
        print(f"  (fallo al abrir el explorador automaticamente: {exc}; abrir manualmente)", flush=True)


def agregar_flag_explorer(parser: argparse.ArgumentParser) -> None:
    """Agrega --no-abrir-explorer a un parser existente."""
    parser.add_argument("--no-abrir-explorer", dest="abrir_explorer", action="store_false",
                         default=True,
                         help="no abrir el Explorador de Windows automaticamente al arrancar la escena")

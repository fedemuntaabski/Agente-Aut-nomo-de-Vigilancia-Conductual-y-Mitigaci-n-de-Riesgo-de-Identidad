"""Ensayo del guion de demo del agente PEP, sin tocar la máquina ni Redis.

Reproduce in-process, contra el motor real, la secuencia de señales que produce
la demo (arranque del agente + scripts/demo_exfil.py + país simulado) y muestra
en qué evento se alcanza cada nivel y qué acción dispararía el PEP.

El agente sella los eventos con la hora declarada por `--hora-simulada`
(`agent.collectors.time_provider`), así que la curva NO depende de la hora real
de ejecución: `--hora-art` sólo simula el reloj de la máquina y debe dar el
mismo resultado con cualquier valor. Ese es el chequeo central de este ensayo.

Sin override (`--sin-override`) se cae al comportamiento anterior, en el que el
score depende de `avg_hour` y `off_hours_ratio` del agregado diario y la curva
cambia con el horario (calentamiento de 13 eventos, 5 ciclos de exfiltración):

    06:00 ART  ->  calentamiento 'bajo' (6.5),  la exfiltración no pasa de 'medio'
    11:00 ART  ->  calentamiento 'bajo' (16.6), 'alto' en el ciclo 5
    16:00 ART  ->  calentamiento ya 'medio' (62), 'alto' desde el ciclo 1

El país simulado lleva a 'critico' (~98) en cualquier horario: dos países
distintos en el mismo día es la señal más fuerte del IsolationForest.

Usa el stand-in de Redis en memoria (SCORING_FAKE_REDIS=1), igual que
scripts/run_regression_test.py, así que no necesita infraestructura levantada.

Uso:
    python scripts/ensayo_demo_pep.py                     # guion de la demo
    python scripts/ensayo_demo_pep.py --hora-art 16       # simula correrlo a las 16
    python scripts/ensayo_demo_pep.py --sin-override      # fallback: hora real
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("SCORING_FAKE_REDIS", "1")
# Los eventos llevan la hora simulada (+45 s por evento), que cae fuera de la ventana
# -90 d / +5 min de EventoIn; igual que run_regression_test.py, solo dentro de este script.
os.environ.setdefault("SCORING_DISABLE_TIME_WINDOW", "1")

REPO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_DIR / "api"))
sys.path.insert(0, str(REPO_DIR))

from fastapi.testclient import TestClient  # noqa: E402

# Igual que run_regression_test.py: app.scoring.main importa tensorflow de forma
# indirecta y en Windows debe cargarse antes que pandas/numpy.
from app.scoring.main import app  # noqa: E402

from agent import collectors as col  # noqa: E402
from agent.enforcement import NIVEL_DENEGAR_CARPETA, NIVEL_TERMINAR_PROCESO, _alcanza  # noqa: E402

UID_ENSAYO = "ensayo-pep"
HORA_SIMULADA_DEMO = 11  # hora ART que el agente declara durante la demo
CALENTAMIENTO = 4  # repeticiones de (file_written, app_enabled)
CICLO_EXFILTRACION = (col.FILE_CREATED, col.FILE_WRITTEN, col.PROCESS_STARTED,
                      col.PROCESS_ENDED, col.FILE_RENAMED, col.FILE_DELETED)
LIMITE_COBERTURA_LSTM = 50


def acciones_previstas(nivel: str | None) -> str:
    """Qué haría el PEP en ese nivel, sin inspeccionar la máquina real."""
    if nivel is None:
        return "-"
    acciones = []
    if _alcanza(nivel, NIVEL_TERMINAR_PROCESO):
        acciones.append("terminar demo_exfil")
    if _alcanza(nivel, NIVEL_DENEGAR_CARPETA):
        acciones.append("denegar carpeta")
    return " + ".join(acciones) if acciones else "-"


def construir_guion(ciclos_exfil: int, ciclos_vpn: int) -> list[tuple[str, str]]:
    guion = [("calentamiento", col.SESSION_STARTED)]
    for _ in range(CALENTAMIENTO):
        guion += [("calentamiento", col.FILE_WRITTEN), ("calentamiento", col.PROCESS_STARTED)]
    guion.append(("exfiltracion", col.PROCESS_STARTED))  # arranca demo_exfil
    for _ in range(ciclos_exfil):
        guion += [("exfiltracion", tipo) for tipo in CICLO_EXFILTRACION]
    guion.append(("vpn", "__vpn__"))
    for _ in range(ciclos_vpn):
        guion += [("vpn", tipo) for tipo in CICLO_EXFILTRACION]
    return guion


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Ensayo del guion de demo del agente PEP.")
    p.add_argument("--hora-art", type=int, default=None,
                   help="hora local argentina del reloj de la maquina a simular "
                        "(default: hora actual); con el override activo no debe "
                        "cambiar el resultado")
    p.add_argument("--hora-simulada", type=int, default=HORA_SIMULADA_DEMO,
                   help="hora local argentina que el agente fuerza en los eventos "
                        "(--hora-simulada de agent.main)")
    p.add_argument("--sin-override", action="store_true",
                   help="fallback: sella los eventos con la hora real (comportamiento previo)")
    p.add_argument("--ciclos-exfil", type=int, default=5)
    p.add_argument("--ciclos-vpn", type=int, default=1)
    p.add_argument("--pais", default="AR")
    p.add_argument("--pais-vpn", default="RU")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    reloj_real = datetime.now(timezone.utc)
    if args.hora_art is not None:
        reloj_real = col.base_simulada(args.hora_art, reloj_real)
    base = reloj_real if args.sin_override else col.base_simulada(args.hora_simulada, reloj_real)

    guion = construir_guion(args.ciclos_exfil, args.ciclos_vpn)
    pais = args.pais
    local = True
    hitos: dict[str, int] = {}
    n = 0

    with TestClient(app) as client:
        admin_key = os.getenv("SCORING_ADMIN_KEY")
        if admin_key:
            client.headers["X-API-Key"] = admin_key
        client.post(f"/usuarios/{UID_ENSAYO}/reset")

        origen = "hora real (sin override)" if args.sin_override else "--hora-simulada"
        print(f"Reloj de la maquina simulado: {(reloj_real.hour - 3) % 24:02d}:00 ART")
        print(f"Eventos sellados a las {(base.hour - 3) % 24:02d}:00 ART "
              f"({base.hour:02d}:00 UTC) por {origen}")
        print(f"{'#':>3}  {'fase':<14} {'tipo':<17} {'score':>7}  {'nivel':<8} "
              f"{'aprendizaje':<16} accion del PEP")
        print("-" * 88)

        for fase, tipo in guion:
            if tipo == "__vpn__":
                pais = args.pais_vpn
                local = False
                print(f"     >> se activa el pais simulado ({pais})")
                continue
            n += 1
            evento = {
                "id": 900_000 + n,
                "time": (base + timedelta(seconds=45 * n)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "uid": UID_ENSAYO, "uidType": "name", "type": tipo, "params": {},
                "location": {"countryCode": pais}, "role": None, "isLocalIP": local,
            }
            resp = client.post("/eventos", json=evento)
            resp.raise_for_status()
            veredicto = resp.json()
            nivel = veredicto["nivel_sugerido"]
            hitos.setdefault(nivel, n)
            aprendizaje = (f"si ({veredicto['total_events']}/{veredicto['umbral_aprendizaje']})"
                           if veredicto["en_aprendizaje"] else "no")
            print(f"{n:>3}  {fase:<14} {tipo:<17} {veredicto['risk_score_hibrido']:>7.2f}  "
                  f"{nivel:<8} {aprendizaje:<16} {acciones_previstas(nivel)}")

        final = client.get(f"/usuarios/{UID_ENSAYO}/score").json()

    print()
    for nivel in ("bajo", "medio", "alto", "critico"):
        if nivel in hitos:
            print(f"  primer '{nivel}': evento #{hitos[nivel]}")
    print(f"  eventos totales: {n} (cobertura '{final['cobertura']}')")

    if n >= LIMITE_COBERTURA_LSTM:
        print(f"  AVISO: con {LIMITE_COBERTURA_LSTM}+ eventos se completa un chunk LSTM y el "
              f"score deja de ser IsoForest puro. Reducir --ciclos-exfil.")
    faltantes = [nivel for nivel in ("alto", "critico") if nivel not in hitos]
    if faltantes:
        print(f"  AVISO: el guion no alcanza {faltantes}. Ajustar --ciclos-exfil o el horario.")
        return 1
    print("  El guion cierra el ciclo PDP->PEP: se alcanzan 'alto' y 'critico'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

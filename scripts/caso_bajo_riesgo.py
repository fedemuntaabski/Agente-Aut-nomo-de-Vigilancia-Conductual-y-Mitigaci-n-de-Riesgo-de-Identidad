"""Caso "bueno" de la demo: usuario normal, bajo riesgo, sin exfiltracion.

Contraparte de scripts/demo_exfil.py / scripts/ensayo_demo_pep.py: reproduce
in-process (mismo motor real, mismo mecanismo que ensayo_demo_pep.py) una
sesion de actividad cotidiana -- login, algunos archivos escritos, un par de
procesos normales -- sin ciclos de exfiltracion ni cambio de pais, y muestra
que el nivel se mantiene en 'bajo' (o a lo sumo 'medio') durante toda la
sesion, nunca 'alto'/'critico'. Sirve para mostrar el contraste lado a lado
con el guion de alto riesgo en la misma demo.

Usa el stand-in de Redis en memoria (SCORING_FAKE_REDIS=1), igual que
ensayo_demo_pep.py: no toca la maquina ni requiere infraestructura levantada.

Uso:
    python scripts/caso_bajo_riesgo.py                  # jornada normal, hora 11 ART
    python scripts/caso_bajo_riesgo.py --hora-simulada 16
    python scripts/caso_bajo_riesgo.py --eventos 40      # jornada mas larga
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("SCORING_FAKE_REDIS", "1")

REPO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_DIR / "api"))
sys.path.insert(0, str(REPO_DIR))

from fastapi.testclient import TestClient  # noqa: E402

# Igual que ensayo_demo_pep.py: app.scoring.main importa tensorflow de forma
# indirecta y en Windows debe cargarse antes que pandas/numpy.
from app.scoring.main import app  # noqa: E402

from agent import collectors as col  # noqa: E402

UID_BAJO_RIESGO = "usuario-normal-demo"
HORA_SIMULADA_DEFAULT = 11  # misma hora que el guion de alto riesgo, para comparar en igualdad de condiciones
PAIS_DEFAULT = "AR"

# Jornada tipica: login, un ratito de archivos/procesos normales espaciados,
# sin rafagas de create/rename/delete ni procesos de exfiltracion.
CICLO_NORMAL = (col.FILE_WRITTEN, col.PROCESS_STARTED, col.PROCESS_ENDED)


def construir_guion(eventos: int) -> list[str]:
    guion = [col.SESSION_STARTED]
    while len(guion) - 1 < eventos:
        guion.extend(CICLO_NORMAL)
    return guion[: eventos + 1]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Caso bueno de la demo: usuario normal, bajo riesgo (contraparte de demo_exfil.py)."
    )
    p.add_argument("--hora-simulada", type=int, default=HORA_SIMULADA_DEFAULT,
                   help="hora local argentina con la que se sellan los eventos (default: 11, igual "
                        "que el guion de alto riesgo, para comparar en igualdad de condiciones)")
    p.add_argument("--eventos", type=int, default=25,
                   help="cantidad de eventos de actividad normal a simular (default: 25)")
    p.add_argument("--pais", default=PAIS_DEFAULT)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    reloj_real = datetime.now(timezone.utc)
    base = col.base_simulada(args.hora_simulada, reloj_real)
    guion = construir_guion(args.eventos)

    with TestClient(app) as client:
        admin_key = os.getenv("SCORING_ADMIN_KEY")
        if admin_key:
            client.headers["X-API-Key"] = admin_key
        client.post(f"/usuarios/{UID_BAJO_RIESGO}/reset")

        print(f"Eventos sellados a las {(base.hour - 3) % 24:02d}:00 ART ({base.hour:02d}:00 UTC)")
        print(f"{'#':>3}  {'tipo':<17} {'score':>7}  {'nivel':<8} accion_id")
        print("-" * 60)

        niveles_vistos: set[str] = set()
        for n, tipo in enumerate(guion, start=1):
            evento = {
                "id": 800_000 + n,
                "time": (base + timedelta(minutes=3 * n)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "uid": UID_BAJO_RIESGO, "uidType": "name", "type": tipo, "params": {},
                "location": {"countryCode": args.pais}, "role": None, "isLocalIP": True,
            }
            resp = client.post("/eventos", json=evento)
            resp.raise_for_status()
            veredicto = resp.json()
            nivel = veredicto["nivel_sugerido"]
            if nivel:
                niveles_vistos.add(nivel)
            print(f"{n:>3}  {tipo:<17} {veredicto['risk_score_hibrido']:>7.2f}  "
                  f"{nivel!s:<8} {veredicto.get('accion_id') or '-'}")

        final = client.get(f"/usuarios/{UID_BAJO_RIESGO}/score").json()

    print()
    print(f"  niveles alcanzados durante la jornada: {sorted(niveles_vistos) or ['(sin score aun)']}")
    print(f"  eventos totales: {len(guion)} (cobertura '{final['cobertura']}')")

    if niveles_vistos & {"alto", "critico"}:
        print("  AVISO: la jornada normal alcanzo 'alto'/'critico' -- no sirve como contraste "
              "del caso bueno. Revisar --hora-simulada o el ciclo de eventos.")
        return 1
    print("  Caso bueno confirmado: la jornada normal se mantiene en 'bajo'/'medio', "
          "nunca dispara enforcement. Correr junto a ensayo_demo_pep.py para el contraste.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

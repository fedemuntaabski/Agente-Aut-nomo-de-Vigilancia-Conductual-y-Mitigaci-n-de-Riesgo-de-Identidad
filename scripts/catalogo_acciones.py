"""Recorre el catalogo completo de 6 acciones de enforcement (config_store.ACCIONES_VALIDAS),
no solo las 2 que ejercitan demo_exfil.py / ensayo_demo_pep.py (terminar_procesos,
denegar_carpeta).

Reutiliza el guion calibrado de ensayo_demo_pep.py (mismo motor real, mismo
mecanismo in-process via TestClient, SCORING_FAKE_REDIS=1) para llevar el score
por los 4 niveles (bajo/medio/alto/critico), pero antes de cada corrida
reconfigura el mapeo nivel->accion_id via PUT /config/acciones para que, en 2
pasadas, se vean las 6 acciones del catalogo:

    pasada 1: bajo=alertar        medio=suspender_proceso  alto=terminar_procesos    critico=denegar_carpeta
    pasada 2: bajo=alertar        medio=notificar_admin    alto=terminar_y_denegar   critico=denegar_carpeta

No ejecuta ninguna accion real sobre la maquina (no hay agente de por medio,
solo se lee el accion_id que la API devuelve por evento). Restaura el mapeo
nivel->accion_id original (el que estaba configurado en Redis/fake-Redis antes
de correr) al finalizar, incluso si el guion falla a mitad de camino.

Uso:
    python scripts/catalogo_acciones.py
    python scripts/catalogo_acciones.py --hora-simulada 16
"""
from __future__ import annotations

import os
import sys
from datetime import timedelta, datetime, timezone
from pathlib import Path

os.environ.setdefault("SCORING_FAKE_REDIS", "1")

REPO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_DIR / "api"))
sys.path.insert(0, str(REPO_DIR))
sys.path.insert(0, str(REPO_DIR / "scripts"))

from fastapi.testclient import TestClient  # noqa: E402

from app.scoring.main import app  # noqa: E402
from app.scoring.config_store import ACCIONES_VALIDAS  # noqa: E402

from ensayo_demo_pep import HORA_SIMULADA_DEMO, construir_guion  # noqa: E402
from agent import collectors as col  # noqa: E402
import argparse  # noqa: E402

UID_CATALOGO = "catalogo-acciones-demo"

# 2 pasadas cubren las 6 acciones validas sin repetir en el mismo nivel.
PASADAS = (
    {"bajo": "alertar", "medio": "suspender_proceso", "alto": "terminar_procesos", "critico": "denegar_carpeta"},
    {"bajo": "alertar", "medio": "notificar_admin", "alto": "terminar_y_denegar", "critico": "denegar_carpeta"},
)


def correr_pasada(client: TestClient, mapeo: dict[str, str], base, ciclos_exfil: int, ciclos_vpn: int) -> dict[str, str]:
    resp = client.put("/config/acciones", json=mapeo)
    resp.raise_for_status()

    client.post(f"/usuarios/{UID_CATALOGO}/reset")
    guion = construir_guion(ciclos_exfil, ciclos_vpn)

    pais = "AR"
    local = True
    accion_por_nivel: dict[str, str] = {}
    n = 0
    for _fase, tipo in guion:
        if tipo == "__vpn__":
            pais = "RU"
            local = False
            continue
        n += 1
        evento = {
            "id": 700_000 + n,
            "time": (base + timedelta(seconds=45 * n)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "uid": UID_CATALOGO, "uidType": "name", "type": tipo, "params": {},
            "location": {"countryCode": pais}, "role": None, "isLocalIP": local,
        }
        resp = client.post("/eventos", json=evento)
        resp.raise_for_status()
        veredicto = resp.json()
        nivel = veredicto["nivel_sugerido"]
        accion = veredicto.get("accion_id")
        if nivel and accion and nivel not in accion_por_nivel:
            accion_por_nivel[nivel] = accion
    return accion_por_nivel


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Recorre el catalogo completo de 6 acciones de enforcement.")
    p.add_argument("--hora-simulada", type=int, default=HORA_SIMULADA_DEMO,
                   help="hora local argentina con la que se sellan los eventos (default: 11, "
                        "misma calibracion que ensayo_demo_pep.py)")
    p.add_argument("--ciclos-exfil", type=int, default=5)
    p.add_argument("--ciclos-vpn", type=int, default=1)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    hora = args.hora_simulada

    with TestClient(app) as client:
        admin_key = os.getenv("SCORING_ADMIN_KEY")
        if admin_key:
            client.headers["X-API-Key"] = admin_key

        base = col.base_simulada(hora, datetime.now(timezone.utc))
        mapeo_original = client.get("/config/acciones").json()

        vistas: dict[str, str] = {}
        try:
            print(f"{'accion_id':<20} {'nivel usado para llegar':<25} pasada")
            print("-" * 60)
            for i, mapeo in enumerate(PASADAS, start=1):
                resultado = correr_pasada(client, mapeo, base, args.ciclos_exfil, args.ciclos_vpn)
                for nivel, accion in resultado.items():
                    if accion not in vistas:
                        vistas[accion] = nivel
                        print(f"{accion:<20} {nivel:<25} {i}")
        finally:
            client.put("/config/acciones", json=mapeo_original)

    print()
    faltantes = [a for a in ACCIONES_VALIDAS if a not in vistas]
    if faltantes:
        print(f"  AVISO: no se disparo(n) {faltantes}. Revisar mapeo de PASADAS o el guion.")
        return 1
    print(f"  Catalogo completo demostrado: {len(vistas)}/{len(ACCIONES_VALIDAS)} acciones.")
    print("  Mapeo nivel->accion_id restaurado al original.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

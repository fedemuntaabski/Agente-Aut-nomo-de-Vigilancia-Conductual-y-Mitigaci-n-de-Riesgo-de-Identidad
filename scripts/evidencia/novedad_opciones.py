"""T4b (devolucion del 90 %): opciones de la deteccion de novedad, puntuadas con puntuar.py sobre CLUE DEV.

    python scripts/evidencia/novedad_opciones.py --opcion {0,1,2,3,4} [--holdout]

0 vigente (cuantil movil FPR 0,05; eleva a alto)
1 no cuenta como nuevo lo que el propio usuario crea (file_created sobre un recurso no visto)
2 solo cuenta una carpeta si ya existia antes de hoy en la poblacion evaluada (alguien la toco un dia previo)
3 cuantil con FPR 0,01
4 informativa: SCORING_DETECTOR_NOVEDAD=1 (en la explicacion, sin elevar el nivel)

Escribe data/benchmark/ampliado/scores_t4b_o<N>.parquet. Las opciones 1 y 2 parchean novedad_service.actualizar solo
en este proceso (no tocan el servicio de produccion).
"""
import argparse
import os
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--opcion", type=int, choices=range(5), required=True)
ap.add_argument("--holdout", action="store_true")
ap.add_argument("--tag", default=None)
args = ap.parse_args()

os.environ["SCORING_TERCER_MODELO"] = ""
os.environ.setdefault("SCORING_PAIS_NUEVO_NIVEL", "0")  # T4b se mide sin la regla de ubicacion (T4c)
os.environ["SCORING_DETECTOR_NOVEDAD"] = "1" if args.opcion == 4 else "nivel"
if args.opcion == 3:
    os.environ["SCORING_NOVEDAD_NIVEL_FPR"] = "0.01"

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "benchmark"))
import puntuar  # noqa: E402
from app.scoring import novedad_service as ns  # noqa: E402

_original = ns.actualizar

if args.opcion == 1:
    def actualizar(estado, event, fecha):
        r = ns.recurso_de(event)
        if event["type"] == "file_created" and r is not None and estado is not None and r not in estado["vistos"]:
            estado["vistos"][r] = fecha  # lo creo el usuario: queda visto sin contar como nuevo
        return _original(estado, event, fecha)
    ns.actualizar = actualizar

if args.opcion == 2:
    primera_vez: dict[str, str] = {}  # recurso -> primer dia en que lo toco alguien de la poblacion evaluada

    def actualizar(estado, event, fecha):
        r = ns.recurso_de(event)
        previa = primera_vez.setdefault(r, fecha) if r is not None else None
        if r is not None and r.startswith("carpeta:") and previa == fecha and estado is not None \
                and r not in estado["vistos"]:
            estado["vistos"][r] = fecha  # carpeta que nadie toco antes de hoy: no preexistente, no cuenta
        return _original(estado, event, fecha)
    ns.actualizar = actualizar

sys.argv = ["puntuar.py", "--run", "ampliado", "--tag", args.tag or f"t4b_o{args.opcion}"] + (["--holdout"] if args.holdout else [])
puntuar.main()

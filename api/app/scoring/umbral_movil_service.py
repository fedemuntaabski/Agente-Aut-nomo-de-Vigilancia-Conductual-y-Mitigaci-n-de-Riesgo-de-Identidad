"""Umbral por cuantil móvil (PDP), solo con SCORING_UMBRAL_MOVIL=1 (default apagado = v1 exacto).

Validado sin etiquetas en LANL 2015 (23_validacion_umbral_movil.md) y medido offline en CLUE DEV con el pipeline del
flag Markov (29_umbral_movil_api.md). En esta entrega es **informativo**: `GET /usuarios/{uid}/score` expone el
umbral del día y si el score lo supera; `nivel_sugerido` no cambia (decide el autor).

- Cada cierre de día de cualquier uid agrega `[fecha, score]` a la lista Redis global `scoring:umbral_movil:scores`
  (LPUSH + LTRIM a MAX_MUESTRAS). Es estado de la API, igual que el resto de `scoring:*`.
- Umbral = cuantil (1 - FPR) de los scores de días cerrados en los últimos VENTANA_DIAS días, sin el día en curso.
- Cold start (la demo tiene pocos usuarios): con menos de MIN_MUESTRAS en la ventana se usa COLD_START, el cuantil
  0,95 de los scores decaídos de días reales de train de CLUE con el flag Markov (60,88, `29_` §2); configurable.
"""
from __future__ import annotations

import json
import os
from datetime import date

import numpy as np

from app.scoring.redis_state import UMBRAL_MOVIL_KEY_PREFIX, get_redis_client

UMBRAL_MOVIL_KEY = f"scoring:{UMBRAL_MOVIL_KEY_PREFIX}scores"
MAX_MUESTRAS = 20_000


def _env_float(nombre: str, default: float) -> float:
    try:
        return float(os.environ.get(nombre, default))
    except ValueError:
        return default


def umbral_movil_activo() -> bool:
    return os.environ.get("SCORING_UMBRAL_MOVIL", "").strip() == "1"


def parametros() -> dict:
    return {"ventana_dias": int(_env_float("SCORING_UMBRAL_MOVIL_VENTANA", 30)),
            "fpr": _env_float("SCORING_UMBRAL_MOVIL_FPR", 0.05),
            "min_muestras": int(_env_float("SCORING_UMBRAL_MOVIL_MIN", 50)),
            "cold_start": _env_float("SCORING_UMBRAL_MOVIL_COLD_START", 60.88)}


def registrar_dia(fecha: str, score: float) -> None:
    cliente = get_redis_client()
    cliente.lpush(UMBRAL_MOVIL_KEY, json.dumps([fecha, float(score)]))
    cliente.ltrim(UMBRAL_MOVIL_KEY, 0, MAX_MUESTRAS - 1)


def umbral(hoy: str) -> tuple[float, bool]:
    """(umbral, es_cold_start) para el día `hoy` (YYYY-MM-DD)."""
    p = parametros()
    d = date.fromisoformat(hoy)
    scores = [s for f, s in (json.loads(x) for x in get_redis_client().lrange(UMBRAL_MOVIL_KEY, 0, -1))
              if 0 < (d - date.fromisoformat(f)).days <= p["ventana_dias"]]
    if len(scores) < p["min_muestras"]:
        return p["cold_start"], True
    return float(np.quantile(scores, 1 - p["fpr"])), False

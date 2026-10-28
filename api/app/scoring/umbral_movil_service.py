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


def registrar_dia(fecha: str, score: float, clave: str = UMBRAL_MOVIL_KEY) -> None:
    cliente = get_redis_client()
    cliente.lpush(clave, json.dumps([fecha, float(score)]))
    cliente.ltrim(clave, 0, MAX_MUESTRAS - 1)


def cuantil(clave: str, hoy: str, ventana_dias: int, fpr: float, min_muestras: int) -> float | None:
    """Cuantil (1 - fpr) de los valores de `clave` en los `ventana_dias` días previos a `hoy`; None si hay menos de
    `min_muestras`. Lo usan este umbral y la novedad de destino al nivel (novedad_service, SCORING_DETECTOR_NOVEDAD=nivel)."""
    d = date.fromisoformat(hoy)
    vals = [s for f, s in (json.loads(x) for x in get_redis_client().lrange(clave, 0, -1))
            if 0 < (d - date.fromisoformat(f)).days <= ventana_dias]
    return float(np.quantile(vals, 1 - fpr)) if len(vals) >= min_muestras else None


def umbral(hoy: str) -> tuple[float, bool]:
    """(umbral, es_cold_start) para el día `hoy` (YYYY-MM-DD)."""
    p = parametros()
    q = cuantil(UMBRAL_MOVIL_KEY, hoy, p["ventana_dias"], p["fpr"], p["min_muestras"])
    return (p["cold_start"], True) if q is None else (q, False)

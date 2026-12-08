"""3c (docs/implementacion_20261208/02_preregistro.md): variantes de calibración y decaimiento, apagadas por defecto.

- SCORING_CALIBRACION_SIEMPRE=1: en el camino `iso`, `markov_calibrar` también sin 3 días de historia (una sola escala).
- SCORING_DECAY_SIN_DILUIR=1: score = max(score del día, score con decaimiento); el arrastre queda, el pico de hoy no
  se promedia con los días previos.
"""
from __future__ import annotations

import os


def umbral_arranque() -> float | None:
    """Item 7 (docs/evaluacion_comparticion_20261209/03_preregistro_mejoras.md): SCORING_ARRANQUE_UMBRAL=T hace que, sin
    3 dias de historia, el nivel por score o piso solo llegue a alto si el score es >= T. Vacio o 0: apagado."""
    v = os.environ.get("SCORING_ARRANQUE_UMBRAL", "").strip()
    return float(v) if v and float(v) > 0 else None


def limitar_arranque(nivel: str, score: float, con_historia: bool, umbral: float | None) -> str:
    return "medio" if umbral is not None and not con_historia and nivel in ("alto", "critico") and score < umbral else nivel


def calibracion_siempre() -> bool:
    return os.environ.get("SCORING_CALIBRACION_SIEMPRE", "").strip() == "1"


def decay_sin_diluir() -> bool:
    return os.environ.get("SCORING_DECAY_SIN_DILUIR", "").strip() == "1"

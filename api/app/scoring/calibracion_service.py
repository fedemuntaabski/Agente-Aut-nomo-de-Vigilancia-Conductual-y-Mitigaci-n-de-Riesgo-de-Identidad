"""3c (docs/implementacion_20261208/02_preregistro.md): variantes de calibración y decaimiento, apagadas por defecto.

- SCORING_CALIBRACION_SIEMPRE=1: en el camino `iso`, `markov_calibrar` también sin 3 días de historia (una sola escala).
- SCORING_DECAY_SIN_DILUIR=1: score = max(score del día, score con decaimiento); el arrastre queda, el pico de hoy no
  se promedia con los días previos.
"""
from __future__ import annotations

import os


def calibracion_siempre() -> bool:
    return os.environ.get("SCORING_CALIBRACION_SIEMPRE", "").strip() == "1"


def decay_sin_diluir() -> bool:
    return os.environ.get("SCORING_DECAY_SIN_DILUIR", "").strip() == "1"

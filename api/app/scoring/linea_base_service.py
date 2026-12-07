"""D1, puerta de línea base propia (docs/implementacion_20261208/03_d1.md). La lógica vive en
`_score_common` (compartida con scripts/benchmark/puntuar.py); acá solo el flag y los parámetros.

- SCORING_PUERTA_LINEA_BASE: encendida por defecto; "0" la apaga sin redeploy de código.
- Parámetros (factor, ventana_dias, min_dias): "puerta_linea_base" de config_score_hibrido.json; sin la clave (config
  regenerado por un reentrenamiento viejo), los preregistrados.
"""
from __future__ import annotations

import os

from app.scoring.artifacts import score_common


def puerta_activa() -> bool:
    return os.environ.get("SCORING_PUERTA_LINEA_BASE", "").strip() != "0"


def parametros(config: dict) -> dict:
    p = config.get("puerta_linea_base") or {}
    return {k: p.get(k, v) for k, v in score_common.PUERTA_LINEA_BASE_DEFAULT.items()}

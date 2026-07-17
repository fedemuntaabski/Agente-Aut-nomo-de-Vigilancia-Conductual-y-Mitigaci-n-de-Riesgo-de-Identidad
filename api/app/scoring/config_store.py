"""Umbrales de `nivel_sugerido`, editables en caliente vía PUT /config/umbrales.

`w_iso`, `vida_media_dias` y la regla de piso quedan fijos (no fueron
pedidos como configurables) y se leen siempre de `config_score_hibrido.json`
a través de `artifacts.config`. Solo los rangos de `umbrales` se pueden
sobreescribir, persistidos en Redis con fallback al JSON de artefactos.
"""
from __future__ import annotations

import json

from app.scoring.artifacts import Artifacts
from app.scoring.redis_state import get_redis_client

UMBRALES_REDIS_KEY = "scoring:config:umbrales"
NIVEL_ORDEN = ["bajo", "medio", "alto", "critico"]


def get_umbrales(artifacts: Artifacts) -> dict[str, tuple[float, float]]:
    raw = get_redis_client().get(UMBRALES_REDIS_KEY)
    data = json.loads(raw) if raw else artifacts.config["umbrales"]
    return {nivel: (float(rango[0]), float(rango[1])) for nivel, rango in data.items()}


def set_umbrales(umbrales: dict[str, tuple[float, float]]) -> None:
    _validate_umbrales(umbrales)
    get_redis_client().set(UMBRALES_REDIS_KEY, json.dumps({nivel: list(rango) for nivel, rango in umbrales.items()}))


def _validate_umbrales(umbrales: dict[str, tuple[float, float]]) -> None:
    if set(umbrales.keys()) != set(NIVEL_ORDEN):
        raise ValueError(f"umbrales debe tener exactamente los niveles {NIVEL_ORDEN}")

    ordered = [umbrales[nivel] for nivel in NIVEL_ORDEN]
    if ordered[0][0] != 0.0:
        raise ValueError("el umbral de 'bajo' debe empezar en 0.0")
    for low, high in ordered:
        if low >= high:
            raise ValueError(f"rango invalido: [{low}, {high})")
    for (_, high), (next_low, _) in zip(ordered, ordered[1:]):
        if high != next_low:
            raise ValueError(f"los rangos deben ser contiguos, sin huecos ni solapes ({high} != {next_low})")
    if ordered[-1][1] < 100.0:
        raise ValueError("el umbral de 'critico' debe cubrir hasta >=100.0")

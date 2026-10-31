"""Cola por cuenta (P-88, SCORING_COLA_CUENTA=1): clases de senal distintas de un uid en los ultimos 7 dias.

Lleva al producto la acumulacion por cuenta de 60_guide_acumulacion.md, con la ventana elegida en GUIDE Train y exigiendo
>= 2 clases (68_cola_cuenta.md). Son clases, no modelos: ISO y cada clase de novedad cuentan aparte. Solo ordena la
atencion del analista: **no cambia `nivel_sugerido` ni la accion**.

Estado por uid (`UserScoringState.cola`, None con el flag apagado o en blobs viejos): {"clase": "YYYY-MM-DD"}, ultima fecha.
"""
from __future__ import annotations

import os
from datetime import date

COLA_DIAS = 7
MIN_CLASES = 2
NIVELES_ALTOS = ("alto", "critico")


def cola_activa() -> bool:
    return os.environ.get("SCORING_COLA_CUENTA", "").strip() == "1"


def clases(nivel_sin_novedad: str, recurso_escalado: str | None, informativos: list[str]) -> list[str]:
    """Clases que dispara este evento. `informativos`: carpeta vigilada cuenta aca aunque no cuente para el nivel (P-85)."""
    out = ["iso"] if nivel_sin_novedad in NIVELES_ALTOS else []
    if recurso_escalado:
        out.append("novedad_" + recurso_escalado.split(":")[0])
    if any(c.startswith("carpeta_vigilada:") for c in informativos):
        out.append("novedad_carpeta")
    return out


def _vigentes(cola: dict, hoy: str) -> dict:
    h = date.fromisoformat(hoy)
    return {c: f for c, f in cola.items() if 0 <= (h - date.fromisoformat(f)).days < COLA_DIAS}


def actualizar(cola: dict | None, nuevas: list[str], fecha: str) -> dict:
    c = dict(cola or {})
    for k in nuevas:
        c[k] = max(c.get(k, fecha), fecha)
    return _vigentes(c, max(c.values())) if c else c


def resumen(cola: dict | None, hoy: str | None) -> tuple[list[str], bool]:
    """(clases vigentes hoy, en_cola). `hoy` = dia del ultimo evento del uid: el reloj de los eventos, no el de la API."""
    if not cola or hoy is None:
        return [], False
    v = sorted(_vigentes(cola, hoy))
    return v, len(v) >= MIN_CLASES

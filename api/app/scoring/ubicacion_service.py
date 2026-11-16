"""Regla explícita de ubicación (PDP, camino `iso`): país nuevo para el usuario -> nivel mínimo configurable.

Reemplaza al país como variable del IsolationForest (`n_distinct_countries`), que funcionaba como un
interruptor escondido en el modelo (en la población de entrenamiento de CLUE-LDS el 99,95 % de los eventos no
trae país; reports/perfilado_clue/). Ahora es una regla
visible, con su explicación y su motivo, y se puede apagar.

- Dispara con un país conocido (no `unknown`) que el usuario no usó en los últimos VENTANA_DIAS días, si el uid
  ya tiene historia (los mismos 3 días previos que la calibración de ISO, `markov_service.historia_iso`) o si ya
  tenía otro país conocido en la ventana (cambio de país). El primer país de un uid nuevo no dispara.
- El nivel mínimo vale para el resto de ese día (el día cerrado queda igual que en la simulación fuera de línea).
- SCORING_PAIS_NUEVO_NIVEL: nombre del nivel mínimo (default "critico"); "0" la apaga.

Estado por uid (`UserScoringState.ubicacion`, dict JSON-nativo, None en blobs viejos):
  paises  {"AR": "YYYY-MM-DD"}  última fecha en que se vio cada país conocido
  alerta  [fecha, país] del día en que disparó, o None
Evidencia y criterio: docs/devolucion_90/t4_modelo.md.
"""
from __future__ import annotations

import os
from datetime import date

VENTANA_DIAS = 90
DESCONOCIDOS = ("", "unknown", None)


def nivel_pais_nuevo() -> str | None:
    v = os.environ.get("SCORING_PAIS_NUEVO_NIVEL", "").strip()
    return None if v == "0" else (v or "critico")


def actualizar(estado: dict | None, pais: str | None, fecha: str, con_historia: bool) -> tuple[dict, str | None]:
    """Devuelve el estado nuevo y el país nuevo que fija el piso hoy (None si no aplica)."""
    e = {"paises": dict((estado or {}).get("paises", {})), "alerta": (estado or {}).get("alerta")}
    hoy = date.fromisoformat(fecha)
    e["paises"] = {p: f for p, f in e["paises"].items() if (hoy - date.fromisoformat(f)).days <= VENTANA_DIAS}
    if pais not in DESCONOCIDOS:
        # cambio de pais (ya hay otro conocido en la ventana) o primer pais con historia; un uid nuevo no dispara
        # estado None con historia = blob anterior a la regla (m1_criticos_sin_causa.md): se inicializa, no dispara
        if pais not in e["paises"] and ((con_historia and estado is not None) or e["paises"]):
            e["alerta"] = [fecha, pais]
        e["paises"][pais] = fecha
    if e["alerta"] is not None and e["alerta"][0] != fecha:
        e["alerta"] = None
    return e, (e["alerta"][1] if e["alerta"] else None)


def aplicar_piso(nivel: str, nivel_minimo: str, umbrales: dict) -> str:
    """Sube `nivel` a `nivel_minimo` si está por debajo (orden por límite inferior, como assign_nivel_con_piso)."""
    orden = [n for n, _ in sorted(umbrales.items(), key=lambda kv: kv[1][0])]
    if nivel_minimo not in orden:
        return nivel
    return nivel_minimo if orden.index(nivel) < orden.index(nivel_minimo) else nivel

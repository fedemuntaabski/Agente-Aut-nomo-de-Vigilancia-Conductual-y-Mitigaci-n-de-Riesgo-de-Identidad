"""Detector de novedad por usuario (PDP): "primer acceso a X" para destino de red, proceso y carpeta.

Solo con SCORING_DETECTOR_NOVEDAD=1 (default apagado = v1 exacto: el servicio no se llama y el estado queda None).
En esta entrega es **informativo**: suma una entrada a `explicacion`, no cambia score, nivel ni acción (enchufarlo
al nivel lo decide el autor). Evidencia y diseño: docs/revision_modelos_20261028/28_novedad.md (en LANL 2015 la
rareza de destino casi triplica el recall de ISO a FPR fija, 18b_lanl.md).

Recursos, sacados de campos que ya llegan en `params` (contrato sin cambios):
  destino  public_share_accessed -> params.ip_remota
  proceso  app_enabled           -> params.process
  carpeta  file_*                -> carpeta de params.file ("." si el agente manda solo el nombre)

Estado por uid (`UserScoringState.novedad`, dict JSON-nativo, None en blobs viejos o con el flag apagado):
  vistos  {"clase:recurso": "YYYY-MM-DD"}  última fecha en que se vio, ventana VENTANA_DIAS
  dias    [fechas con actividad anteriores a hoy, dentro de la ventana]
  fecha   día en curso;  nuevos  recursos vistos por primera vez hoy;  distintos  recursos distintos de hoy
"""
from __future__ import annotations

import os
import posixpath
from dataclasses import dataclass
from datetime import date

VENTANA_DIAS = 90
# Mismo mínimo de historia que el perfil Markov (MARKOV_MIN_DIAS): sin 3 días previos todo sería "nuevo".
MIN_DIAS = 3
TIPOS_ARCHIVO = ("file_created", "file_written", "file_deleted", "file_renamed")


def detector_novedad() -> bool:
    return os.environ.get("SCORING_DETECTOR_NOVEDAD", "").strip() == "1"


@dataclass
class ResultadoNovedad:
    recurso: str | None        # "clase:recurso" del evento, None si el tipo no tiene recurso
    es_nuevo: bool             # primer acceso del usuario en la ventana (solo con historia suficiente)
    nuevos_hoy: int | None     # None sin historia suficiente
    fraccion_hoy: float | None


def recurso_de(event: dict) -> str | None:
    tipo, params = event["type"], event.get("params") or {}
    if tipo == "public_share_accessed" and params.get("ip_remota"):
        return f"destino:{params['ip_remota']}"
    if tipo == "app_enabled" and params.get("process"):
        return f"proceso:{str(params['process']).lower()}"
    if tipo in TIPOS_ARCHIVO and params.get("file"):
        return f"carpeta:{posixpath.dirname(str(params['file']).replace(chr(92), '/')) or '.'}"
    return None


def estado_vacio() -> dict:
    return {"vistos": {}, "dias": [], "fecha": None, "nuevos": [], "distintos": []}


def actualizar(estado: dict | None, event: dict, fecha: str) -> tuple[dict, ResultadoNovedad]:
    e = estado if estado is not None else estado_vacio()
    if e["fecha"] is not None and fecha < e["fecha"]:  # backdated: no reabre un día cerrado (igual que ISO/Markov)
        return e, ResultadoNovedad(None, False, None, None)
    if fecha != e["fecha"]:
        if e["fecha"] is not None and e["distintos"]:
            e["dias"].append(e["fecha"])
        hoy = date.fromisoformat(fecha)
        en_ventana = lambda f: (hoy - date.fromisoformat(f)).days <= VENTANA_DIAS  # noqa: E731
        e["dias"] = [f for f in e["dias"] if en_ventana(f)]
        e["vistos"] = {r: f for r, f in e["vistos"].items() if en_ventana(f)}
        e.update(fecha=fecha, nuevos=[], distintos=[])
    r = recurso_de(event)
    con_historia = len(e["dias"]) >= MIN_DIAS
    es_nuevo = False
    if r is not None:
        if r not in e["vistos"]:
            es_nuevo = True
            e["nuevos"].append(r)
        if r not in e["distintos"]:
            e["distintos"].append(r)
        e["vistos"][r] = fecha
    if not con_historia:
        return e, ResultadoNovedad(r, False, None, None)
    n = len(e["nuevos"])
    return e, ResultadoNovedad(r, es_nuevo, n, n / len(e["distintos"]) if e["distintos"] else 0.0)

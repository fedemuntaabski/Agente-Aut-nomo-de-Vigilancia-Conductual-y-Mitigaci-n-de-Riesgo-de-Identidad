"""Detector de novedad por usuario (PDP): "primer acceso a X" para destino de red, proceso y carpeta.

Solo con SCORING_DETECTOR_NOVEDAD=1 o =nivel (default apagado = v1 exacto: el servicio no se llama y el estado queda
None). Con =1 es **informativo**: suma una entrada a `explicacion`, no cambia score, nivel ni acción. Con =nivel
(H3 del tercer /goal) además puede subir el nivel (ver `novedad_al_nivel`); el default lo decide el autor.
Evidencia y diseño: docs/revision_modelos_20261028/28_novedad.md (en LANL 2015 la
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

from app.scoring.umbral_movil_service import _env_float, cuantil, registrar_dia

VENTANA_DIAS = 90
# Mismo mínimo de historia que el perfil Markov (MARKOV_MIN_DIAS): sin 3 días previos todo sería "nuevo".
MIN_DIAS = 3
TIPOS_ARCHIVO = ("file_created", "file_written", "file_deleted", "file_renamed")


def detector_novedad() -> bool:
    return os.environ.get("SCORING_DETECTOR_NOVEDAD", "").strip() in ("1", "nivel")


def novedad_al_nivel() -> bool:
    """Tercer /goal, H3 (38_novedad_nivel.md): con SCORING_DETECTOR_NOVEDAD=nivel, un primer acceso a destino de red
    con mas destinos nuevos hoy que el cuantil movil poblacional cuenta como anomalia para la regla de piso (nivel >=
    alto). Cambia politica: el default lo decide el autor."""
    return os.environ.get("SCORING_DETECTOR_NOVEDAD", "").strip() == "nivel"


@dataclass
class ResultadoNovedad:
    recurso: str | None        # "clase:recurso" del evento, None si el tipo no tiene recurso
    es_nuevo: bool             # primer acceso del usuario en la ventana (solo con historia suficiente)
    nuevos_hoy: int | None     # None sin historia suficiente
    fraccion_hoy: float | None
    destinos_nuevos_hoy: int | None = None       # solo clase destino; None sin historia suficiente
    dia_cerrado: tuple[str, int] | None = None   # (fecha, destinos nuevos) del día anterior con historia, al rotar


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
    cerrado = None
    if fecha != e["fecha"]:
        if e["fecha"] is not None and len(e["dias"]) >= MIN_DIAS:
            cerrado = (e["fecha"], _destinos(e["nuevos"]))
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
        return e, ResultadoNovedad(r, False, None, None, None, cerrado)
    n = len(e["nuevos"])
    return e, ResultadoNovedad(r, es_nuevo, n, n / len(e["distintos"]) if e["distintos"] else 0.0,
                               _destinos(e["nuevos"]), cerrado)


def _destinos(nuevos: list[str]) -> int:
    return sum(r.startswith("destino:") for r in nuevos)


NOVEDAD_DESTINO_KEY = "scoring:umbral_movil:novedad_destino"  # prefijo umbral_movil:, ya excluido de list_uids


def umbral_destinos(hoy: str) -> float | None:
    """Cuantil movil poblacional de "destinos nuevos por usuario-dia" (None = cold start: no escala). Parametros por
    env, sin evidencia empirica propia (mismo criterio que el umbral movil): FPR 0,05, 30 dias, minimo 50 muestras."""
    return cuantil(NOVEDAD_DESTINO_KEY, hoy, int(_env_float("SCORING_NOVEDAD_NIVEL_VENTANA", 30)),
                   _env_float("SCORING_NOVEDAD_NIVEL_FPR", 0.05), int(_env_float("SCORING_NOVEDAD_NIVEL_MIN", 50)))


def registrar_destinos(fecha: str, n: int) -> None:
    registrar_dia(fecha, n, NOVEDAD_DESTINO_KEY)

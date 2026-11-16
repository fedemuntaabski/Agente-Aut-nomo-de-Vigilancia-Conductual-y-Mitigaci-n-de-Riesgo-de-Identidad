"""Detector de novedad por usuario (PDP): "primer acceso a X" para destino de red, proceso y carpeta.

SCORING_DETECTOR_NOVEDAD vacio equivale a =1 en el camino por defecto (iso), a =nivel con SCORING_TERCER_MODELO=markov
y a =0 con =lstm (v1 exacto: el servicio no se llama y el estado queda None). =0 lo apaga. =1 es **informativo**: suma una entrada a `explicacion`, no cambia score, nivel ni acción.
=nivel además puede subir el nivel (ver `novedad_al_nivel`).
Evidencia y diseño: docs/contexto/estado_modelos.md.

Recursos, sacados de campos que ya llegan en `params` (contrato sin cambios):
  destino  public_share_accessed -> params.ip_remota
  proceso  app_enabled           -> params.process
  carpeta  file_*                -> carpeta de params.file; si trae solo el nombre, params.carpeta del agente; si no, "."
  carpeta  cualquiera con params.path -> primer segmento de params.path (nivel 1, el medido en CLUE)

Estado por uid (`UserScoringState.novedad`, dict JSON-nativo, None en blobs viejos o con el flag apagado):
  vistos  {"clase:recurso": "YYYY-MM-DD"}  última fecha en que se vio, ventana VENTANA_DIAS
  dias    [fechas con actividad anteriores a hoy, dentro de la ventana]
  fecha   día en curso;  nuevos  recursos vistos por primera vez hoy;  distintos  recursos distintos de hoy
  decaida [fecha, suma] solo con SCORING_NOVEDAD_DECAIDA=1, apagado por defecto
  info    {"clase:recurso": "YYYY-MM-DD"} solo si llegan params opcionales del agente (P-85): `informativos`
"""
from __future__ import annotations

import os
import posixpath
from dataclasses import dataclass
from datetime import date

from app.scoring.markov_service import camino
from app.scoring.umbral_movil_service import _env_float, cuantil, registrar_dia

VENTANA_DIAS = 90
# Mismo mínimo de historia que el perfil Markov (MARKOV_MIN_DIAS): sin 3 días previos todo sería "nuevo".
MIN_DIAS = 3
SEMIVIDA_DIAS = 3.0  # semivida de la rareza decaida, en dias
TIPOS_ARCHIVO = ("file_created", "file_written", "file_deleted", "file_renamed")


def _modo() -> str:
    """Default por camino: `iso` (el por defecto) = 1, informativa; `markov` = nivel; `lstm` (v1) = 0. En `iso` era
    `nivel` hasta el 16/11: en CLUE DEV ninguna de sus 58 alertas propias merecia revision y sin ella la FPR >= alto
    baja de 2,66 % a 1,71 % (docs/devolucion_90/t4_modelo.md, T4b)."""
    v = os.environ.get("SCORING_DETECTOR_NOVEDAD", "").strip()
    return v or {"lstm": "0", "markov": "nivel"}.get(camino(), "1")


def detector_novedad() -> bool:
    return _modo() in ("1", "nivel")


def decaida_activa() -> bool:
    return os.environ.get("SCORING_NOVEDAD_DECAIDA", "").strip() == "1"


def novedad_al_nivel() -> bool:
    """Un primer acceso con mas recursos nuevos hoy que el cuantil movil
    poblacional cuenta como anomalia para la regla de piso (nivel >= alto)."""
    return _modo() == "nivel"


@dataclass
class ResultadoNovedad:
    recurso: str | None        # "clase:recurso" del evento, None si el tipo no tiene recurso
    es_nuevo: bool             # primer acceso del usuario en la ventana (solo con historia suficiente)
    nuevos_hoy: int | None     # None sin historia suficiente
    fraccion_hoy: float | None
    dia_cerrado: tuple[str, float] | None = None  # (fecha, valor) del día anterior con historia, al rotar
    valor: float | None = None  # lo que se compara con el umbral: nuevos_hoy, o la suma decaída con el flag


def recurso_de(event: dict) -> str | None:
    tipo, params = event["type"], event.get("params") or {}
    if tipo == "public_share_accessed" and params.get("ip_remota"):
        return f"destino:{params['ip_remota']}"
    if tipo == "app_enabled" and params.get("process"):
        return f"proceso:{str(params['process']).lower()}"
    if tipo in TIPOS_ARCHIVO and params.get("file"):
        # el agente manda solo el nombre del archivo: la carpeta viene en params.carpeta (etiqueta del watch dir)
        d = posixpath.dirname(str(params["file"]).replace(chr(92), "/"))
        return f"carpeta:{d or params.get('carpeta') or '.'}"
    if params.get("path"):
        return f"carpeta:{str(params['path']).replace(chr(92), '/').strip('/').split('/')[0] or '.'}"
    return None


def estado_vacio() -> dict:
    return {"vistos": {}, "dias": [], "fecha": None, "nuevos": [], "distintos": []}


def _resto(d: list | None, fecha: str) -> float:
    """Lo que queda hoy de la suma decaída: s_d = v_d + 0,5^(días desde el anterior / semivida) * s_previo."""
    return 0.0 if d is None else d[1] * 0.5 ** ((date.fromisoformat(fecha) - date.fromisoformat(d[0])).days / SEMIVIDA_DIAS)


def actualizar(estado: dict | None, event: dict, fecha: str) -> tuple[dict, ResultadoNovedad]:
    e = estado if estado is not None else estado_vacio()
    if e["fecha"] is not None and fecha < e["fecha"]:  # backdated: no reabre un día cerrado (igual que ISO/Markov)
        return e, ResultadoNovedad(None, False, None, None)
    cerrado = None
    if fecha != e["fecha"]:
        # solo dias con recursos: los dias en cero bajan el cuantil y la regla validada no los cuenta
        if e["fecha"] is not None and len(e["dias"]) >= MIN_DIAS and e["distintos"]:
            cerrado = (e["fecha"], len(e["nuevos"]))
            if decaida_activa():
                e["decaida"] = [e["fecha"], len(e["nuevos"]) + _resto(e.get("decaida"), e["fecha"])]
                cerrado = tuple(e["decaida"])
        if e["fecha"] is not None and e["distintos"]:
            e["dias"].append(e["fecha"])
        hoy = date.fromisoformat(fecha)
        en_ventana = lambda f: (hoy - date.fromisoformat(f)).days <= VENTANA_DIAS  # noqa: E731
        e["dias"] = [f for f in e["dias"] if en_ventana(f)]
        e["vistos"] = {r: f for r, f in e["vistos"].items() if en_ventana(f)}
        if "info" in e:
            e["info"] = {r: f for r, f in e["info"].items() if en_ventana(f)}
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
        return e, ResultadoNovedad(r, False, None, None, cerrado)
    n = len(e["nuevos"])
    valor = n + _resto(e.get("decaida"), fecha) if decaida_activa() else n
    return e, ResultadoNovedad(r, es_nuevo, n, n / len(e["distintos"]) if e["distintos"] else 0.0, cerrado, valor)


def informativos(estado: dict, event: dict, fecha: str) -> list[str]:
    """Primeros accesos que los params opcionales del agente dejan ver (P-85): carpeta vigilada, proceso->destino y
    padre->hijo. Van a `explicacion`: no suman a `nuevos`, asi que no cuentan para el nivel ni para el cuantil.
    Sin esos params no tocan el estado."""
    p = event.get("params") or {}
    claves = []
    if event["type"] in TIPOS_ARCHIVO and p.get("carpeta"):
        claves.append(f"carpeta_vigilada:{p['carpeta']}")
    if event["type"] == "public_share_accessed" and p.get("process") and p.get("ip_remota"):
        claves.append(f"proceso_destino:{str(p['process']).lower()}->{p['ip_remota']}")
    if event["type"] == "app_enabled" and p.get("padre") and p.get("process"):
        claves.append(f"padre_hijo:{str(p['padre']).lower()}->{str(p['process']).lower()}")
    if not claves or (estado["fecha"] is not None and fecha < estado["fecha"]):
        return []
    info = estado.setdefault("info", {})
    nuevos = [c for c in claves if c not in info]
    info.update(dict.fromkeys(claves, fecha))
    return nuevos if len(estado["dias"]) >= MIN_DIAS else []


NOVEDAD_KEY = "scoring:umbral_movil:novedad_recursos"  # prefijo umbral_movil:, ya excluido de list_uids
NOVEDAD_DECAIDA_KEY = "scoring:umbral_movil:novedad_decaida"


def _clave() -> str:
    return NOVEDAD_DECAIDA_KEY if decaida_activa() else NOVEDAD_KEY


def umbral_nuevos(hoy: str) -> float | None:
    """Cuantil movil poblacional de "recursos nuevos por usuario-dia" (None = cold start: no escala). FPR 0,05, 30 dias,
    minimo 50 muestras (con 0,01 la FPR en CLUE DEV baja de 5,37 % a 4,79 %)."""
    return cuantil(_clave(), hoy, int(_env_float("SCORING_NOVEDAD_NIVEL_VENTANA", 30)),
                   _env_float("SCORING_NOVEDAD_NIVEL_FPR", 0.05), int(_env_float("SCORING_NOVEDAD_NIVEL_MIN", 50)))


def registrar_nuevos(fecha: str, n: float) -> None:
    registrar_dia(fecha, n, _clave())

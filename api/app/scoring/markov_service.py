"""Tercer modelo (PDP): perfil de identidad por usuario con una cadena de Markov en línea.

Fuera del default desde el noveno /goal (66_markov_retiro.md); SCORING_TERCER_MODELO=markov lo reactiva, =lstm vuelve a v1 exacto.
Matemática compartida con el pipeline en `_score_common` (markov_*); variante y evidencia en
docs/revision_modelos_20261028/15_markov_afinado.md y 16_markov_api.md.

Estado por uid (`UserScoringState.markov`, dict JSON-nativo, None en blobs viejos o con el flag apagado):
  dias      [[fecha, [[a, b, c, n], ...]], ...]  conteos de transición de los días cerrados de la ventana
  fecha     día UTC en curso; prev1/prev2 = últimos dos símbolos del día
  hoy       {"a,b,c": n}  transiciones del día en curso que NO venían de eventos anómalos (regla de congelamiento)
  suma, n   suma y cantidad de contribuciones LLR del día (score = suma / n, la media parcial del día)
  contrib   {"b>c": suma}  contribución acumulada por transición, para la explicación (top 3)
  ultima    clave de la transición del último evento (para congelarla si quedó anómalo)
  perfil_id clave del perfil sumado en el cache en proceso (se renueva al cambiar `dias`; ausente en blobs viejos)

Uso: `actualizar(estado, tipo, event_time, ref, zona)` puntúa el evento con el perfil de los días anteriores y lo
acumula en el día; `congelar(estado)` saca su transición de `hoy` si el evento terminó marcado anómalo.
"""
from __future__ import annotations

import json
import os
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from app.scoring.artifacts import SCORE_HIBRIDO_MODEL_DIR, score_common as sc

TOP_TRANSICIONES = 3
# Percentil del Markov desde el cual el evento cuenta como anómalo para la regla de piso y el congelamiento: el
# 5 % superior de los días reales de train, mismo presupuesto de FPR que los nudos de calibración. Sin evidencia
# empírica propia más allá de ese presupuesto.
MARKOV_ANOMALIA_PCT = 95.0
# Cache en proceso del perfil sumado (33_costo_flag.md): `dias` solo cambia al cerrar el dia, asi que el perfil se
# suma una vez por uid y por dia. La clave es `perfil_id` (uuid que se renueva cada vez que cambia `dias`), no el uid:
# un reset, otro proceso o un blob viejo sin la clave recalculan. 0 desactiva el cache.
CACHE_MAX = 4096
_cache: OrderedDict = OrderedDict()


CAMINO_DEFAULT = "iso"  # P-81: sin Markov desde el noveno /goal, 66_markov_retiro.md


def camino() -> str:
    """SCORING_TERCER_MODELO: `lstm` = v1, `markov` = ISO + Markov + novedad, `iso` = ISO + novedad; vacio = CAMINO_DEFAULT."""
    return os.environ.get("SCORING_TERCER_MODELO", "").strip().lower() or CAMINO_DEFAULT


def tercer_modelo_markov() -> bool:
    """Sin LSTM: el nombre viene de cuando el unico camino sin LSTM era el Markov."""
    return camino() != "lstm"


def usa_markov() -> bool:
    return camino() not in ("lstm", "iso")


def historia_iso(dias: list[str], fecha: str) -> tuple[list[str], bool]:
    """Camino `iso`: ultimos dias activos del uid y si tiene >= MARKOV_MIN_DIAS previos en la ventana, la misma condicion
    que el perfil Markov. Sin historia el score es ISO sin calibrar: calibrar el primer dia dejaba la demo sin critico (11i_ enmienda 2)."""
    if not dias or fecha > dias[-1]:
        dias = [*dias, fecha][-(sc.MARKOV_MIN_DIAS + 1):]
    hoy = date.fromisoformat(fecha)
    previos = sum(1 for d in dias if d < fecha and (hoy - date.fromisoformat(d)).days <= sc.MARKOV_VENTANA_DIAS)
    return dias, previos >= sc.MARKOV_MIN_DIAS


def cargar_nudos_iso(path: str | Path | None = None) -> list[float]:
    """Nudos de calibracion de ISO solo (scripts/export_iso_calibracion.py), camino `iso`."""
    p = Path(path or os.environ.get("SCORING_ISO_CALIBRACION") or SCORE_HIBRIDO_MODEL_DIR / "iso_calibracion.json")
    return list(json.loads(p.read_text(encoding="utf-8"))["nudos"])


def piso_markov() -> bool:
    """SCORING_PISO_MARKOV=0: el anomalo Markov deja de elevar al piso; el score sigue usando el Markov. Vacio = hoy.
    Sin efecto con `lstm` (58_markov_sin_piso.md). El default lo decide el autor."""
    return not (tercer_modelo_markov() and os.environ.get("SCORING_PISO_MARKOV", "").strip() == "0")


@dataclass
class MarkovReferencia:
    tipos: dict[str, int]
    q: np.ndarray
    pop: tuple
    llr_ref: np.ndarray
    nudos: list[float]


def cargar_referencia(path: str | Path | None = None) -> MarkovReferencia:
    p = Path(path or os.environ.get("SCORING_MARKOV_REFERENCE") or SCORE_HIBRIDO_MODEL_DIR / "markov_reference.json")
    d = json.loads(p.read_text(encoding="utf-8"))
    return MarkovReferencia(
        tipos={t: i for i, t in enumerate(d["tipos"])}, q=np.array(d["q"]),
        pop=sc.markov_conteos({(a, b, c): n for a, b, c, n in d["pop"]}),
        llr_ref=np.array(d["llr_ref"]), nudos=list(d["nudos"]),
    )


@dataclass
class ResultadoMarkov:
    risk_markov: float | None  # percentil 0-100 contra días reales de train; None sin perfil (< MIN_DIAS días)
    is_anomaly: bool
    llr: float | None
    explicacion: list[tuple[str, float]]  # top transiciones (texto, contribución) del día hasta este evento


def estado_vacio() -> dict:
    return {"dias": [], "fecha": None, "prev1": sc.MARKOV_INICIO, "prev2": sc.MARKOV_INICIO, "hoy": {},
            "suma": 0.0, "n": 0, "contrib": {}, "ultima": None}


def _clave(a, b, c) -> str:
    return f"{a},{b},{c}"


def _cerrar_dia(e: dict) -> None:
    if e["fecha"] is not None and e["hoy"]:
        e["dias"].append([e["fecha"], [[*map(int, k.split(",")), n] for k, n in e["hoy"].items()]])
    e.update(prev1=sc.MARKOV_INICIO, prev2=sc.MARKOV_INICIO, hoy={}, suma=0.0, n=0, contrib={}, ultima=None)


def _nombre(s: int, tipos_inv: list[str]) -> str:
    if s == sc.MARKOV_INICIO:
        return "inicio"
    h = s % sc.MARKOV_FRANJAS * 24 // sc.MARKOV_FRANJAS
    return f"{tipos_inv[s // sc.MARKOV_FRANJAS]}@{h:02d}-{h + 24 // sc.MARKOV_FRANJAS:02d}"


def actualizar(estado: dict | None, tipo: str, event_time: datetime, ref: MarkovReferencia,
               zona: str | None = None) -> tuple[dict, ResultadoMarkov]:
    e = estado if estado is not None else estado_vacio()
    fecha = event_time.date().isoformat()
    if e["fecha"] is not None and fecha < e["fecha"]:  # backdated: no reabre un día ya cerrado (igual que ISO)
        return e, ResultadoMarkov(None, False, None, [])
    if fecha != e["fecha"]:
        _cerrar_dia(e)
        e["fecha"] = fecha
        hoy = date.fromisoformat(fecha)
        e["dias"] = [d for d in e["dias"] if (hoy - date.fromisoformat(d[0])).days <= sc.MARKOV_VENTANA_DIAS]
        e["perfil_id"] = None
    hora = event_time.astimezone(ZoneInfo(zona)).hour if zona else event_time.hour
    c = sc.markov_simbolo(ref.tipos.get(tipo, ref.tipos[sc.MARKOV_OTRO]), hora)
    a, b = e["prev2"], e["prev1"]
    e["ultima"] = _clave(a, b, c)
    e["hoy"][e["ultima"]] = e["hoy"].get(e["ultima"], 0) + 1
    e["prev2"], e["prev1"] = b, c
    if len(e["dias"]) < sc.MARKOV_MIN_DIAS:
        return e, ResultadoMarkov(None, False, None, [])
    contrib = sc.markov_logp(ref.pop, ref.q, a, b, c) - sc.markov_logp(_perfil(e), ref.q, a, b, c)
    e["suma"] += contrib
    e["n"] += 1
    k = f"{b}>{c}"
    e["contrib"][k] = e["contrib"].get(k, 0.0) + contrib
    media = e["suma"] / e["n"]
    risk = float(sc.to_risk_percentile(np.array([media]), ref.llr_ref, True)[0])
    tipos_inv = list(ref.tipos)
    top = sorted(e["contrib"].items(), key=lambda kv: kv[1], reverse=True)[:TOP_TRANSICIONES]
    expl = [(" -> ".join(_nombre(int(s), tipos_inv) for s in k.split(">")), round(v, 2)) for k, v in top if v > 0]
    return e, ResultadoMarkov(risk, risk >= MARKOV_ANOMALIA_PCT, media, expl)


def _perfil(e: dict):
    pid = e.get("perfil_id")
    if pid is not None and pid in _cache:
        _cache.move_to_end(pid)
        return _cache[pid]
    perfil_t: dict = {}
    for _, filas in e["dias"]:
        for x, y, z, n in filas:
            perfil_t[(x, y, z)] = perfil_t.get((x, y, z), 0) + n
    perfil = sc.markov_conteos(perfil_t)
    if CACHE_MAX > 0:
        pid = e["perfil_id"] = uuid.uuid4().hex
        _cache[pid] = perfil
        while len(_cache) > CACHE_MAX:
            _cache.popitem(last=False)
    return perfil


def congelar(estado: dict) -> dict:
    """Regla de congelamiento (igual que personal_baseline): si el evento quedó anómalo, su transición no entra al
    perfil de los días siguientes. Sigue contando para el score del día."""
    k = estado.get("ultima")
    if k and estado["hoy"].get(k):
        estado["hoy"][k] -= 1
        if not estado["hoy"][k]:
            del estado["hoy"][k]
    estado["ultima"] = None
    return estado

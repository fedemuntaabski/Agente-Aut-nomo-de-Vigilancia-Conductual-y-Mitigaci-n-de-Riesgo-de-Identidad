"""3d: exposición de contenido existente hacia un destino externo nuevo (docs/implementacion_20261208/02_preregistro.md).

Criterio de seguridad: en un mismo día, el usuario expone a un destino externo que no usó en los últimos VENTANA_DIAS
días contenido que ya existía antes de ese día. Fija el nivel mínimo NIVEL para el resto del día, con explicación y
motivo, como la regla de ubicación. Una sola lógica para la API y scripts/benchmark/puntuar.py; cada fuente aporta lo que
tiene:

- CLUE: link público (shareType 3) con escritura (permissions & 14) en `shared_link` o
  `public_share_update_permission`; destino = el ítem expuesto (`itemSource`); contenido existente = la ruta (o algo
  debajo de ella) apareció en un evento de archivo del usuario un día anterior (en `shared_link`, el nombre del ítem,
  último segmento de `fileTarget`).
- Host: `public_share_accessed` (conexión del agente) a una IP global; destino = la IP; contenido existente = el mismo
  proceso tiene abierto un archivo de DEMO_ROOT con al menos 1 día (`params.archivos_abiertos`, agent/collectors.py).

SCORING_DETECTOR_EXPOSICION: encendido por defecto (pasó su preregistro, docs/implementacion_20261208/06_3d.md); "0" lo
apaga sin redeploy de código (sin estado ni costo).

Estado por uid (`UserScoringState.exposicion`, dict JSON-nativo, None con el flag apagado):
  rutas     {"p:/a/b": [primera, ultima]}  prefijos y nombres de rutas de archivo vistas en la ventana
  destinos  {"link:123": fecha, "ip:1.2.3.4": fecha}  última fecha de cada destino externo
  nuevos_hoy  destinos vistos hoy por primera vez en la ventana
  fecha     último día visto (la poda de la ventana corre al cambiar de día)
  alerta    [fecha, descripción] del día en que disparó, o None
"""
from __future__ import annotations

import ipaddress
import os
from datetime import date

VENTANA_DIAS = 90
NIVEL = "alto"
BITS_ESCRITURA = 2 | 4 | 8  # actualizar, crear, borrar (Nextcloud)
TIPOS_LINK = ("shared_link", "public_share_update_permission")
TIPO_RED = "public_share_accessed"


def detector_exposicion() -> bool:
    return os.environ.get("SCORING_DETECTOR_EXPOSICION", "").strip() != "0"


def _prefijos(path: str) -> list[str]:
    seg = [s for s in path.strip("/").split("/") if s]
    return [f"p:/{'/'.join(seg[:i + 1])}" for i in range(len(seg))] + [f"n:{s}" for s in seg]


def _ip_global(ip: str | None) -> bool:
    try:
        return ipaddress.ip_address(str(ip)).is_global
    except ValueError:
        return False


def _int(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _exposicion(tipo: str, params: dict) -> tuple[str, list[str], str, bool] | None:
    """(destino externo, claves de contenido a buscar en la historia o [] si lo resuelve el agente, descripción, si expone
    con escritura) o None si el evento no usa un destino externo. Todo uso del destino cuenta para la novedad."""
    if tipo in TIPOS_LINK and _int(params.get("shareType")) == 3 and params.get("itemSource") is not None:
        escritura = bool((_int(params.get("permissions")) or 0) & BITS_ESCRITURA)
        if tipo == "shared_link":
            nombre = str(params.get("fileTarget") or "").rstrip("/").rsplit("/", 1)[-1]
            claves = [f"n:{nombre}"] if nombre else []
        else:
            seg = [s for s in str(params.get("path") or "").strip("/").split("/") if s]
            claves = [f"p:/{'/'.join(seg)}"] if seg else []
        return f"link:{params['itemSource']}", claves, "link público con escritura", escritura
    if tipo == TIPO_RED and _ip_global(params.get("ip_remota")):
        return f"ip:{params['ip_remota']}", [], f"conexión a {params['ip_remota']}", True
    return None


def actualizar(estado: dict | None, event: dict, fecha: str) -> tuple[dict, str | None]:
    """Devuelve el estado nuevo y la descripción de la exposición que fija el piso hoy (None si no aplica)."""
    e = {"rutas": dict((estado or {}).get("rutas", {})), "destinos": dict((estado or {}).get("destinos", {})),
         "nuevos_hoy": list((estado or {}).get("nuevos_hoy", [])), "fecha": (estado or {}).get("fecha"),
         "alerta": (estado or {}).get("alerta")}
    hoy = date.fromisoformat(fecha)
    if e["fecha"] != fecha:
        e["destinos"] = {x: f for x, f in e["destinos"].items() if (hoy - date.fromisoformat(f)).days <= VENTANA_DIAS}
        e["rutas"] = {x: f for x, f in e["rutas"].items() if (hoy - date.fromisoformat(f[1])).days <= VENTANA_DIAS}
        e["fecha"], e["nuevos_hoy"] = fecha, []
    tipo, params = event.get("type", ""), event.get("params") or {}
    exp = _exposicion(tipo, params)
    if exp is not None:
        destino, claves, desc, expone = exp
        if destino not in e["destinos"]:  # primera vez en la ventana: nuevo por el resto del dia
            e["nuevos_hoy"].append(destino)
        e["destinos"][destino] = fecha
        if tipo == TIPO_RED:
            existente = [a.get("file") for a in params.get("archivos_abiertos") or [] if (_int(a.get("dias")) or 0) >= 1]
        else:
            existente = [c[2:] for c in claves if c in e["rutas"] and e["rutas"][c][0] < fecha]
        if expone and destino in e["nuevos_hoy"] and existente and e["alerta"] is None:
            e["alerta"] = [fecha, f"{desc} sobre contenido existente ({', '.join(map(str, existente[:3]))})"]
    if tipo.startswith("file_") and params.get("path"):
        for k in _prefijos(str(params["path"])):
            e["rutas"][k] = [e["rutas"][k][0] if k in e["rutas"] else fecha, fecha]  # [primera, ultima] en la ventana
    if e["alerta"] is not None and e["alerta"][0] != fecha:
        e["alerta"] = None
    return e, (e["alerta"][1] if e["alerta"] else None)

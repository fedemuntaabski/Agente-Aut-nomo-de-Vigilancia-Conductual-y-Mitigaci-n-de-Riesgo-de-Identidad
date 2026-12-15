"""Siembra el estado inicial de la demo del video 3 contra la API (POST /eventos con la admin key).

Solo es un cliente de la API: no toca Redis ni Postgres directo, no cambia scoring ni umbrales.
Lo llaman los .ps1 de esta carpeta; se puede correr solo:

    python demo/sembrar.py --api-url https://<host>/api todo        # Lucía + compañeros
    python demo/sembrar.py --api-url https://<host>/api lucia       # solo Lucía (entre tomas)
    python demo/sembrar.py --api-url https://<host>/api latido      # un evento por compañero (evita "sin reportar")
    python demo/sembrar.py --api-url https://<host>/api limpiar     # reset de los uids que no son del elenco
    python demo/sembrar.py --api-url https://<host>/api prueba      # un evento de punta a punta (uid aparte, se borra)

Credenciales (los .ps1 las traen de Parameter Store): SCORING_ADMIN_KEY para reset/lista y SCORING_DEMO_KEYS, un JSON
{uid: key de agente}. En modo estricto (EC2) POST /eventos no acepta la admin key: cada uid manda con la key de su
agent_id, dada de alta con scripts/manage_agent_key.py (`python demo/sembrar.py elenco` lista uid -> agent_id).

Por qué la historia de Lucía tiene 38 a 52 días (ver demo/README.md, "Por qué este estado"):
- Decaimiento con vida media 3 días: con actividad ayer, el día de hoy pesa 0,21 y el crítico es inalcanzable
  en el día. Con el último día hace 38, el peso de hoy es 0,9998.
- Novedad: el cuantil poblacional mira 30 días; días de más de 30 no agregan muestras.
- 12 días cortos (5 eventos): 60 muestras en el baseline personal, para que el ataque se aleje lo suficiente
  (medido en ensayo offline, demo/ensayos.md §0).
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

LUCIA = "lucia.fernandez"
AGENTE_LUCIA = "ADMIN-PC-03"
HISTORIA_LUCIA = [52, 51, 50, 49, 48, 46, 45, 44, 43, 42, 41, 38]
HISTORIA_COMPANEROS = [45, 44, 43, 42, 41]
HORA_DEMO_ART = 11  # misma que --hora-simulada del agente
ART = 3  # ART = UTC-3

# uid -> (agent_id, carpeta habitual, archivo habitual, [procesos habituales])
COMPANEROS = {
    "martin.garcia": ("ADMIN-PC-01", "Administracion/Facturacion", "Facturas emitidas.xlsx", ["excel.exe", "chrome.exe"]),
    "diego.sosa": ("FINANZAS-PC-02", "Finanzas/Bancos", "Conciliacion bancaria.xlsx", ["excel.exe", "msedge.exe"]),
    "ana.castro": ("RRHH-PC-01", "RRHH/Busquedas", "Candidatos.docx", ["winword.exe", "chrome.exe"]),
    "laura.perez": ("VENTAS-PC-04", "Ventas/Presupuestos", "Presupuesto cliente.xlsx", ["excel.exe", "chrome.exe"]),
    "juan.rodriguez": ("IT-PC-01", "Sistemas/Inventario", "Inventario equipos.xlsx", ["excel.exe", "mstsc.exe"]),
    "carla.benitez": ("COMPRAS-PC-02", "Compras/Ordenes", "Ordenes de compra.xlsx", ["excel.exe", "chrome.exe"]),
}
# Lucía: lo mismo que va a hacer en vivo (Bloc de notas sobre Proveedores, navegador).
PERFIL_LUCIA = (AGENTE_LUCIA, "Administracion/Proveedores", "Pagos noviembre.csv", ["notepad.exe", "chrome.exe"])
ELENCO = {LUCIA, *COMPANEROS}
PRUEBA, AGENTE_PRUEBA = "prueba.conexion", "PRUEBA-PC"  # evento de punta a punta del checklist; se resetea al terminar


def dia_demo(ahora: datetime | None = None) -> datetime:
    """El día UTC en que el agente va a sellar los eventos con --hora-simulada 11 (agent/collectors.time_provider):
    hoy a las 14:00 UTC si ya pasó, si no ayer."""
    ahora = ahora or datetime.now(timezone.utc)
    base = ahora.replace(hour=HORA_DEMO_ART + ART, minute=0, second=0, microsecond=0)
    return base - timedelta(days=1) if base > ahora else base


def _evento(uid: str, agent_id: str, t: datetime, tipo: str, **params) -> dict:
    return {"id": random.randint(1, 2**31), "time": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "uid": uid, "uidType": "name",
            "type": tipo, "params": {**params, "agent_id": agent_id}, "location": {"countryCode": "AR"},
            "role": None, "isLocalIP": True}


def jornada(uid: str, perfil: tuple, inicio: datetime, paso_min: int, corta: bool = False) -> list[dict]:
    """Jornada habitual: login, app, guarda su planilla, navegador, vuelve a guardar. Segundos al azar: el dedup de
    la API (hash sin `id`, 6 h) descartaría una re-siembra idéntica."""
    agent_id, carpeta, archivo, (app, navegador) = perfil
    pasos = [("login_successful", {}), ("app_enabled", {"process": app}),
             ("file_written", {"file": archivo, "carpeta": carpeta}), ("app_enabled", {"process": navegador}),
             ("file_written", {"file": archivo, "carpeta": carpeta})]
    if corta:
        pasos = pasos[:4]
    return [_evento(uid, agent_id, inicio + timedelta(minutes=paso_min * i, seconds=random.randint(0, 59)), t, **p)
            for i, (t, p) in enumerate(pasos)]


class Api:
    def __init__(self, url: str, key: str, keys_agente: dict[str, str]) -> None:
        self.url, self.s, self.keys = url.rstrip("/"), requests.Session(), keys_agente
        self.s.headers["X-API-Key"] = key

    def post_evento(self, e: dict) -> dict:
        h = {"X-API-Key": self.keys[e["uid"]]} if e["uid"] in self.keys else {}
        for intento in range(3):
            try:
                r = self.s.post(f"{self.url}/eventos", json=e, headers=h, timeout=30)
                if r.status_code < 500:
                    r.raise_for_status()
                    return r.json()
            except requests.ConnectionError:
                pass
            time.sleep(2 * (intento + 1))
        raise RuntimeError(f"POST /eventos falló 3 veces para {e['uid']} {e['type']}")

    def reset(self, uid: str, borrar_historial: bool = False) -> None:
        if borrar_historial:
            r = self.s.delete(f"{self.url}/usuarios/{uid}", timeout=30)
            if r.status_code not in (204, 404):
                r.raise_for_status()
        else:
            self.s.post(f"{self.url}/usuarios/{uid}/reset", timeout=30).raise_for_status()

    def usuarios(self) -> list[dict]:
        r = self.s.get(f"{self.url}/usuarios", params={"limit": 200}, timeout=30)
        r.raise_for_status()
        return r.json()["items"]


def sembrar_uid(api: Api, uid: str, perfil: tuple, historia: list[int], hoy: datetime) -> dict:
    api.reset(uid, borrar_historial=True)
    eventos = []
    for off in historia:
        d = hoy - timedelta(days=off)
        eventos += jornada(uid, perfil, d.replace(hour=12, minute=random.randint(0, 20)), random.choice([45, 55, 65]))
    # mañana de hoy (9:05-10:20 ART): Lucía llega a la demo con su día ya en curso y en nivel bajo
    eventos += jornada(uid, perfil, hoy.replace(hour=12, minute=5), 25, corta=True)
    ultimo = {}
    for e in eventos:
        ultimo = api.post_evento(e)
    return ultimo


def latido(api: Api, hoy: datetime) -> None:
    def uno(uid: str) -> None:
        agent_id, _, _, (_, navegador) = COMPANEROS[uid]
        t = hoy.replace(hour=13, minute=random.randint(30, 58), second=random.randint(0, 59))
        api.post_evento(_evento(uid, agent_id, t, "app_disabled", process=navegador))
    with ThreadPoolExecutor(len(COMPANEROS)) as ex:
        list(ex.map(uno, COMPANEROS))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("modo", choices=["todo", "lucia", "companeros", "latido", "limpiar", "elenco", "prueba"])
    p.add_argument("--api-url", default="")
    args = p.parse_args(argv)
    if args.modo == "elenco":
        print(f"{LUCIA} {AGENTE_LUCIA}")
        for u, perf in COMPANEROS.items():
            print(f"{u} {perf[0]}")
        print(f"{PRUEBA} {AGENTE_PRUEBA}")
        return 0
    key = os.environ.get("SCORING_ADMIN_KEY")
    if not key:
        print("ERROR: falta SCORING_ADMIN_KEY en el entorno", file=sys.stderr)
        return 1
    api, hoy = Api(args.api_url, key, json.loads(os.environ.get("SCORING_DEMO_KEYS") or "{}")), dia_demo()
    print(f"Dia de la demo (UTC): {hoy:%Y-%m-%d}; el agente sella a las {HORA_DEMO_ART}:00 ART")
    t0 = time.monotonic()

    if args.modo == "limpiar":
        for u in api.usuarios():
            if u["uid"] not in ELENCO:  # incluye prueba.conexion si quedo de un checklist cortado
                api.reset(u["uid"])  # sale de la lista; su historial en Postgres queda
                print(f"  fuera de la lista: {u['uid']}")
        return 0
    if args.modo == "prueba":
        e = _evento(PRUEBA, AGENTE_PRUEBA, datetime.now(timezone.utc), "login_successful")
        t = time.monotonic()
        r = api.post_evento(e)
        ms = (time.monotonic() - t) * 1000
        api.reset(PRUEBA, borrar_historial=True)
        ok = r.get("nivel_sugerido") is not None and r.get("accion_id") is not None
        print(f"  [{'OK' if ok else 'ERROR'}] evento de prueba: nivel={r.get('nivel_sugerido')} accion={r.get('accion_id')} "
              f"en {ms:.0f} ms (uid {PRUEBA}, borrado despues)")
        return 0 if ok else 1
    if args.modo == "latido":
        latido(api, hoy)
        print(f"  latido enviado a {len(COMPANEROS)} compañeros ({time.monotonic() - t0:.0f} s)")
        return 0

    trabajos = {}
    if args.modo in ("todo", "lucia"):
        trabajos[LUCIA] = (PERFIL_LUCIA, HISTORIA_LUCIA)
    if args.modo in ("todo", "companeros"):
        trabajos.update({u: (perf, HISTORIA_COMPANEROS) for u, perf in COMPANEROS.items()})
    with ThreadPoolExecutor(len(trabajos)) as ex:
        fut = {u: ex.submit(sembrar_uid, api, u, perf, hist, hoy) for u, (perf, hist) in trabajos.items()}
    fallos = 0
    for u, f in fut.items():
        try:
            r = f.result()
        except Exception as exc:  # noqa: BLE001 - se informa y se sigue con el resto
            print(f"  [ERROR] {u}: {exc}")
            fallos += 1
            continue
        ok = r["nivel_sugerido"] == "bajo" and not r["en_aprendizaje"]
        fallos += not ok
        print(f"  [{'OK' if ok else 'ERROR'}] {u:<16} nivel={r['nivel_sugerido']:<6} score={r['risk_score_hibrido']:5.1f} "
              f"eventos={r['total_events']} aprendizaje={r['en_aprendizaje']}")
    print(f"  {time.monotonic() - t0:.0f} s")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

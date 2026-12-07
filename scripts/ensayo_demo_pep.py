"""Ensayo del guion de demo del agente PEP, sin tocar la máquina ni Redis.

Reproduce in-process, contra el motor real, la secuencia de señales que produce
la demo (arranque del agente + scripts/demo_exfil.py + país simulado) y recorre
el ciclo completo PDP->PEP con el código real del agente:

    captura   EventFactory.build (agent/collectors.py) arma cada evento
    decisión  POST /eventos devuelve puntaje, nivel y accion_id
    acción    agent.main.handle_signal -> Enforcer._apply_accion ejecuta la
              acción, con los efectos sobre el SO (terminar procesos, icacls)
              reemplazados por un registro en memoria (EnforcerFalso)
    confirma  el agente reporta POST /usuarios/{uid}/confirmar-accion y la API
              la expone en GET /usuarios/{uid}/score

Ventana de tiempo: la API rechaza con 422 eventos más de 5 min en el futuro o
más de 90 días en el pasado (EventoIn, schemas.py). El guion sella los eventos
a la hora declarada por `--hora-simulada` (+45 s por evento); si ese tramo
todavía no ocurrió hoy según el reloj real, se usa el mismo horario de un día
anterior (`base_en_ventana`). Así corre con los valores por defecto, sin
SCORING_DISABLE_TIME_WINDOW, a cualquier hora.

`--hora-art` sólo simula el reloj de la máquina; con el override de hora el
resultado no cambia. Sin override (`--sin-override`) el score depende de
`avg_hour`/`off_hours_ratio` del agregado diario y la curva cambia con el
horario. El país simulado lleva a 'critico' por la regla de ubicación
(ubicacion_service, país nuevo -> nivel mínimo critico), no por el
IsolationForest: el IF del default no usa el país y el score queda en ~77-90.

Usa el stand-in de Redis en memoria (SCORING_FAKE_REDIS=1), igual que
scripts/run_regression_test.py, así que no necesita infraestructura levantada.
Lo mismo corre como prueba automatizada en api/tests/test_e2e_pdp_pep.py.

Uso:
    python scripts/ensayo_demo_pep.py                     # guion de la demo
    python scripts/ensayo_demo_pep.py --hora-art 16       # simula correrlo a las 16
    python scripts/ensayo_demo_pep.py --sin-override      # fallback: hora real
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("SCORING_FAKE_REDIS", "1")

REPO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_DIR / "api"))
sys.path.insert(0, str(REPO_DIR))

from fastapi.testclient import TestClient  # noqa: E402

# Igual que run_regression_test.py: app.scoring.main importa tensorflow de forma
# indirecta y en Windows debe cargarse antes que pandas/numpy.
from app.scoring.main import app  # noqa: E402

from agent import collectors as col  # noqa: E402
from agent.collectors import EventFactory, Signal  # noqa: E402
from agent.enforcement import Enforcer, EnforcementPolicy  # noqa: E402
from agent.main import handle_signal  # noqa: E402

UID_ENSAYO = "ensayo-pep"
HORA_SIMULADA_DEMO = 11  # hora ART que el agente declara durante la demo
INTERVALO_SEG = 45  # separación entre eventos del guion
CALENTAMIENTO = 4  # repeticiones de (file_written, app_enabled)
CICLO_EXFILTRACION = (col.FILE_CREATED, col.FILE_WRITTEN, col.PROCESS_STARTED,
                      col.PROCESS_ENDED, col.FILE_RENAMED, col.FILE_DELETED)
LIMITE_COBERTURA_LSTM = 50
# 3d (--exponer): la conexion que ve NetworkCollector cuando demo_exfil.py --exponer abre un socket a una IP publica
# con un archivo de confidencial creado antes de hoy abierto (agent/collectors.archivos_abiertos)
PARAMS_EXPOSICION = {"pid": "4242", "ip_remota": "1.1.1.1", "puerto_remoto": "443", "process": "python.exe",
                     "archivos_abiertos": [{"file": "informe_existente.txt", "dias": 2}]}


class EnforcerFalso(Enforcer):
    """Enforcer real (mismo despacho accion_id -> acciones, misma idempotencia
    de la denegación) con los efectos sobre el SO reemplazados por un registro:
    no mata procesos ni corre icacls."""

    def __init__(self) -> None:
        dummy = Path(tempfile.gettempdir()) / "ensayo_demo_pep"  # nunca se escribe
        super().__init__(EnforcementPolicy(("demo_exfil",), dummy / "confidencial",
                                           dummy / "acl_backup.txt", dummy / "suspendidos.json"))
        self.efectos: list[str] = []
        self._denegada = False

    def _terminate_marked_processes(self) -> list[str]:
        self.efectos.append("terminar")
        return ["proceso terminado demo_exfil (simulado)"]

    def _suspend_marked_processes(self) -> list[str]:
        self.efectos.append("suspender")
        return ["proceso suspendido demo_exfil (simulado)"]

    def _deny_vigente(self) -> bool:
        return self._denegada

    def _deny_path(self) -> bool:
        self._denegada = True
        self.efectos.append("denegar")
        return True


class ClienteInProcess:
    """Lo que agent.main.handle_signal usa de ScoringClient, sobre el TestClient.
    Un error HTTP (p. ej. 422 por la ventana de tiempo) se propaga: el ensayo
    falla en vez de bufferizar el evento como haría el agente real."""

    breaker_open = False

    def __init__(self, http) -> None:
        self._http = http
        self.veredictos: list[dict] = []
        self.confirmaciones: list[dict] = []

    def post_event(self, event: dict) -> dict:
        resp = self._http.post("/eventos", json=event)
        resp.raise_for_status()
        self.veredictos.append(resp.json())
        return self.veredictos[-1]

    def confirmar_accion(self, uid: str, accion_id: str, estado: str,
                         detalle: list[str], timestamp: str) -> dict:
        payload = {"accion_id": accion_id, "estado": estado, "detalle": detalle, "timestamp": timestamp}
        resp = self._http.post(f"/usuarios/{uid}/confirmar-accion", json=payload)
        resp.raise_for_status()
        self.confirmaciones.append(payload)
        return resp.json()


@dataclass
class Resultado:
    filas: list[dict] = field(default_factory=list)  # una por evento enviado
    hitos: dict[str, int] = field(default_factory=dict)  # nivel -> primer evento
    confirmaciones: list[dict] = field(default_factory=list)
    efectos: list[str] = field(default_factory=list)
    acciones_config: dict[str, str] = field(default_factory=dict)
    score_final: dict = field(default_factory=dict)


def construir_guion(ciclos_exfil: int, ciclos_vpn: int, exponer: bool = False) -> list[tuple[str, str]]:
    guion = [("calentamiento", col.SESSION_STARTED)]
    for _ in range(CALENTAMIENTO):
        guion += [("calentamiento", col.FILE_WRITTEN), ("calentamiento", col.PROCESS_STARTED)]
    guion.append(("exfiltracion", col.PROCESS_STARTED))  # arranca demo_exfil
    if exponer:
        guion.append(("exposicion", col.NETWORK_CONNECTION))
    for _ in range(ciclos_exfil):
        guion += [("exfiltracion", tipo) for tipo in CICLO_EXFILTRACION]
    guion.append(("vpn", "__vpn__"))
    for _ in range(ciclos_vpn):
        guion += [("vpn", tipo) for tipo in CICLO_EXFILTRACION]
    return guion


def base_en_ventana(base: datetime, eventos: int, ahora: datetime) -> datetime:
    """Retrocede días enteros (misma hora del día) hasta que el último evento
    del guion no quede en el futuro respecto del reloj real `ahora`."""
    while base + timedelta(seconds=INTERVALO_SEG * eventos) > ahora:
        base -= timedelta(days=1)
    return base


def ejecutar_ensayo(http, base: datetime, *, ciclos_exfil: int = 5, ciclos_vpn: int = 1,
                    pais: str = "AR", pais_vpn: str = "RU", exponer: bool = False) -> Resultado:
    """Corre el guion contra `http` (TestClient) con el código real del agente.
    `base` es el instante del evento 0; el evento n se sella en base + 45 s * n."""
    guion = construir_guion(ciclos_exfil, ciclos_vpn, exponer)
    estado = {"pais": pais, "local": True, "n": 0}
    factory = EventFactory(
        UID_ENSAYO, agent_id="ensayo-pep-agente",
        country_provider=lambda: estado["pais"],
        time_provider=lambda: base + timedelta(seconds=INTERVALO_SEG * estado["n"]),
        is_local_ip_provider=lambda: estado["local"],
    )
    cliente = ClienteInProcess(http)
    enforcer = EnforcerFalso()
    res = Resultado(acciones_config=http.get("/config/acciones").json())

    http.post(f"/usuarios/{UID_ENSAYO}/reset").raise_for_status()
    for fase, tipo in guion:
        if tipo == "__vpn__":
            estado["pais"], estado["local"] = pais_vpn, False
            continue
        estado["n"] += 1
        efectos_antes = len(enforcer.efectos)
        # cfg solo se usa para bufferizar ante un error de transporte de requests,
        # que el TestClient no produce.
        params = dict(PARAMS_EXPOSICION) if fase == "exposicion" else {}
        handle_signal(Signal(tipo, params, dedup_key=""), factory, cliente, enforcer, cfg=None)
        v = cliente.veredictos[-1]
        res.hitos.setdefault(v["nivel_sugerido"], estado["n"])
        if "exposicion de contenido existente" in (v.get("motivo") or ""):
            res.hitos.setdefault("exposicion", estado["n"])
        res.filas.append({
            "n": estado["n"], "fase": fase, "tipo": tipo, "pais": estado["pais"],
            "score": v["risk_score_hibrido"], "nivel": v["nivel_sugerido"],
            "accion_id": v["accion_id"], "en_aprendizaje": v["en_aprendizaje"],
            "total_events": v["total_events"], "umbral": v["umbral_aprendizaje"],
            "efectos": enforcer.efectos[efectos_antes:],
        })
    res.confirmaciones = cliente.confirmaciones
    res.efectos = enforcer.efectos
    res.score_final = http.get(f"/usuarios/{UID_ENSAYO}/score").json()
    return res


def verificar(res: Resultado) -> list[str]:
    """Chequeos del ciclo captura -> decisión -> acción -> confirmación.
    Devuelve los fallos (vacío = ciclo cerrado)."""
    fallos = []
    for f in res.filas:
        if f["score"] is None or f["nivel"] not in res.acciones_config:
            fallos.append(f"evento #{f['n']}: sin puntaje o nivel desconocido ({f['nivel']})")
        # La acción es la configurada para el nivel, o 'alertar' si la API la
        # ablandó por aprendizaje (CU-04).
        esperadas = {res.acciones_config.get(f["nivel"])}
        if f["en_aprendizaje"]:
            esperadas.add("alertar")
        if f["accion_id"] not in esperadas:
            fallos.append(f"evento #{f['n']}: accion_id {f['accion_id']} no es {sorted(map(str, esperadas))}")
    for nivel in ("alto", "critico"):
        if nivel not in res.hitos:
            fallos.append(f"el guion no alcanza '{nivel}'")
    criticos = [f for f in res.filas if f["accion_id"] == "terminar_y_denegar"]
    if not criticos:
        fallos.append("ningún veredicto pidió terminar_y_denegar")
    elif "terminar" not in criticos[0]["efectos"] or "denegar" not in criticos[0]["efectos"]:
        fallos.append(f"el PEP no ejecutó terminar+denegar: {criticos[0]['efectos']}")
    if res.efectos.count("denegar") > 1:
        fallos.append("la denegación de carpeta no fue idempotente")
    if not res.confirmaciones:
        fallos.append("el agente no confirmó ninguna acción")
    else:
        ultima = res.confirmaciones[-1]
        if ultima["estado"] != "ejecutado":
            fallos.append(f"confirmación con estado {ultima['estado']}")
        if res.score_final.get("last_confirmacion_accion_id") != ultima["accion_id"] or \
                res.score_final.get("last_confirmacion_estado") != ultima["estado"]:
            fallos.append("GET /score no expone la última confirmación del agente")
    return fallos


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Ensayo del guion de demo del agente PEP.")
    p.add_argument("--hora-art", type=int, default=None,
                   help="hora local argentina del reloj de la maquina a simular "
                        "(default: hora actual); con el override activo no debe "
                        "cambiar el resultado")
    p.add_argument("--hora-simulada", type=int, default=HORA_SIMULADA_DEMO,
                   help="hora local argentina que el agente fuerza en los eventos "
                        "(--hora-simulada de agent.main)")
    p.add_argument("--sin-override", action="store_true",
                   help="fallback: sella los eventos con la hora real (comportamiento previo)")
    p.add_argument("--ciclos-exfil", type=int, default=5)
    p.add_argument("--ciclos-vpn", type=int, default=1)
    p.add_argument("--pais", default="AR")
    p.add_argument("--pais-vpn", default="RU")
    p.add_argument("--exponer", action="store_true",
                   help="3d: agrega la conexion de demo_exfil.py --exponer (IP publica con un archivo existente abierto)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    ahora = datetime.now(timezone.utc)  # reloj real: contra este valida la API
    reloj = ahora if args.hora_art is None else col.base_simulada(args.hora_art, ahora)
    base = reloj if args.sin_override else col.base_simulada(args.hora_simulada, reloj)
    eventos = sum(1 for _, t in construir_guion(args.ciclos_exfil, args.ciclos_vpn, args.exponer) if t != "__vpn__")
    base = base_en_ventana(base, eventos, ahora)

    with TestClient(app) as client:
        admin_key = os.getenv("SCORING_ADMIN_KEY")
        if admin_key:
            client.headers["X-API-Key"] = admin_key
        res = ejecutar_ensayo(client, base, ciclos_exfil=args.ciclos_exfil,
                              ciclos_vpn=args.ciclos_vpn, pais=args.pais, pais_vpn=args.pais_vpn, exponer=args.exponer)

    origen = "hora real (sin override)" if args.sin_override else "--hora-simulada"
    print(f"Reloj de la maquina simulado: {(reloj.hour - 3) % 24:02d}:00 ART")
    print(f"Eventos sellados desde {base:%Y-%m-%d %H:%M} UTC "
          f"({base - timedelta(hours=col.ART_UTC_OFFSET_HORAS):%H:%M} ART) por {origen}")
    print(f"{'#':>3}  {'fase':<13} {'tipo':<14} {'pais':<4} {'score':>6}  {'nivel':<8} "
          f"{'aprendizaje':<12} {'accion_id':<19} efecto en el PEP")
    print("-" * 100)
    for f in res.filas:
        aprendizaje = f"si ({f['total_events']}/{f['umbral']})" if f["en_aprendizaje"] else "no"
        print(f"{f['n']:>3}  {f['fase']:<13} {f['tipo']:<14} {f['pais']:<4} {f['score']:>6.2f}  "
              f"{f['nivel']:<8} {aprendizaje:<12} {f['accion_id']:<19} {'+'.join(f['efectos']) or '-'}")

    print()
    for nivel in ("bajo", "medio", "alto", "critico", "exposicion"):
        if nivel in res.hitos:
            print(f"  primer '{nivel}': evento #{res.hitos[nivel]}")
    print(f"  eventos totales: {len(res.filas)} (cobertura '{res.score_final['cobertura']}')")
    print(f"  confirmaciones del agente: {len(res.confirmaciones)}; ultima en GET /score: "
          f"{res.score_final.get('last_confirmacion_accion_id')} / "
          f"{res.score_final.get('last_confirmacion_estado')}")
    if len(res.filas) >= LIMITE_COBERTURA_LSTM:
        print(f"  AVISO: con {LIMITE_COBERTURA_LSTM}+ eventos se completa un chunk LSTM y el "
              f"score deja de ser IsoForest puro. Reducir --ciclos-exfil.")

    fallos = verificar(res)
    for fallo in fallos:
        print(f"  FALLO: {fallo}")
    if fallos:
        return 1
    print("  OK: captura -> decision -> accion -> confirmacion (ciclo PDP->PEP cerrado).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

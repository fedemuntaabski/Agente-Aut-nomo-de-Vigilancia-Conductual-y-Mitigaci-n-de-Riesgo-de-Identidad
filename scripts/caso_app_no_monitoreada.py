"""Escenario de riesgo para la demo en vivo del agente PEP: acceso a una
aplicacion fuera del inventario de recursos vigilados por archivo.

A diferencia de `demo_exfil.py` (exfiltracion de archivos vigilados por
filesystem), esta escena se apoya en `AppAccessCollector` (`agent/collectors.py`):
el agente real, corriendo aparte, detecta que aparece/desaparece en el snapshot
de procesos un ejecutable de `DEFAULT_APP_MARKERS` (`agent/config.py`) -o el
marcador que se le pase por `--app-marker`- y lo reporta como
`app_enabled`/`app_disabled`. No hay ninguna carpeta involucrada: el riesgo que
se muestra es "se accedio a una aplicacion que el inventario de vigilancia por
archivo no cubre", un vector distinto de crear/eliminar archivos, no una
exfiltracion de datos por si solo.

Igual que `demo_exfil.py`, este script NO arranca ni orquesta el agente -eso se
hace a mano, en otra terminal, con el comando que este script imprime en el
paso 3- y nunca habla con Redis/Postgres directo: agrega, respecto de
`demo_exfil.py`, un rol de monitor/reporter que solo hace lecturas puras contra
la API (`GET /usuarios/{uid}/score`, `GET /usuarios/{uid}/eventos-recientes`)
para poder imprimir en vivo el nivel/score/accion y el reporte final.

Este script SI orquesta el marcador liviano (Notepad por default): abre y
cierra la ventana real en primer plano en un hilo aparte, en paralelo al
monitoreo, para que la camara vea el efecto sin depender de que el operador lo
haga a mano (ver `ciclo_app_no_monitoreada`/`sesiones_31.md`).

Importante para el guion de grabacion: el enforcement de `terminar_procesos`
solo mata procesos que matchean `process_markers` (default `demo_exfil`,
`agent/config.py`), nunca los de `app_markers` (`agent/enforcement.py`). Esta
escena nunca muestra ni promete un kill visible de la app vigilada -lo que
se muestra es la suba de nivel/score y la accion que realmente dispare segun
el mapeo vigente (`GET /config/acciones`).

Uso tipico (dos terminales, ademas de esta):

    # Terminal 1: agente real, dry-run de enforcement salvo autorizacion
    # explicita para ver efectos reales. --app-marker explicito: el default
    # de esta escena (notepad.exe) no esta en DEFAULT_APP_MARKERS del agente.
    python -m agent.main --uid demo-canal-no-monitoreado --app-marker notepad.exe --dry-run-enforcement --allow-admin-key

    # Terminal 2: este script (chequea preflight, resetea el uid, abre/cierra
    # el marcador liviano solo, y monitorea en paralelo)
    python scripts/caso_app_no_monitoreada.py

`--app-marker` acepta cualquier ejecutable ya validado como estable para un
guion reproducible: sin comportamiento de multi-proceso ni relanzamiento
propio. `docs/general/sesiones_22.md` documenta por que se descarto
`outlook.exe` real como default (rafaga de eventos en el cold-start de perfil,
flapping espontaneo del proceso minutos despues de cerrado sin accion del
operador, transiciones de nivel mas rapidas de lo que el poll puede capturar)
-no reintroducir un marcador de ese tipo como default sin repetir esa
validacion.

Nota de calibracion (corrida de validacion real contra Redis, 2026-08-16, ver
docs/general/sesiones_20.md): abrir/cerrar el marcador repetidamente, sin
ningun otro factor de riesgo activo, hace subir el score de forma asintotica y
se estabiliza en nivel 'medio' (no llega a 'alto'; el objetivo default de este
script es 'medio' por eso). El caso historico donde un app_disabled solo
alcanzo 'alto' via regla_piso (docs/general/diagnostico_score_alto_visual.md)
tenia un override de pais/VPN activo en simultaneo. Para una toma corta que
llegue a 'alto', combinar con el mismo mecanismo de VPN que usa
`demo_exfil.py --vpn` (escribir COUNTRY_OVERRIDE_FILE/ISLOCALIP_OVERRIDE_FILE)
o pasar --objetivo-nivel alto y aceptar mas tiempo de grabacion/mas ciclos de
apertura y cierre.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import requests

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))
if str(REPO_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_DIR / "scripts"))

from agent.config import (  # noqa: E402
    COUNTRY_OVERRIDE_FILE,
    DEFAULT_API_URL,
    ISLOCALIP_OVERRIDE_FILE,
)

import demo_narracion  # noqa: E402

UID_DEFAULT = "demo-canal-no-monitoreado"
APP_MARKER_DEFAULT = "notepad.exe"
NIVEL_ORDEN = {"bajo": 0, "medio": 1, "alto": 2, "critico": 3}
CICLOS_APP_DEFAULT = 8
# Ritmo pensado para camara (abrir visible + cerrado = ~8s/ciclo), distinto del
# cadence rapido de sesiones_23.md paragraph 4 (~55 ciclos, tuneado para velocidad
# de score, no para narracion en video).
PAUSA_APP_SEG = 4.0


def _api_key(admin: bool = False) -> str | None:
    import os

    if admin:
        return os.getenv("SCORING_ADMIN_KEY")
    return os.getenv("SCORING_API_KEY") or os.getenv("SCORING_ADMIN_KEY")


def proceso_corriendo(marker: str) -> bool:
    """True si algun proceso vivo tiene un nombre que matchea `marker`
    (comparacion case-insensitive, igual que `AppAccessCollector._snapshot`)."""
    objetivo = marker.lower()
    for proc in psutil.process_iter():
        try:
            if (proc.name() or "").lower() == objetivo:
                return True
        except (psutil.Error, OSError):
            continue
    return False


def preflight(marker: str) -> bool:
    print("=" * 60)
    print("  PREFLIGHT: acceso a app fuera del inventario vigilado")
    print(f"  marcador vigilado: {marker}")
    print("=" * 60, flush=True)
    if proceso_corriendo(marker):
        print(f"  >> {marker} YA ESTA CORRIENDO en esta maquina.")
        print(f"  >> Cerralo antes de arrancar el agente: si {marker} ya esta")
        print("     en el snapshot cuando el agente arranca a sondear, no se")
        print("     genera el evento app_enabled que necesita la escena.")
        return False
    print(f"  {marker} no esta corriendo. Libre para arrancar el agente.")
    return True


def _abrir_notepad_foreground() -> subprocess.Popen:
    """Lanza Notepad visible en primer plano.

    El PID de este Popen es el del stub de la app empaquetada de Windows 11:
    se relanza a si misma y termina casi de inmediato, mientras el proceso real
    vive bajo otro PID (confirmado en docs/general/sesiones_20.md, parrafo
    'irrelevante para el script final...'). No usar este handle para cerrar.
    """
    return subprocess.Popen(["notepad.exe"])


def _pids_con_ventana_visible() -> set[int]:
    """PIDs duenios de al menos una ventana top-level visible y con titulo,
    via WinAPI EnumWindows. Distingue el proceso real de notepad.exe del
    stub de la app empaquetada de Windows 11, que no tiene ventana propia
    (confirmado en verificacion real, sesiones_31.md: process_iter() por
    nombre solo devolvia indistintamente cualquiera de los dos PIDs y a
    veces cerraba el stub dejando la ventana visible abierta)."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    pids: set[int] = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _callback(hwnd: int, _lparam: int) -> bool:
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pids.add(pid.value)
        return True

    user32.EnumWindows(_callback, 0)
    return pids


def _resolver_pid_real_notepad(*, intentos: int = 10, espera: float = 0.3) -> int | None:
    """Busca el PID real de notepad.exe -con ventana visible propia, no el
    stub empaquetado- por polling de psutil + WinAPI."""
    for _ in range(intentos):
        pids_visibles = _pids_con_ventana_visible()
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                if (proc.info["name"] or "").lower() == "notepad.exe" and proc.info["pid"] in pids_visibles:
                    return proc.info["pid"]
            except (psutil.Error, OSError):
                continue
        time.sleep(espera)
    return None


def _cerrar_notepad(pid_real: int | None) -> None:
    """Cierra el Notepad real por PID. Nunca usa taskkill /IM: eso mataria
    cualquier Notepad del operador, no solo el de la demo."""
    if pid_real is None:
        print("  (no se pudo resolver el PID real de notepad.exe; no se cierra nada)", flush=True)
        return
    try:
        psutil.Process(pid_real).terminate()
    except psutil.NoSuchProcess:
        pass


def ciclo_app_no_monitoreada(indice: int, pausa: float) -> None:
    demo_narracion.banner_escena(3, 2, f"[{indice:02d}] abriendo {APP_MARKER_DEFAULT} (app no vigilada)")
    _abrir_notepad_foreground()
    pid_real = _resolver_pid_real_notepad()
    time.sleep(pausa)
    demo_narracion.banner_escena(3, 2, f"[{indice:02d}] cerrando {APP_MARKER_DEFAULT}")
    _cerrar_notepad(pid_real)
    time.sleep(pausa)


def _ciclo_app_loop(ciclos: int, pausa: float) -> None:
    for indice in range(1, ciclos + 1):
        ciclo_app_no_monitoreada(indice, pausa)


def resetear_uid(api_url: str, uid: str) -> None:
    admin_key = _api_key(admin=True)
    if not admin_key:
        print("  (sin SCORING_ADMIN_KEY en el entorno: se omite el reset)", flush=True)
        return
    # DELETE y no POST /reset: este ultimo no limpia la lista de eventos-recientes (tope 30), y
    # con el uid saturado el conteo antes/despues del reporte queda plano (falsa anomalia).
    resp = requests.delete(f"{api_url}/usuarios/{uid}", headers={"X-API-Key": admin_key}, timeout=10)
    if resp.status_code not in (204, 404):
        resp.raise_for_status()
    print(f"  uid={uid} reseteado (score + eventos-recientes + historial Postgres limpios).", flush=True)


def consultar_score(api_url: str, uid: str) -> dict | None:
    resp = requests.get(
        f"{api_url}/usuarios/{uid}/score", headers={"X-API-Key": _api_key()}, timeout=10
    )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


def consultar_eventos_recientes(api_url: str, uid: str) -> list[dict]:
    resp = requests.get(
        f"{api_url}/usuarios/{uid}/eventos-recientes", headers={"X-API-Key": _api_key()}, timeout=10
    )
    resp.raise_for_status()
    return resp.json()["items"]


def monitorear(
    api_url: str, uid: str, objetivo_nivel: str, timeout: float, poll_interval: float,
    *, run: "demo_narracion.AuditoriaEscena",
) -> int:
    print("=" * 60)
    print("  ACCESO A APLICACION FUERA DEL INVENTARIO VIGILADO")
    print(f"  uid: {uid}  objetivo: nivel >= {objetivo_nivel}")
    print("=" * 60, flush=True)

    objetivo_orden = NIVEL_ORDEN[objetivo_nivel]
    inicio = time.monotonic()
    ultimo_conteo = 0
    # max_nivel_orden/nombre: el decay puede hacer que una lectura de nivel
    # objetivo ya haya bajado para la proxima consulta (sesiones_22.md,
    # hallazgo #4) - cortar por el maximo visto en cualquier lectura, no solo
    # por la ultima, para no perderse la ventana.
    max_nivel_orden = -1
    max_nivel_nombre: str | None = None
    nivel_registrado: str | None = None

    try:
        while True:
            transcurrido = time.monotonic() - inicio
            if transcurrido > timeout:
                print(f"  >> TIMEOUT ({timeout:.0f}s) sin alcanzar nivel {objetivo_nivel}.", flush=True)
                if max_nivel_nombre is not None:
                    print(
                        f"  >> maximo nivel observado durante el monitoreo: "
                        f"{max_nivel_nombre} (objetivo: {objetivo_nivel})",
                        flush=True,
                    )
                print(
                    f"  >> si las transiciones de nivel van mas rapido que "
                    f"--poll-interval ({poll_interval:.1f}s), pueden haberse "
                    "perdido ventanas de nivel sin ser leidas; probar con un "
                    "--poll-interval mas chico.",
                    flush=True,
                )
                break

            score = consultar_score(api_url, uid)
            eventos = consultar_eventos_recientes(api_url, uid)
            if len(eventos) != ultimo_conteo:
                nuevos = len(eventos) - ultimo_conteo
                ultimo_conteo = len(eventos)
                if score:
                    print(
                        f"  [{transcurrido:5.1f}s] +{nuevos} evento(s) -> "
                        f"nivel={score['nivel_sugerido']} "
                        f"score={score['risk_score_hibrido']} "
                        f"accion={score['accion_id']}",
                        flush=True,
                    )
                    if score["nivel_sugerido"] != nivel_registrado:
                        demo_narracion.registrar_transicion(
                            run, score["nivel_sugerido"], score["risk_score_hibrido"], score["accion_id"]
                        )
                        nivel_registrado = score["nivel_sugerido"]

            if score and score["nivel_sugerido"] in NIVEL_ORDEN:
                nivel_orden_actual = NIVEL_ORDEN[score["nivel_sugerido"]]
                if nivel_orden_actual > max_nivel_orden:
                    max_nivel_orden = nivel_orden_actual
                    max_nivel_nombre = score["nivel_sugerido"]
                if max_nivel_orden >= objetivo_orden:
                    if nivel_orden_actual >= objetivo_orden:
                        print(f"  >> nivel objetivo alcanzado: {score['nivel_sugerido']}", flush=True)
                    else:
                        print(
                            f"  >> nivel objetivo alcanzado en algun momento del "
                            f"monitoreo (maximo visto: {max_nivel_nombre}), aunque "
                            f"la lectura actual ya bajo a {score['nivel_sugerido']} "
                            "(decay)",
                            flush=True,
                        )
                    break

            time.sleep(poll_interval)
    except KeyboardInterrupt:
        print("\n  >> corte manual (Ctrl+C) - fin de la escena marcado por el operador.", flush=True)

    score_final = consultar_score(api_url, uid)
    eventos_final = consultar_eventos_recientes(api_url, uid)
    transcurrido = time.monotonic() - inicio
    run.eventos_despues = len(eventos_final)

    print("=" * 60)
    print("  REPORTE FINAL")
    if score_final:
        print(f"  nivel_sugerido:   {score_final['nivel_sugerido']}")
        print(f"  risk_score_hibrido: {score_final['risk_score_hibrido']}")
        print(f"  accion_id:        {score_final['accion_id']}")
        print(f"  accion_sugerida:  {score_final['accion_sugerida']}")
        print(f"  cobertura:        {score_final['cobertura']}")
    else:
        print("  sin score todavia (no llegaron eventos para este uid)")
    if max_nivel_nombre is not None:
        print(f"  nivel maximo observado (todo el monitoreo): {max_nivel_nombre}")
    print(f"  eventos observados: {len(eventos_final)} "
          "(eventos-recientes esta acotado, ver GET /config/eventos)")
    print(f"  tiempo transcurrido: {transcurrido:.1f}s")
    print("=" * 60, flush=True)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Escenario de riesgo: acceso a aplicacion fuera del inventario vigilado."
    )
    p.add_argument("--uid", default=UID_DEFAULT, help="uid de la escena (default: %(default)s)")
    p.add_argument(
        "--app-marker",
        default=APP_MARKER_DEFAULT,
        help="ejecutable vigilado a chequear/monitorear (debe coincidir con el "
        "--app-marker pasado al agente si se lo override; default: %(default)s)",
    )
    p.add_argument("--api-url", default=DEFAULT_API_URL, help="default: %(default)s")
    p.add_argument(
        "--objetivo-nivel",
        default="medio",
        choices=sorted(NIVEL_ORDEN, key=NIVEL_ORDEN.get),
        help="nivel minimo que corta el monitoreo (default: %(default)s; "
        "'alto' es alcanzable pero requiere muchos mas ciclos de apertura/cierre "
        "o combinar con el override de pais/VPN -ver nota de calibracion arriba)",
    )
    p.add_argument("--timeout", type=float, default=180.0, help="segundos maximos de monitoreo")
    p.add_argument("--poll-interval", type=float, default=2.0, help="segundos entre lecturas a la API")
    p.add_argument("--reset", dest="reset", action="store_true", default=True)
    p.add_argument("--no-reset", dest="reset", action="store_false", help="no resetear el uid antes de arrancar")
    p.add_argument("--ciclos-app", type=int, default=CICLOS_APP_DEFAULT,
                   help="ciclos de apertura/cierre automatico del marcador (default: %(default)s)")
    p.add_argument("--pausa-app", type=float, default=PAUSA_APP_SEG,
                   help="segundos que la ventana queda visible/cerrada por ciclo (default: %(default)s)")
    demo_narracion.agregar_flags_navegador(p)
    demo_narracion.agregar_flag_reporte(p)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    demo_narracion.banner_escena(3, 1, f"acceso a app fuera del inventario vigilado - uid={args.uid}")
    demo_narracion.abrir_dashboard(f"{args.dashboard_url}/usuarios/{args.uid}",
                                    no_abrir=not args.abrir_navegador)

    if not preflight(args.app_marker):
        return 1

    if args.reset:
        resetear_uid(args.api_url, args.uid)

    # --app-marker siempre explicito: DEFAULT_APP_MARKERS (agent/config.py) es una
    # allowlist de apps de exfiltracion y no incluye el marcador liviano de esta
    # escena, asi que omitirlo deja al agente sin generar app_enabled/app_disabled.
    comando_agente = (
        f"python -m agent.main --uid {args.uid} "
        f"--app-marker {args.app_marker} --dry-run-enforcement --allow-admin-key"
    )
    run = demo_narracion.iniciar_auditoria(
        3, "acceso a app fuera del inventario vigilado", uid=args.uid, api_url=args.api_url,
        comando_agente=comando_agente,
    )
    demo_narracion.verificar_reset_uid(run, args.api_url, args.uid, _api_key(admin=True), hecho=args.reset)

    demo_narracion.banner_escena(3, 2, "arrancar agente real y abrir/cerrar la app vigilada")
    print()
    print("  Arrancar ahora el agente real en otra terminal, por ejemplo:")
    print(f"    {comando_agente}")
    print("  (--dry-run-enforcement por default: solo sacarlo con autorizacion")
    print("   explicita para ejercitar efectos reales de enforcement)")
    try:
        run.eventos_antes = len(consultar_eventos_recientes(args.api_url, args.uid))
    except requests.RequestException:
        run.eventos_antes = None
    input("  Presionar Enter cuando el agente ya este corriendo y sondeando...")

    hilo_app: threading.Thread | None = None
    if args.app_marker.lower() == "notepad.exe":
        hilo_app = threading.Thread(
            target=_ciclo_app_loop, args=(args.ciclos_app, args.pausa_app), daemon=True
        )
        hilo_app.start()
    else:
        print(
            f"  (apertura/cierre automatico solo soportado para notepad.exe; "
            f"--app-marker={args.app_marker} -> abrir/cerrar a mano mientras se monitorea)",
            flush=True,
        )

    demo_narracion.banner_escena(3, 3, "monitoreo en vivo")
    try:
        codigo = monitorear(
            args.api_url, args.uid, args.objetivo_nivel, args.timeout, args.poll_interval, run=run
        )
    finally:
        if hilo_app is not None:
            # monitorear() puede cortar mucho antes de que termine la
            # automatizacion (validado en sesiones_31.md: 2.4s vs. ciclos
            # de varios segundos) -- esperar el tiempo total que puede
            # necesitar el hilo, no un timeout fijo corto, para no dejar
            # a Notepad abierto a mitad de un ciclo cuando el proceso sale.
            timeout_join = args.ciclos_app * 2 * args.pausa_app + 5
            hilo_app.join(timeout=timeout_join)
        demo_narracion.verificar_overrides_vpn(
            run, COUNTRY_OVERRIDE_FILE, ISLOCALIP_OVERRIDE_FILE, vpn_usado=False, revertir_por_diseno=False
        )
        demo_narracion.verificar_acl_carpeta(run, None)
        demo_narracion.reporte_auditoria(run, api_key=_api_key(), guardar=args.guardar_reporte)
    return codigo


if __name__ == "__main__":
    sys.exit(main())

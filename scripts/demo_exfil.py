"""Escenario de riesgo para la demo en vivo del agente PEP.

Genera actividad real y anómala sobre la carpeta vigilada (crear, modificar,
renombrar y borrar en ráfaga), imitando una exfiltración. El agente la detecta a
través del sistema de archivos, la envía al PDP y aplica la acción que la API
mapea al nivel: con el mapeo vigente 'alto' solo alerta y 'critico' termina este
proceso y deniega la carpeta (la ventana de consola desaparece en vivo).

El marcador 'demo_exfil' de la línea de comandos es lo que la allowlist del
agente busca. No renombrar el archivo sin actualizar `AgentConfig.process_markers`.

Uso:
    python scripts/demo_exfil.py
    python scripts/demo_exfil.py --vpn RU      # ademas simula salida por otro pais

    # Modo rapido para iteracion de desarrollo: solo verificar que el flujo
    # agente<->API<->frontend funciona, sin buscar reproducir nivel alto/critico
    # (para eso ya existe el escenario largo: --ciclos 14 --pausa 1.2 --vpn RU
    # --vpn-desde-ciclo 7). Un ciclo ya genera create/modify/rename/delete de
    # filesystem + un par de eventos de proceso, suficiente como smoke test:
    python scripts/demo_exfil.py --ciclos 1 --pausa 1.2

Nota: los archivos de override de VPN (country_override.txt, islocalip_override.txt
bajo DEMO_ROOT) no se revierten solos al terminar este script - quedan activos
hasta un `python -m agent.main --revert`. Una corrida repetida en modo rapido sin
--vpn puede heredar sin querer un override activo de una corrida --vpn anterior.
"""
from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import threading
import time
from datetime import date, datetime
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))
if str(REPO_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_DIR / "scripts"))

from agent.config import (  # noqa: E402
    COUNTRY_OVERRIDE_FILE,
    DEFAULT_API_URL,
    DEFAULT_WATCH_DIR,
    ISLOCALIP_OVERRIDE_FILE,
)

import requests  # noqa: E402

import demo_narracion  # noqa: E402

CONTENIDO = "registro confidencial de la organizacion\n" * 50
VIDA_AUXILIAR_SEG = 2.5  # debe superar el --poll-interval del agente
UID_DEFAULT = "demo-pfi"
ARCHIVO_EXISTENTE = "informe_existente.txt"  # --exponer: documento que ya estaba en la carpeta
DESTINO_EXPOSICION = ("1.1.1.1", 443)  # --exponer: IP publica (solo se abre la conexion TCP, no se envia nada)  # mismo default que usa la hoja de comandos para el agente


def _api_key() -> str | None:
    import os

    return os.getenv("SCORING_API_KEY") or os.getenv("SCORING_ADMIN_KEY")


def _vigilar_nivel_alto(
    api_url: str, uid: str, detenido: threading.Event, run: "demo_narracion.AuditoriaEscena"
) -> None:
    """Sondea el score en vivo (solo lectura), registra cada cambio de nivel,
    y avisa una vez, apenas el nivel cruza a 'alto', sin frenar ni intervenir
    en los ciclos de exfiltracion. Se sabe que sigue escalando a 'critico' si
    no se corta la grabacion aca."""
    avisado = False
    ultimo = None
    while not detenido.is_set():
        try:
            resp = requests.get(f"{api_url}/usuarios/{uid}/score",
                                 headers={"X-API-Key": _api_key()}, timeout=5)
            if resp.status_code == 200:
                score = resp.json()
                nivel = score.get("nivel_sugerido")
                if nivel != ultimo:
                    demo_narracion.registrar_transicion(
                        run, nivel, score.get("risk_score_hibrido"), score.get("accion_id")
                    )
                    ultimo = nivel
                if not avisado and nivel in ("alto", "critico"):
                    avisado = True
                    print()
                    print("*" * 66)
                    print("  *** NIVEL ALTO ALCANZADO -- con el mapeo vigente 'alto' solo alerta.")
                    print("  *** Termina el proceso y deniega la carpeta recien en 'critico'")
                    print("  *** (terminar_y_denegar); cortar la grabacion despues de verlo. ***")
                    print("*" * 66, flush=True)
        except requests.RequestException:
            pass
        detenido.wait(1.5)


def _lanzar_auxiliar() -> None:
    """Proceso efímero que aporta las señales app_enabled y app_disabled.

    Sin este par de señales el agregado diario se queda en 6 tipos distintos y
    el escenario no llega al nivel 'alto' antes de activar el país simulado.
    """
    subprocess.run([sys.executable, "-c", f"import time; time.sleep({VIDA_AUXILIAR_SEG})"],
                   check=False)


def resetear_uid(api_url: str, uid: str) -> bool:
    """Sin esto, `uid` arrastra el estado (incl. `n_distinct_countries`) de
    cualquier corrida anterior que haya usado el mismo uid -- confirmado en
    vivo: una corrida con el comando ya validado (sostiene 'alto' sin
    'critico' desde estado limpio) arranco directo en 'critico' porque el uid
    no se habia reseteado desde una corrida anterior en el mismo dia."""
    import os

    admin_key = os.getenv("SCORING_ADMIN_KEY")
    if not admin_key:
        print("  (sin SCORING_ADMIN_KEY en el entorno: se omite el reset)", flush=True)
        return False
    resp = requests.post(f"{api_url}/usuarios/{uid}/reset", headers={"X-API-Key": admin_key}, timeout=10)
    resp.raise_for_status()
    print(f"  uid={uid} reseteado (estado limpio en Redis).", flush=True)
    return True


def ciclo_exfiltracion(carpeta: Path, indice: int, pausa: float) -> None:
    """Un ciclo: crear -> modificar -> comprimir -> renombrar -> borrar."""
    origen = carpeta / f"dump_{indice:02d}.dat"

    print(f"  [{indice:02d}] copiando registros...", flush=True)
    origen.write_text(CONTENIDO, encoding="utf-8")
    time.sleep(pausa)

    print(f"  [{indice:02d}] comprimiendo...", flush=True)
    origen.write_text(CONTENIDO * 2, encoding="utf-8")
    time.sleep(pausa)
    _lanzar_auxiliar()

    destino = carpeta / f"dump_{indice:02d}.tmp"
    print(f"  [{indice:02d}] preparando envio...", flush=True)
    if destino.exists():
        destino.unlink()
    origen.rename(destino)
    time.sleep(pausa)

    print(f"  [{indice:02d}] borrando rastros...", flush=True)
    destino.unlink()
    time.sleep(pausa)


def _fechar_creacion(archivo: Path, dias: int) -> None:
    """Windows: lleva la fecha de creacion `dias` atras (simula un documento que ya existia)."""
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "& { (Get-Item -LiteralPath $args[0]).CreationTime = (Get-Date).AddDays(-[int]$args[1]) }",
                    str(archivo), str(dias)], check=False)


def exponer_contenido(carpeta: Path, segundos: float = VIDA_AUXILIAR_SEG * 2) -> bool:
    """3d: con un archivo de la carpeta creado antes de hoy abierto, abre una conexion TCP a una IP publica y la
    sostiene `segundos` (mas que el sondeo del agente). El agente la reporta con `archivos_abiertos` y la API fija el
    nivel minimo por exposicion de contenido existente hacia un destino externo nuevo. Sin red, no hay conexion."""
    archivo = carpeta / ARCHIVO_EXISTENTE
    if not archivo.exists():
        archivo.write_text(CONTENIDO, encoding="utf-8")
    if datetime.fromtimestamp(archivo.stat().st_ctime).date() >= date.today():
        _fechar_creacion(archivo, 2)
    print(f"  [exp] abriendo {archivo.name} y conectando a {DESTINO_EXPOSICION[0]}:{DESTINO_EXPOSICION[1]}...", flush=True)
    with open(archivo, "rb"):
        try:
            with socket.create_connection(DESTINO_EXPOSICION, timeout=5):
                time.sleep(segundos)
        except OSError as exc:
            print(f"  [exp] sin conexion ({exc}): el detector de exposicion no se puede mostrar", flush=True)
            return False
    return True


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Escenario de riesgo para la demo del PEP.")
    p.add_argument("--carpeta", type=Path, default=DEFAULT_WATCH_DIR, help="carpeta vigilada")
    p.add_argument("--ciclos", type=int, default=5, help="ciclos de exfiltracion a simular")
    p.add_argument("--pausa", type=float, default=1.5,
                   help="segundos entre operaciones (da tiempo al agente a reaccionar)")
    p.add_argument("--vpn", default=None,
                   help="codigo de pais a simular como IP de salida (ej. RU)")
    p.add_argument("--vpn-desde-ciclo", type=int, default=1,
                   help="ciclo en el que se activa el pais simulado "
                        "(match exacto; una vez activado permanece asi)")
    p.add_argument("--exponer", action="store_true",
                   help="3d: antes de los ciclos, con un documento existente de la carpeta abierto, abre una conexion a "
                        "una IP publica (dispara el detector de exposicion; necesita red)")
    p.add_argument("--uid", default=UID_DEFAULT,
                   help="uid con el que corre el agente real en Terminal 1, solo para el banner "
                        "de nivel alto y el deep-link al dashboard (default: %(default)s)")
    p.add_argument("--api-url", default=DEFAULT_API_URL,
                   help="base URL de la API real, solo para el sondeo de nivel alto (default: %(default)s)")
    p.add_argument("--no-notify", action="store_true",
                   help="modo de ensayo adicional: desactiva los 4 niveles de notif_niveles durante "
                        "esta corrida (PUT /config/notificaciones) para no mandar emails reales al "
                        "escalar a 'alto', y los restaura al terminar. Requiere SCORING_ADMIN_KEY. "
                        "Sin esta flag el comportamiento no cambia.")
    p.add_argument("--reset", dest="reset", action="store_true", default=True)
    p.add_argument("--no-reset", dest="reset", action="store_false",
                   help="no resetear el uid antes de arrancar (default: si resetea -- sin esto, "
                        "el uid hereda estado de corridas anteriores y puede arrancar ya en "
                        "'alto'/'critico' en vez de escalar en vivo durante esta corrida)")
    demo_narracion.agregar_flags_navegador(p)
    demo_narracion.agregar_flag_explorer(p)
    demo_narracion.agregar_flag_reporte(p)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.carpeta.is_dir():
        print(f"ERROR: la carpeta vigilada no existe: {args.carpeta}", file=sys.stderr)
        return 1
    if args.ciclos < 1:
        parser.error(f"--ciclos debe ser >= 1 (recibido: {args.ciclos})")
    if args.pausa < 0:
        parser.error(f"--pausa no puede ser negativa (recibido: {args.pausa})")

    demo_narracion.banner_escena(2, 1, f"exfiltracion de datos en curso - uid={args.uid}")
    demo_narracion.abrir_dashboard(f"{args.dashboard_url}/usuarios/{args.uid}",
                                    no_abrir=not args.abrir_navegador)
    demo_narracion.abrir_explorer(args.carpeta, no_abrir=not args.abrir_explorer)
    print("=" * 52)
    print("  EXFILTRACION DE DATOS EN CURSO")
    print(f"  origen: {args.carpeta}")
    print("=" * 52, flush=True)

    run = demo_narracion.iniciar_auditoria(2, "exfiltracion de datos", uid=args.uid, api_url=args.api_url)
    run.no_notify = args.no_notify

    reset_hecho = args.reset and resetear_uid(args.api_url, args.uid)
    demo_narracion.verificar_reset_uid(
        run, args.api_url, args.uid, _api_key(), hecho=reset_hecho,
        omitido="reset omitido (--no-reset)" if not args.reset else "reset omitido (sin SCORING_ADMIN_KEY)",
    )

    import os

    admin_key = os.getenv("SCORING_ADMIN_KEY")
    notif_original = None
    try:
        resp = requests.get(f"{args.api_url}/config/notificaciones",
                             headers={"X-API-Key": _api_key()}, timeout=10)
        resp.raise_for_status()
        notif_original = resp.json()
    except requests.RequestException as exc:
        print(f"  (no se pudo leer /config/notificaciones: {exc} -- se omite el chequeo)", flush=True)

    if notif_original is not None:
        niveles_que_notifican = [n for n, on in notif_original.get("notif_niveles", {}).items() if on]
        if args.no_notify:
            if not admin_key:
                print("  ADVERTENCIA: --no-notify pedido pero SCORING_ADMIN_KEY no esta en el "
                      "entorno -- no se puede aplicar (PUT /config/notificaciones es admin-gated).",
                      flush=True)
            else:
                notif_ensayo = {
                    "emails_admin": notif_original["emails_admin"],
                    "notif_niveles": {n: False for n in notif_original["notif_niveles"]},
                }
                requests.put(f"{args.api_url}/config/notificaciones", json=notif_ensayo,
                             headers={"X-API-Key": admin_key}, timeout=10).raise_for_status()
                print("  MODO ENSAYO (--no-notify): notif_niveles desactivado en los 4 niveles para "
                      "esta corrida -- no se va a mandar ningun email real.", flush=True)
        elif niveles_que_notifican:
            print(f"  ATENCION: esta corrida SI puede disparar un email real a "
                  f"{notif_original.get('emails_admin') or '(sin emails_admin configurados)'} "
                  f"al escalar a nivel {niveles_que_notifican} (notif_niveles=True en esos niveles, "
                  "y esta escena escala a proposito hasta 'alto'). Usa --no-notify para ensayar "
                  "sin mandar emails reales.", flush=True)
        else:
            print("  notif_niveles: ningun nivel en True. Esta corrida no deberia disparar "
                  "ningun email real.", flush=True)
    run.notif_original = notif_original

    detenido = threading.Event()
    hilo_vigia = threading.Thread(
        target=_vigilar_nivel_alto, args=(args.api_url, args.uid, detenido, run), daemon=True
    )
    hilo_vigia.start()

    vpn_activado = False
    try:
        if args.exponer:
            exponer_contenido(args.carpeta)
        for indice in range(1, args.ciclos + 1):
            if args.vpn and indice == args.vpn_desde_ciclo:
                demo_narracion.banner_escena(2, 2, f"activando pais simulado (VPN {args.vpn})")
                COUNTRY_OVERRIDE_FILE.write_text(args.vpn, encoding="utf-8")
                ISLOCALIP_OVERRIDE_FILE.write_text("false", encoding="utf-8")
                print(f"  >> saliendo por VPN ({args.vpn}), fuera de la red corporativa", flush=True)
                vpn_activado = True
            try:
                ciclo_exfiltracion(args.carpeta, indice, args.pausa)
            except PermissionError:
                print("  >> ACCESO DENEGADO: el agente restringio la carpeta", flush=True)
                return 2
    finally:
        detenido.set()
        if args.no_notify and admin_key and notif_original is not None:
            requests.put(f"{args.api_url}/config/notificaciones", json=notif_original,
                         headers={"X-API-Key": admin_key}, timeout=10)
            print("  notif_niveles restaurado al original.", flush=True)
        demo_narracion.verificar_overrides_vpn(
            run, COUNTRY_OVERRIDE_FILE, ISLOCALIP_OVERRIDE_FILE,
            vpn_usado=vpn_activado, revertir_por_diseno=True,
        )
        if args.no_notify:
            demo_narracion.verificar_notif_restaurado(run, args.api_url, admin_key or _api_key(), notif_original)
        else:
            run.limpieza.append(demo_narracion.ItemLimpieza(
                "notif_niveles", False, "no aplica (sin --no-notify, nada que restaurar)", None, "",
            ))
        demo_narracion.verificar_acl_carpeta(run, args.carpeta)
        demo_narracion.reporte_auditoria(run, api_key=_api_key(), guardar=args.guardar_reporte)

    demo_narracion.banner_escena(2, 3, "resultado final")
    print("  exfiltracion completada (el agente no intervino)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

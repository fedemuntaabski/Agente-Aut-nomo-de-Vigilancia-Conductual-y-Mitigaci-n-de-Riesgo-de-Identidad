"""Escenario de riesgo para la demo en vivo del agente PEP: conexion de red
saliente real, capturada por `NetworkCollector` (`agent/collectors.py:291-372`).

A diferencia de `demo_exfil.py --vpn` (que solo escribe metadata de pais/IP
sobre eventos de filesystem ya existentes) y de `caso_app_no_monitoreada.py`
(que usa `AppAccessCollector`), esta escena abre una conexion TCP real por
loopback: el propio script levanta un listener local, se conecta a si mismo, y
la cierra - sin depender de ningun host externo, de internet, ni de software de
terceros con comportamiento propio (leccion documentada de outlook.exe como
marcador: cero dependencias impredecibles).

`NetworkCollector` (`scope="marked"`, default) solo mira conexiones ESTABLISHED
de procesos cuyo cmdline completo matchea alguno de sus `process_markers`. Como
este script se invoca como `python scripts/caso_conexion_red.py`, su propio
cmdline ya contiene el nombre del archivo - el marcador por default
(`caso_conexion_red.py`, nombre completo, no un fragmento corto) evita colision
accidental con el cmdline de cualquier otro proceso real del sistema.

Cada ciclo usa un puerto de listener nuevo (nunca reutilizado, `--puerto-base` +
indice de ciclo) para que la tupla `(pid, ip, puerto)` que diffea el colector
sea siempre nueva por diseno, sin depender de que la conexion anterior ya haya
desaparecido del snapshot antes del proximo poll del agente (1.0s default) ni
de la ventana de dedup del Debouncer (2.0s default, dedup_key
`net:{pid}:{ip}:{port}`).

Nota de diseno (a confirmar en la corrida real, no verificable solo leyendo el
codigo): cliente y servidor corren en el mismo proceso sobre loopback, asi que
`psutil.Process(pid).net_connections()` probablemente ve DOS conexiones
ESTABLISHED por ciclo (lado cliente: puerto remoto fijo del ciclo; lado
servidor/accept: puerto remoto efimero asignado por el SO al cliente) - dos
eventos `public_share_accessed` por ciclo en vez de uno. El dimensionamiento de
`--ciclos` de mas abajo cuenta solo el lado cliente (garantizado por diseno);
el segundo es un bonus no garantizado.

El tipo de evento es `public_share_accessed` (constante `NETWORK_CONNECTION`,
`agent/collectors.py:60` - mapeo forzado al vocabulario CLUE-LDS, no literal).
No esta en `EVENTOS_RECURSO_SENSIBLE` (`hybrid_service.py:58`, solo eventos de
archivo), asi que mientras `state.total_events < 20` (`UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS`,
`hybrid_service.py:45`) la accion queda forzada a `"alertar"` sin importar el
nivel. `isLocalIP`/`role` del payload no se leen en ningun lado del scoring -
el unico efecto real es indirecto: diversidad de tipos/paises en el agregado
diario IsoForest y features temporales/de continuidad en LSTM. Por eso mismo,
repetir siempre el mismo tipo de evento sube el score de forma asintotica
(mismo patron que `caso_app_no_monitoreada.py` con `app_enabled`/`app_disabled`)
y el objetivo default de esta escena es 'medio', no 'alto' - para 'alto' o
'critico' hace falta combinar con `--vpn`, igual mecanismo que `demo_exfil.py`.

Uso tipico (dos terminales, ademas de esta):

    # Terminal 1: agente real. --dry-run-enforcement por default: el propio
    # marcador de esta escena matchea process_markers, asi que un
    # terminar_procesos real (nivel 'alto' sin dry-run) mataria la consola de
    # la propia escena.
    python -m agent.main --uid demo-conexion-red --process-marker caso_conexion_red.py --dry-run-enforcement --allow-admin-key

    # Terminal 2: este script (chequea preflight, resetea el uid, genera las
    # conexiones, monitorea)
    python scripts/caso_conexion_red.py

Para escalar a 'alto'/'critico', combinar con el mecanismo de VPN existente
(mismos archivos que `demo_exfil.py --vpn`, no se reimplementa nada):

    python scripts/caso_conexion_red.py --vpn RU --vpn-desde-ciclo 13

Nota: igual que `demo_exfil.py`, los archivos de override de VPN
(country_override.txt, islocalip_override.txt bajo DEMO_ROOT) no se revierten
solos - queda pendiente `python -m agent.main --revert` si se uso `--vpn`.
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
from pathlib import Path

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

import psutil  # noqa: E402
import requests  # noqa: E402

import demo_narracion  # noqa: E402

UID_DEFAULT = "demo-conexion-red"
MARCADOR_DEFAULT = "caso_conexion_red.py"
LISTENER_HOST = "127.0.0.1"
PUERTO_BASE_DEFAULT = 51000
CICLOS_DEFAULT = 5  # 25 llevaba a 'alto' (hasta 84); medido 2026-10-26 con --hora-simulada 11: 5 ciclos -> max 69,5 (medio, margen corto)
DWELL_DEFAULT_SEG = 1.5  # > DEFAULT_POLL_INTERVAL_SEC (1.0s, agent/config.py:51)
PAUSA_DEFAULT_SEG = 0.5
NIVEL_ORDEN = {"bajo": 0, "medio": 1, "alto": 2, "critico": 3}


def _api_key(admin: bool = False) -> str | None:
    import os

    if admin:
        return os.getenv("SCORING_ADMIN_KEY")
    return os.getenv("SCORING_API_KEY") or os.getenv("SCORING_ADMIN_KEY")


def _marker_en_cmdline(marker: str, proc: psutil.Process) -> bool:
    """A diferencia de `NetworkCollector._matched_pids` (agent/collectors.py:350-351,
    substring sobre el cmdline completo), este preflight compara contra CUALQUIER
    proceso del sistema, no solo contra targets configurados a proposito -- un
    substring crudo genera falsos positivos con cualquier proceso que solo
    mencione el nombre del archivo (editor/IDE, un wrapper de shell, un script
    de diagnostico que lo tenga como texto en su propio cmdline; confirmado en
    vivo: un `python -c "..."` con el marker en el cuerpo del script matcheaba
    sin ejecutar nada relacionado). Por eso aca se exige que el marker sea el
    nombre de archivo exacto de alguno de los argumentos (`scripts/<marker>`,
    no cualquier substring dentro de un argumento mas largo)."""
    try:
        argv = proc.cmdline() or []
    except (psutil.Error, OSError):
        return False
    for token in argv:
        try:
            if Path(token).name == marker:
                return True
        except (ValueError, OSError):
            continue
    return False


def _es_proceso_agente(proc: psutil.Process) -> bool:
    """El agente real, arrancado con `--process-marker <marker>`, trae el
    propio marcador como valor de un argumento en su cmdline - no es un
    proceso en conflicto, es el consumidor esperado de la senal. Sin esta
    exclusion, `marcador_en_uso` se auto-bloquea apenas el agente ya esta
    corriendo (hallazgo de la validacion en vivo, no anticipado por lectura
    de codigo: el preflight solo debe excluir procesos que SON el agente,
    no que EJECUTAN un script marcado)."""
    try:
        cmdline = " ".join(proc.cmdline() or [])
    except (psutil.Error, OSError):
        return False
    return "agent.main" in cmdline or "agent\\main.py" in cmdline or "agent/main.py" in cmdline


def _pids_arbol_propio() -> set[int]:
    """PIDs del propio arbol de proceso (ancestros + descendientes), no solo
    el propio PID. Confirmado en vivo con 2 wrappers de lanzamiento reales:
    (1) `.venv/Scripts/python.exe` en Windows es un stub "venvlauncher" que
    SIEMPRE corre como hijo el interprete "home" real (`pyvenv.cfg`) con
    identico argv -- cada corrida de este script existe como 2 PIDs, no 1;
    (2) cualquier wrapper de lanzamiento (`timeout`, `bash -c`, una tarea de
    CI) que invoque este script trae el propio nombre de archivo en SU
    cmdline como ancestro, no como una segunda instancia en paralelo. Sin
    esta exclusion, el proceso que ejecuta el chequeo ve a su propio
    lanzador o hijo como "otro proceso" con el marcador y se autobloquea
    siempre en cualquier maquina Windows con venv estandar."""
    propio = psutil.Process(os.getpid())
    pids = {propio.pid}
    try:
        pids.update(p.pid for p in propio.parents())
    except psutil.Error:
        pass
    try:
        pids.update(p.pid for p in propio.children(recursive=True))
    except psutil.Error:
        pass
    return pids


def marcador_en_uso(marker: str) -> bool:
    pids_propios = _pids_arbol_propio()
    for proc in psutil.process_iter():
        if proc.pid in pids_propios:
            continue
        try:
            if _es_proceso_agente(proc):
                continue
            if _marker_en_cmdline(marker, proc):
                return True
        except (psutil.Error, OSError):
            continue
    return False


def puerto_libre(puerto: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((LISTENER_HOST, puerto))
        except OSError:
            return False
    return True


def puertos_para(ciclos: int, base: int) -> list[int]:
    return [base + i for i in range(1, ciclos + 1)]


def preflight(marker: str, puertos: list[int]) -> bool:
    demo_narracion.banner_escena(5, 1, "preflight - chequeando marcador y puertos libres")
    print("=" * 60)
    print("  PREFLIGHT: conexion de red saliente real (NetworkCollector)")
    print(f"  marcador vigilado: {marker}")
    print(f"  puertos a usar: {puertos[0]}-{puertos[-1]}")
    print("=" * 60, flush=True)
    if marcador_en_uso(marker):
        print(f"  >> otro proceso ya tiene '{marker}' en su cmdline.")
        print("  >> cerralo antes de arrancar: podria contaminar el mismo")
        print("     marcador que usa esta escena para NetworkCollector.")
        return False
    for puerto in puertos:
        if not puerto_libre(puerto):
            print(f"  >> puerto {puerto} ya esta en uso. Liberalo o cambia --puerto-base.")
            return False
    print(f"  marcador libre, {len(puertos)} puertos libres. Listo para arrancar el agente.")
    return True


def resetear_uid(api_url: str, uid: str) -> None:
    """DELETE (no POST /reset): esta escena reusa siempre el mismo uid entre
    corridas. POST /reset solo limpia scoring:{uid}, no la lista Redis de
    eventos-recientes (tope fijo, EVENTOS_RECIENTES_LIMITE_DEFAULT=30,
    api/app/scoring/config_store.py) -- si esa lista ya esta saturada de una
    corrida anterior, el conteo antes/despues que arma reporte_auditoria()
    se queda plano aunque entren eventos nuevos de verdad. DELETE
    (api/app/scoring/routes.py) limpia score + eventos-recientes + historial
    Postgres de este uid, pensado explicitamente para este caso de reuso."""
    admin_key = _api_key(admin=True)
    if not admin_key:
        print("  (sin SCORING_ADMIN_KEY en el entorno: se omite el reset)", flush=True)
        return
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


BARRA_ANCHO = 20
BARRA_REFRESCO_SEG = 0.2


def _barra_dwell(indice: int, total: int, puerto: int, dwell: float) -> None:
    """Redibuja una barra de progreso en la misma linea (\\r) mientras la
    conexion sigue ESTABLISHED -- unico indicador visual disponible para una
    conexion loopback, que de otro modo no deja rastro visible en el SO."""
    inicio = time.monotonic()
    while True:
        transcurrido = time.monotonic() - inicio
        if transcurrido >= dwell:
            break
        llenos = min(BARRA_ANCHO, int(BARRA_ANCHO * transcurrido / dwell))
        barra = "#" * llenos + "." * (BARRA_ANCHO - llenos)
        sys.stdout.write(
            f"\r  [{barra}] conexion ACTIVA  ciclo {indice:02d}/{total:02d}  "
            f"puerto={puerto}  {transcurrido:4.1f}/{dwell:.1f}s"
        )
        sys.stdout.flush()
        time.sleep(min(BARRA_REFRESCO_SEG, dwell - transcurrido))
    barra_completa = "#" * BARRA_ANCHO
    sys.stdout.write(
        f"\r  [{barra_completa}] conexion ACTIVA  ciclo {indice:02d}/{total:02d}  "
        f"puerto={puerto}  {dwell:.1f}/{dwell:.1f}s\n"
    )
    sys.stdout.flush()


def ciclo_conexion(puerto: int, indice: int, dwell: float, total: int = 1) -> None:
    """Un ciclo: levantar listener propio -> conectarse a si mismo -> sostener
    la conexion ESTABLISHED `dwell` segundos (con barra de progreso en vivo) ->
    cerrar todo."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    aceptado: list[socket.socket] = []
    cliente: socket.socket | None = None
    try:
        listener.bind((LISTENER_HOST, puerto))
        listener.listen(1)

        def _accept() -> None:
            try:
                conn, _addr = listener.accept()
                aceptado.append(conn)
            except OSError:
                pass

        hilo_accept = threading.Thread(target=_accept, daemon=True)
        hilo_accept.start()

        cliente = socket.create_connection((LISTENER_HOST, puerto), timeout=5)
        hilo_accept.join(timeout=5)

        _barra_dwell(indice, total, puerto, dwell)
    finally:
        if cliente is not None:
            cliente.close()
        for conn in aceptado:
            conn.close()
        listener.close()


def ejecutar_ciclos(
    ciclos: int,
    puerto_base: int,
    dwell: float,
    pausa: float,
    vpn: str | None,
    vpn_desde_ciclo: int,
) -> bool:
    """Devuelve True si el override de pais simulado se activo durante la corrida."""
    demo_narracion.banner_escena(5, 2, "generando conexiones de red salientes (loopback)")
    print("=" * 60)
    print("  CONEXION DE RED SALIENTE EN CURSO")
    print(f"  ciclos: {ciclos}  puertos: {puerto_base + 1}-{puerto_base + ciclos}")
    print("=" * 60, flush=True)

    vpn_activado = False
    for indice, puerto in enumerate(puertos_para(ciclos, puerto_base), start=1):
        if vpn and indice == vpn_desde_ciclo:
            demo_narracion.banner_escena(5, 3, f"activando pais simulado (VPN {vpn})")
            COUNTRY_OVERRIDE_FILE.write_text(vpn, encoding="utf-8")
            ISLOCALIP_OVERRIDE_FILE.write_text("false", encoding="utf-8")
            print(f"  >> saliendo por VPN ({vpn}), fuera de la red corporativa", flush=True)
            vpn_activado = True
        ciclo_conexion(puerto, indice, dwell, ciclos)
        if pausa > 0:
            print(f"  [  ] idle -- esperando {pausa:.1f}s antes del siguiente ciclo", flush=True)
        time.sleep(pausa)

    print("  conexiones completadas", flush=True)
    return vpn_activado


def monitorear(
    api_url: str, uid: str, objetivo_nivel: str, timeout: float, poll_interval: float,
    *, run: "demo_narracion.AuditoriaEscena",
) -> int:
    demo_narracion.banner_escena(5, 4, "monitoreo en vivo")
    print("=" * 60)
    print("  CONEXION DE RED SALIENTE (public_share_accessed)")
    print(f"  uid: {uid}  objetivo: nivel >= {objetivo_nivel}")
    print("=" * 60, flush=True)

    objetivo_orden = NIVEL_ORDEN[objetivo_nivel]
    inicio = time.monotonic()
    ultimo_conteo = 0
    # max_nivel_orden/nombre: el decay puede hacer que una lectura de nivel
    # objetivo ya haya bajado para la proxima consulta (mismo hallazgo que
    # caso_app_no_monitoreada.py, sesiones_22.md #4) - cortar por el maximo
    # visto en cualquier lectura, no solo por la ultima.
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
        description="Escenario de riesgo: conexion de red saliente real (NetworkCollector)."
    )
    p.add_argument("--uid", default=UID_DEFAULT, help="uid de la escena (default: %(default)s)")
    p.add_argument(
        "--marker",
        default=MARCADOR_DEFAULT,
        help="substring que debe matchear el cmdline del proceso (pasar el mismo "
        "valor a --process-marker del agente; default: %(default)s)",
    )
    p.add_argument("--api-url", default=DEFAULT_API_URL, help="default: %(default)s")
    p.add_argument("--puerto-base", type=int, default=PUERTO_BASE_DEFAULT, help="default: %(default)s")
    p.add_argument("--ciclos", type=int, default=CICLOS_DEFAULT, help="conexiones a abrir (default: %(default)s)")
    p.add_argument("--dwell", type=float, default=DWELL_DEFAULT_SEG,
                   help="segundos que cada conexion queda ESTABLISHED (default: %(default)s)")
    p.add_argument("--pausa", type=float, default=PAUSA_DEFAULT_SEG,
                   help="segundos entre el cierre de un ciclo y el siguiente (default: %(default)s)")
    p.add_argument("--vpn", default=None, help="codigo de pais a simular como IP de salida (ej. RU)")
    p.add_argument("--vpn-desde-ciclo", type=int, default=1,
                   help="ciclo en el que se activa el pais simulado (default: %(default)s)")
    p.add_argument(
        "--objetivo-nivel",
        default="medio",
        choices=sorted(NIVEL_ORDEN, key=NIVEL_ORDEN.get),
        help="nivel minimo que corta el monitoreo (default: %(default)s; "
        "'alto'/'critico' requieren combinar con --vpn)",
    )
    p.add_argument("--timeout", type=float, default=180.0, help="segundos maximos de monitoreo")
    p.add_argument("--poll-interval", type=float, default=2.0, help="segundos entre lecturas a la API")
    p.add_argument("--reset", dest="reset", action="store_true", default=True)
    p.add_argument("--no-reset", dest="reset", action="store_false", help="no resetear el uid antes de arrancar")
    demo_narracion.agregar_flags_navegador(p)
    demo_narracion.agregar_flag_reporte(p)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.ciclos < 1:
        parser.error(f"--ciclos debe ser >= 1 (recibido: {args.ciclos})")
    if args.dwell <= 0:
        parser.error(f"--dwell debe ser > 0 (recibido: {args.dwell})")
    if args.pausa < 0:
        parser.error(f"--pausa no puede ser negativa (recibido: {args.pausa})")

    demo_narracion.abrir_dashboard(f"{args.dashboard_url}/usuarios/{args.uid}",
                                    no_abrir=not args.abrir_navegador)

    puertos = puertos_para(args.ciclos, args.puerto_base)
    if not preflight(args.marker, puertos):
        return 1

    if args.reset:
        resetear_uid(args.api_url, args.uid)

    comando_agente = (
        f"python -m agent.main --uid {args.uid} "
        f"--process-marker {args.marker} --dry-run-enforcement --allow-admin-key"
    )
    run = demo_narracion.iniciar_auditoria(
        5, "conexion de red saliente real", uid=args.uid, api_url=args.api_url, comando_agente=comando_agente
    )
    demo_narracion.verificar_reset_uid(run, args.api_url, args.uid, _api_key(admin=True), hecho=args.reset)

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

    vpn_activado = False
    try:
        vpn_activado = ejecutar_ciclos(
            args.ciclos, args.puerto_base, args.dwell, args.pausa, args.vpn, args.vpn_desde_ciclo
        )
        codigo = monitorear(
            args.api_url, args.uid, args.objetivo_nivel, args.timeout, args.poll_interval, run=run
        )
    finally:
        demo_narracion.verificar_overrides_vpn(
            run, COUNTRY_OVERRIDE_FILE, ISLOCALIP_OVERRIDE_FILE,
            vpn_usado=vpn_activado, revertir_por_diseno=True,
        )
        demo_narracion.verificar_acl_carpeta(run, None)
        demo_narracion.reporte_auditoria(run, api_key=_api_key(), guardar=args.guardar_reporte)
    return codigo


if __name__ == "__main__":
    sys.exit(main())

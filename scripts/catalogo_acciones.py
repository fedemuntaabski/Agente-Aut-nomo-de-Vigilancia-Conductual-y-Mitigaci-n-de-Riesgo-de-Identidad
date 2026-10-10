"""Recorre el catalogo completo de 6 acciones de enforcement (config_store.ACCIONES_VALIDAS),
no solo las 2 que ejercita demo_exfil.py (terminar_procesos, denegar_carpeta).

Reutiliza el mecanismo real de demo_exfil.py (rafaga real de archivos en la carpeta
CONFIDENCIAL vigilada + activacion del override de pais simulado) para llevar el
score por los 4 niveles (bajo/medio/alto/critico) con eventos genuinos capturados
por el agente PEP real -- no `POST /eventos` sintetico. Antes de cada una de 2
pasadas reconfigura el mapeo nivel->accion_id via `PUT /config/acciones`; en
teoria las 2 pasadas cubren las 6 acciones del catalogo, pero en la practica
'alto' no se observa de forma confiable con esta calibracion (ver limitacion
mas abajo) -- 4/6 acciones confirmadas en vivo, no 6/6:

    pasada 1: bajo=alertar        medio=suspender_proceso  alto=terminar_procesos    critico=denegar_carpeta
    pasada 2: bajo=alertar        medio=notificar_admin    alto=terminar_y_denegar   critico=denegar_carpeta

Requiere un UNICO agente real corriendo durante las 2 pasadas (no se reinicia entre
pasadas -- ver comando sugerido mas abajo). **--dry-run-enforcement no es opcional
para este guion: es un requisito funcional, no solo una precaucion.** Si el agente
ejecutara `denegar_carpeta` de verdad al llegar a 'critico' en la pasada 1, la
carpeta vigilada quedaria bloqueada y la pasada 2 no podria seguir escribiendo ahi.

Restaura el mapeo nivel->accion_id y `notif_niveles` originales (los que estaban
configurados en Redis antes de correr) al finalizar, incluso si el guion se
interrumpe a mitad de camino (try/finally). Si el proceso se interrumpe a mano
(Ctrl+C) a mitad de una pasada, confirmar `GET /config/acciones` despues y
restaurar manual si quedo desviado.

Escalar a 'critico' con eventos reales no es perfectamente determinista (mismo
motivo que demo_exfil.py/caso_conexion_red.py: el agente sondea con polling, no con
notificaciones nativas del SO) -- por eso cada pasada monitorea en vivo y corta al
observar 'critico' (o al agotar --max-ciclos/--timeout), en vez de asumir un numero
fijo de ciclos.

**Limitacion real confirmada en vivo (docs/general/sesiones_29.md,
sesiones_34.md), no teorica**: en esta calibracion, el nivel 'alto' NO
aparece como una lectura de score estable -- una vez que la transicion de
pais dispara la señal de anomalia, el score salta de 'medio' directo a
'critico' en un unico evento (confirmado en 5 corridas reales distintas: 3
en sesion 29, 2 en sesion 34). Sesion 32 encontro que demo_exfil.py SI logra
sostener 'alto' con el mismo mecanismo base (burst completo + activacion de
pais demorada, vpn_desde_ciclo=4) contra uid=demo-pfi; sesion 34 porto ese
mismo cambio a este script (ver comentario en `correr_pasada`) y lo corrio 2
veces en vivo contra uid=catalogo-acciones-demo -- no se reprodujo, mismo
salto directo a 'critico' ambas veces. La diferencia real entre por que
funciona para un uid y no para el otro no quedo resuelta (candidato no
descartado en sesion 34: un segundo agente real corriendo en paralelo sobre
la misma carpeta vigilada). Por eso, de las 6 acciones del catalogo, las 2
mapeadas a 'alto' (terminar_procesos pasada 1, terminar_y_denegar pasada 2)
normalmente NO se observan en una corrida real de este script -- se
demuestran ya, de forma confiable, en la Escena 2 (demo_exfil.py) via el
mecanismo dedicado de "cortar la grabacion en el instante exacto" (hilo
`_vigilar_nivel_alto`). Este script demuestra con fiabilidad
'alertar'/'notificar_admin'/'suspender_proceso' (bajo/medio) y 'denegar_carpeta'
(critico) -- 4/6 en la practica, no 6/6.

Uso tipico (dos terminales, ademas de esta):

    # Terminal 1: agente real, UNA sola vez para las 2 pasadas.
    python -m agent.main --uid catalogo-acciones-demo --watch-dir C:/PFI_DEMO/confidencial --dry-run-enforcement --hora-simulada 11 --allow-admin-key

    # Terminal 2: este script (reconfigura /config/acciones, resetea el uid,
    # escala con eventos reales, repite para la 2da pasada)
    python scripts/catalogo_acciones.py

    python scripts/catalogo_acciones.py --no-notify   # sin mandar emails reales
"""
from __future__ import annotations

import argparse
import os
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
    DEFAULT_WATCH_DIR,
    ISLOCALIP_OVERRIDE_FILE,
)

import requests  # noqa: E402

import demo_exfil  # noqa: E402
import demo_narracion  # noqa: E402

UID_CATALOGO = "catalogo-acciones-demo"
NIVEL_ORDEN = {"bajo": 0, "medio": 1, "alto": 2, "critico": 3}

# Copiado de api/app/scoring/config_store.ACCIONES_VALIDAS -- no se importa ese
# modulo directamente para no arrastrar app.scoring.artifacts (carga TensorFlow)
# en un script que ahora es real-only (mismo motivo que demo_exfil.py/
# caso_conexion_red.py, que tampoco importan nada de la API). Mantener en sync
# a mano si config_store.ACCIONES_VALIDAS cambia.
ACCIONES_VALIDAS = (
    "alertar",
    "terminar_procesos",
    "denegar_carpeta",
    "terminar_y_denegar",
    "suspender_proceso",
    "notificar_admin",
)

# 2 pasadas cubren las 6 acciones validas sin repetir en el mismo nivel.
PASADAS = (
    {"bajo": "alertar", "medio": "suspender_proceso", "alto": "terminar_procesos", "critico": "denegar_carpeta"},
    {"bajo": "alertar", "medio": "notificar_admin", "alto": "terminar_y_denegar", "critico": "denegar_carpeta"},
)

HORA_SIMULADA_DEFAULT = 11
PAUSA_DEFAULT_SEG = 1.2  # misma calibracion confirmada en demo_exfil.py (ver hoja_comandos_demo_grabada.md)
VPN_PAIS_DEFAULT = "RU"
VPN_DESDE_CICLO_DEFAULT = 4  # ciclos 1-3 sin VPN: baseline de pais local + tiempo para que 'medio' estabilice su accion_id real antes de la transicion
MAX_CICLOS_DEFAULT = 20  # tope de seguridad por pasada, no un objetivo fijo
TIMEOUT_SEG_DEFAULT = 180.0


def _api_key(admin: bool = False) -> str | None:
    if admin:
        return os.getenv("SCORING_ADMIN_KEY")
    return os.getenv("SCORING_API_KEY") or os.getenv("SCORING_ADMIN_KEY")


def resetear_uid(api_url: str, uid: str, admin_key: str) -> None:
    resp = requests.post(f"{api_url}/usuarios/{uid}/reset", headers={"X-API-Key": admin_key}, timeout=10)
    resp.raise_for_status()


def consultar_score(api_url: str, uid: str) -> dict | None:
    resp = requests.get(f"{api_url}/usuarios/{uid}/score", headers={"X-API-Key": _api_key()}, timeout=10)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


def limpiar_overrides_vpn() -> None:
    for override_file in (COUNTRY_OVERRIDE_FILE, ISLOCALIP_OVERRIDE_FILE):
        override_file.unlink(missing_ok=True)


def activar_vpn(pais: str) -> None:
    COUNTRY_OVERRIDE_FILE.write_text(pais, encoding="utf-8")
    ISLOCALIP_OVERRIDE_FILE.write_text("false", encoding="utf-8")


def correr_pasada(
    api_url: str, uid: str, carpeta: Path, mapeo: dict[str, str], *,
    n_pasada: int, paso: int, admin_key: str,
    pausa: float, vpn_pais: str, vpn_desde_ciclo: int, max_ciclos: float, timeout: float,
    run: "demo_narracion.AuditoriaEscena",
) -> dict[str, str]:
    demo_narracion.banner_escena(
        4, paso,
        f"pasada {n_pasada}/2 - reconfigurando /config/acciones -> "
        + " ".join(f"{n}={mapeo[n]}" for n in NIVEL_ORDEN),
    )
    resp = requests.put(f"{api_url}/config/acciones", json=mapeo, headers={"X-API-Key": admin_key}, timeout=10)
    resp.raise_for_status()

    resetear_uid(api_url, uid, admin_key)
    demo_narracion.verificar_reset_uid(run, api_url, uid, admin_key, hecho=True, etiqueta=f"pasada {n_pasada}")
    limpiar_overrides_vpn()

    # El pais simulado se activa DESPUES de --vpn-desde-ciclo ciclos, no antes
    # del primero: la señal de anomalia real es la TRANSICION de pais
    # (country_changed=1 en features.py, solo se marca si hubo un evento previo
    # con otro pais -- guardado explicitamente para el primer evento tras un
    # reset). Si se activa la VPN antes de que exista un evento con el pais
    # configurado, toda la pasada queda "RU" desde el evento 1 y esa transicion
    # nunca se observa -- confirmado en vivo: el score quedaba estancado en
    # 'medio' (~55-65) durante 20 ciclos con VPN activa desde el ciclo 1, pese
    # a isLocalIP=False, hasta que se corrigio este orden.
    #
    # El sondeo corre en un hilo aparte, no una vez por ciclo: una vez activa
    # la VPN, la escalada real puede saltar de 'medio' a 'critico' DENTRO de
    # un mismo ciclo (confirmado en vivo: cy1=medio, cy2=critico, 'alto' nunca
    # aparecio en un sondeo post-ciclo porque el ciclo entero -- create+write+
    # rename+delete+proceso -- ya habia superado ese nivel para cuando se leyo
    # el score). Sondear cada ~0.4s en paralelo captura la ventana de 'alto'
    # aunque sea transitoria.
    accion_por_nivel: dict[str, str] = {}
    nivel_anterior: str | None = None
    critico_alcanzado = threading.Event()
    detener_sondeo = threading.Event()

    def _sondear() -> None:
        nonlocal nivel_anterior
        while not detener_sondeo.is_set():
            score = consultar_score(api_url, uid)
            if score:
                nivel = score.get("nivel_sugerido")
                accion = score.get("accion_id")
                if nivel and accion:
                    # Se sobreescribe con el ultimo valor visto por nivel (no el
                    # primero): mientras state.total_events es bajo la API puede
                    # forzar accion_id="alertar" para eventos no-archivo aunque
                    # el mapeo configurado sea otro (hybrid_service.py, regla de
                    # "usuario nuevo", ver docs/general/sesiones_28.md #7).
                    accion_por_nivel[nivel] = accion
                if nivel != nivel_anterior:
                    print(f"  nivel={nivel} score={score.get('risk_score_hibrido')} accion={accion}", flush=True)
                    if accion:
                        demo_narracion.banner_escena(4, paso, f"AHORA DEMOSTRANDO: {nivel} -> {accion}")
                    demo_narracion.registrar_transicion(
                        run, nivel, score.get("risk_score_hibrido"), accion, sub_secuencia=f"pasada {n_pasada}"
                    )
                    nivel_anterior = nivel
                if nivel == "critico":
                    critico_alcanzado.set()
            detener_sondeo.wait(0.4)

    hilo_sondeo = threading.Thread(target=_sondear, daemon=True)
    hilo_sondeo.start()

    inicio = time.monotonic()
    indice = 0
    try:
        while True:
            if critico_alcanzado.is_set():
                print("  >> nivel 'critico' alcanzado, cerrando esta pasada.", flush=True)
                break
            indice += 1
            if indice > max_ciclos:
                print(f"  >> tope de --max-ciclos ({max_ciclos}) alcanzado en esta pasada.", flush=True)
                break
            if time.monotonic() - inicio > timeout:
                print(f"  >> --timeout ({timeout:.0f}s) alcanzado en esta pasada.", flush=True)
                break

            if indice == vpn_desde_ciclo:
                activar_vpn(vpn_pais)
                print(f"  >> saliendo por VPN ({vpn_pais}) desde el ciclo {vpn_desde_ciclo}", flush=True)
            # Antes (sesion 29) el ciclo de la transicion escribia un solo
            # file_created liviano en vez del burst completo, bajo la
            # hipotesis de que combinar VPN + burst completo componia
            # demasiadas señales juntas. Sesion 32 encontro, contra
            # demo_exfil.py/uid demo-pfi, que la variable que importaba ahi
            # era DEMORAR la activacion del pais, no aligerar el ciclo de
            # transicion -- con la activacion demorada, demo_exfil.py
            # sostiene 'alto' incluso con el burst completo en el mismo
            # ciclo que activa el pais. Sesion 34 porto ese cambio aqui
            # (burst completo tambien en este ciclo) y lo probo 2 veces en
            # vivo contra uid=catalogo-acciones-demo: NO se reprodujo --
            # ambas corridas saltaron de 'medio' (~40-48) directo a
            # 'critico' (~97-98) en este mismo ciclo, igual que con el
            # ciclo liviano original. La causa de por que el mismo mecanismo
            # funciona para demo-pfi y no para catalogo-acciones-demo quedo
            # sin resolver (ver docs/general/sesiones_34.md) -- candidato no
            # descartado: en las 2 corridas de sesion 34 habia un segundo
            # agente real (uid=demo-pfi) corriendo en paralelo sobre la
            # MISMA carpeta vigilada, algo que sesion 32 no tenia. Se deja
            # el burst completo igual (mecanismo mas simple, unifica con
            # demo_exfil.py, y no empeoro el resultado) pero 'alto' sigue
            # sin observarse de forma confiable en este script.
            try:
                demo_exfil.ciclo_exfiltracion(carpeta, indice, pausa)
            except PermissionError:
                print(f"  >> ACCESO DENEGADO sobre {carpeta}: queda una denegacion de una "
                      "corrida anterior sin revertir. Correr 'python -m agent.main --revert' "
                      "y repetir la pasada. Cerrando esta pasada.", flush=True)
                break
    finally:
        detener_sondeo.set()
        hilo_sondeo.join(timeout=5)

    limpiar_overrides_vpn()
    return accion_por_nivel


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Recorre el catalogo completo de 6 acciones de enforcement (agente real).")
    p.add_argument("--uid", default=UID_CATALOGO, help="uid de la escena (default: %(default)s)")
    p.add_argument("--carpeta", type=Path, default=DEFAULT_WATCH_DIR, help="carpeta vigilada (default: %(default)s)")
    p.add_argument("--hora-simulada", type=int, default=HORA_SIMULADA_DEFAULT,
                   help="hora local argentina sugerida para el agente (default: %(default)s)")
    p.add_argument("--pausa", type=float, default=PAUSA_DEFAULT_SEG,
                   help="segundos entre operaciones del ciclo de exfiltracion (default: %(default)s)")
    p.add_argument("--vpn-pais", default=VPN_PAIS_DEFAULT,
                   help="codigo de pais simulado para escalar a alto/critico (default: %(default)s)")
    p.add_argument("--vpn-desde-ciclo", type=int, default=VPN_DESDE_CICLO_DEFAULT,
                   help="ciclo en el que se activa el pais simulado; >=2 para que haya un evento "
                        "previo con el pais local y la transicion sea detectable (default: %(default)s)")
    p.add_argument("--max-ciclos", type=int, default=MAX_CICLOS_DEFAULT,
                   help="tope de seguridad de ciclos por pasada, no un objetivo fijo (default: %(default)s)")
    p.add_argument("--timeout", type=float, default=TIMEOUT_SEG_DEFAULT,
                   help="segundos maximos de escalada por pasada (default: %(default)s)")
    p.add_argument("--api-url", default=DEFAULT_API_URL, help="default: %(default)s")
    p.add_argument("--no-notify", action="store_true",
                   help="modo de ensayo adicional: desactiva los 4 niveles de notif_niveles durante "
                        "esta corrida (PUT /config/notificaciones) para no mandar emails reales, y "
                        "los restaura al terminar. Sin esta flag el comportamiento no cambia.")
    demo_narracion.agregar_flags_navegador(p)
    demo_narracion.agregar_flag_reporte(p)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    demo_narracion.banner_escena(4, 1, f"preflight - catalogo de 6 acciones (agente real) - uid={args.uid}")
    demo_narracion.abrir_dashboard(f"{args.dashboard_url}/usuarios/{args.uid}",
                                    no_abrir=not args.abrir_navegador)

    admin_key = _api_key(admin=True)
    if not admin_key:
        print("ERROR: SCORING_ADMIN_KEY no esta en el entorno. Esta escena reconfigura "
              "/config/acciones en vivo (admin-gated): no hay modo degradado posible.",
              file=sys.stderr)
        return 1

    args.carpeta.mkdir(parents=True, exist_ok=True)
    limpiar_overrides_vpn()

    mapeo_original = requests.get(f"{args.api_url}/config/acciones",
                                   headers={"X-API-Key": admin_key}, timeout=10).json()
    notif_original = requests.get(f"{args.api_url}/config/notificaciones",
                                   headers={"X-API-Key": admin_key}, timeout=10).json()
    niveles_que_notifican = [n for n, on in notif_original.get("notif_niveles", {}).items() if on]
    if args.no_notify:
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
              f"al pasar por nivel {niveles_que_notifican} (notif_niveles=True en esos "
              "niveles, y esta escena escala a proposito hasta 'critico'). Usa --no-notify "
              "para ensayar sin mandar emails reales.", flush=True)
    else:
        print("  notif_niveles: ningun nivel en True. Esta corrida no deberia disparar "
              "ningun email real.", flush=True)

    comando_agente = (
        f"python -m agent.main --uid {args.uid} --watch-dir {args.carpeta} "
        f"--hora-simulada {args.hora_simulada} --dry-run-enforcement --allow-admin-key"
    )
    print()
    print("  Arrancar ahora el agente real en otra terminal (UNA sola vez para las 2 pasadas):")
    print(f"    {comando_agente}")
    print("  (--dry-run-enforcement es OBLIGATORIO: un denegar_carpeta real en la pasada 1")
    print("   bloquearia la carpeta vigilada para la pasada 2)")
    input("  Presionar Enter cuando el agente ya este corriendo y sondeando...")

    # Preflight: si una corrida anterior (real, sin --dry-run-enforcement, o
    # revertida a mano de forma incompleta) dejo la carpeta denegada, fallar
    # rapido aca en vez de recien en medio de la pasada 1 (PermissionError
    # crudo en demo_exfil.ciclo_exfiltracion). Mismo probe funcional que
    # demo_narracion.verificar_acl_carpeta / Enforcer._deny_vigente.
    try:
        with os.scandir(args.carpeta) as entries:
            next(entries, None)
    except PermissionError:
        print(f"\nERROR: {args.carpeta} ya esta denegada (queda una restriccion DENY de una "
              "corrida anterior sin revertir). Correr 'python -m agent.main --revert' y "
              "volver a intentar.", file=sys.stderr)
        return 1

    run = demo_narracion.iniciar_auditoria(
        4, "catalogo completo de 6 acciones", uid=args.uid, api_url=args.api_url, comando_agente=comando_agente
    )
    run.no_notify = args.no_notify
    run.notif_original = notif_original

    vistas: dict[str, str] = {}
    try:
        for i, mapeo in enumerate(PASADAS, start=1):
            resultado = correr_pasada(
                args.api_url, args.uid, args.carpeta, mapeo,
                n_pasada=i, paso=i + 1, admin_key=admin_key,
                pausa=args.pausa, vpn_pais=args.vpn_pais, vpn_desde_ciclo=args.vpn_desde_ciclo,
                max_ciclos=args.max_ciclos, timeout=args.timeout, run=run,
            )
            for nivel, accion in resultado.items():
                if accion not in vistas:
                    vistas[accion] = nivel
    finally:
        limpiar_overrides_vpn()
        requests.put(f"{args.api_url}/config/acciones", json=mapeo_original,
                     headers={"X-API-Key": admin_key}, timeout=10)
        requests.put(f"{args.api_url}/config/notificaciones", json=notif_original,
                     headers={"X-API-Key": admin_key}, timeout=10)
        demo_narracion.verificar_overrides_vpn(
            run, COUNTRY_OVERRIDE_FILE, ISLOCALIP_OVERRIDE_FILE, vpn_usado=True, revertir_por_diseno=False
        )
        demo_narracion.verificar_config_acciones_restaurado(run, args.api_url, admin_key, mapeo_original)
        demo_narracion.verificar_notif_restaurado(run, args.api_url, admin_key, notif_original)
        demo_narracion.verificar_acl_carpeta(run, args.carpeta)
        demo_narracion.reporte_auditoria(run, api_key=admin_key, guardar=args.guardar_reporte)

    demo_narracion.banner_escena(4, len(PASADAS) + 2, "resultado final del catalogo")
    print()
    print(f"{'accion_id':<20} {'nivel usado para llegar':<25}")
    print("-" * 50)
    for accion, nivel in vistas.items():
        print(f"{accion:<20} {nivel:<25}")

    faltantes = [a for a in ACCIONES_VALIDAS if a not in vistas]
    if faltantes:
        print(f"  AVISO: no se disparo(n) {faltantes}. Revisar --max-ciclos/--timeout o el mapeo de PASADAS.")
        return 1
    print(f"  Catalogo completo demostrado: {len(vistas)}/{len(ACCIONES_VALIDAS)} acciones.")
    print("  Mapeo nivel->accion_id y notif_niveles restaurados al original.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

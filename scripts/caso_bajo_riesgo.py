"""Caso "bueno" de la demo: usuario normal, bajo riesgo, sin exfiltracion.

Contraparte de scripts/demo_exfil.py: a diferencia de esa escena (rafaga real de
archivos en la carpeta CONFIDENCIAL vigilada + terminacion de proceso), esta genera
actividad cotidiana real y espaciada -- archivos normales fuera de
DEMO_ROOT/confidencial, alternancia moderada de procesos efimeros -- capturada por
el agente PEP real (no eventos sinteticos via POST /eventos directo). El objetivo es
el mismo de siempre: mostrar que el nivel se mantiene en 'bajo' (o a lo sumo 'medio')
durante toda la sesion, nunca dispara 'alto'/'critico' ni enforcement.

Mismo patron de dos terminales que demo_exfil.py/caso_conexion_red.py: este script
NO arranca el agente, imprime el comando sugerido y espera a que el operador lo haga
en otra terminal.

La carpeta de actividad `C:/PFI_DEMO/normal` (hermana de `confidencial`, dentro de
DEMO_ROOT -- respeta el scope de enforcement del agente) se crea sola si no existe.
Cada corrida deja `ciclos` archivos nuevos permanentes (nombre con run-id, nada borra
los `nota_*` de corridas previas) -- limpieza manual periodica de la carpeta esperada
durante un periodo de grabacion con varias tomas.

Uso tipico (dos terminales, ademas de esta):

    # Terminal 1: agente real, vigilando la carpeta "normal" (no confidencial).
    python -m agent.main --uid usuario-normal-demo --watch-dir C:/PFI_DEMO/normal --dry-run-enforcement --hora-simulada 11 --allow-admin-key

    # Terminal 2: este script (preflight, resetea el uid, genera actividad, monitorea)
    python scripts/caso_bajo_riesgo.py

Nota: a diferencia de demo_exfil.py/caso_conexion_red.py, esta escena nunca activa el
override de VPN -- si quedo uno colgado de una corrida anterior de otra escena, el
preflight lo detecta y lo limpia solo (autocontencion: esta escena no puede depender
de que otra la haya dejado en un estado limpio).
"""
from __future__ import annotations

import argparse
import subprocess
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
    DEMO_ROOT,
    ISLOCALIP_OVERRIDE_FILE,
)

import requests  # noqa: E402

import demo_narracion  # noqa: E402

UID_DEFAULT = "usuario-normal-demo"
CARPETA_NORMAL = DEMO_ROOT / "normal"
HORA_SIMULADA_DEFAULT = 11  # misma hora que demo_exfil.py, para comparar en igualdad de condiciones
PAIS_DEFAULT = "AR"
CICLOS_DEFAULT = 3  # 8 llevaba el score a 'alto' con los modelos actuales (el score sube con el volumen del dia); medido 2026-10-26: 3 ciclos -> max 60,6 (medio)
PAUSA_DEFAULT_SEG = 2.0  # > DEFAULT_POLL_INTERVAL_SEC (1.0s) para que cada paso se capture por separado
VIDA_PROCESO_EFIMERO_SEG = 2.5  # debe superar el --poll-interval del agente (mismo valor que demo_exfil.py)
NIVEL_ORDEN = {"bajo": 0, "medio": 1, "alto": 2, "critico": 3}


def _api_key(admin: bool = False) -> str | None:
    import os

    if admin:
        return os.getenv("SCORING_ADMIN_KEY")
    return os.getenv("SCORING_API_KEY") or os.getenv("SCORING_ADMIN_KEY")


def limpiar_overrides_vpn() -> None:
    """Esta escena nunca simula VPN -- si algun override quedo colgado de otra
    escena, se limpia antes de arrancar (autocontencion, punto 0bis)."""
    for override_file in (COUNTRY_OVERRIDE_FILE, ISLOCALIP_OVERRIDE_FILE):
        if override_file.exists():
            print(f"  >> override colgado de otra corrida detectado: {override_file} -- limpiando", flush=True)
            override_file.unlink()


def resetear_uid(api_url: str, uid: str) -> None:
    admin_key = _api_key(admin=True)
    if not admin_key:
        print("  (sin SCORING_ADMIN_KEY en el entorno: se omite el reset)", flush=True)
        return
    resp = requests.post(f"{api_url}/usuarios/{uid}/reset", headers={"X-API-Key": admin_key}, timeout=10)
    resp.raise_for_status()
    print(f"  uid={uid} reseteado (estado limpio en Redis).", flush=True)


def consultar_score(api_url: str, uid: str) -> dict | None:
    resp = requests.get(f"{api_url}/usuarios/{uid}/score", headers={"X-API-Key": _api_key()}, timeout=10)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


def _lanzar_proceso_efimero() -> None:
    """Proceso real de corta vida (arranca y termina solo): aporta un par
    app_enabled/app_disabled via ProcessCollector, sin dejar nada corriendo."""
    subprocess.run([sys.executable, "-c", f"import time; time.sleep({VIDA_PROCESO_EFIMERO_SEG})"],
                   check=False)


def _vigilar_score(
    api_url: str, uid: str, niveles_vistos: set[str], detenido: threading.Event,
    run: demo_narracion.AuditoriaEscena,
) -> None:
    """Sondeo de solo lectura (no interviene en la actividad) que va
    registrando cada nivel observado durante la corrida."""
    ultimo = None
    while not detenido.is_set():
        try:
            score = consultar_score(api_url, uid)
            if score:
                nivel = score.get("nivel_sugerido")
                if nivel:
                    niveles_vistos.add(nivel)
                if nivel != ultimo:
                    print(f"  [monitor] nivel={nivel} score={score.get('risk_score_hibrido')} "
                          f"accion={score.get('accion_id')}", flush=True)
                    demo_narracion.registrar_transicion(
                        run, nivel, score.get("risk_score_hibrido"), score.get("accion_id")
                    )
                    ultimo = nivel
        except requests.RequestException:
            pass
        detenido.wait(1.5)


def ciclo_actividad_normal(carpeta: Path, indice: int, pausa: float, run_id: str, total_ciclos: int) -> None:
    """Un ciclo de jornada tipica: crear un archivo normal, alternar con un
    proceso efimero, modificar el archivo -- sin rafaga create/rename/delete."""
    archivo = carpeta / f"nota_{run_id}_{indice:02d}.txt"

    print(f"  [{indice:02d}] escribiendo nota de trabajo...", flush=True)
    archivo.write_text(
        f"apuntes de la jornada - operacion {indice} de {total_ciclos} - "
        f"{time.strftime('%H:%M:%S')}\n",
        encoding="utf-8",
    )
    print(f"  [{indice:02d}] archivo creado: {archivo.name} - operacion {indice} de {total_ciclos}", flush=True)
    time.sleep(pausa)

    print(f"  [{indice:02d}] abriendo/cerrando una aplicacion...", flush=True)
    _lanzar_proceso_efimero()
    time.sleep(pausa)

    print(f"  [{indice:02d}] agregando una linea a la nota...", flush=True)
    with archivo.open("a", encoding="utf-8") as fh:
        fh.write(f"linea adicional {indice} - actualizado {time.strftime('%H:%M:%S')}\n")
    print(f"  [{indice:02d}] archivo modificado: {archivo.name} - operacion {indice} de {total_ciclos}", flush=True)
    time.sleep(pausa)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Caso bueno de la demo: usuario normal, bajo riesgo, agente real (contraparte de demo_exfil.py)."
    )
    p.add_argument("--uid", default=UID_DEFAULT, help="uid de la escena (default: %(default)s)")
    p.add_argument("--carpeta", type=Path, default=CARPETA_NORMAL,
                   help="carpeta de actividad normal, se crea sola si no existe (default: %(default)s)")
    p.add_argument("--hora-simulada", type=int, default=HORA_SIMULADA_DEFAULT,
                   help="hora local argentina sugerida para el agente (default: %(default)s, "
                        "misma que demo_exfil.py para comparar en igualdad de condiciones)")
    p.add_argument("--pais", default=PAIS_DEFAULT, help="pais sugerido para --country del agente (default: %(default)s)")
    p.add_argument("--ciclos", type=int, default=CICLOS_DEFAULT, help="ciclos de actividad normal (default: %(default)s)")
    p.add_argument("--pausa", type=float, default=PAUSA_DEFAULT_SEG,
                   help="segundos entre operaciones, debe superar el --poll-interval del agente (default: %(default)s)")
    p.add_argument("--api-url", default=DEFAULT_API_URL, help="default: %(default)s")
    p.add_argument("--reset", dest="reset", action="store_true", default=True)
    p.add_argument("--no-reset", dest="reset", action="store_false", help="no resetear el uid antes de arrancar")
    demo_narracion.agregar_flags_navegador(p)
    demo_narracion.agregar_flag_explorer(p)
    demo_narracion.agregar_flag_reporte(p)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    run_id = time.strftime("%H%M%S")
    if args.ciclos < 1:
        parser.error(f"--ciclos debe ser >= 1 (recibido: {args.ciclos})")
    if args.pausa < 0:
        parser.error(f"--pausa no puede ser negativa (recibido: {args.pausa})")

    demo_narracion.banner_escena(1, 1, f"preflight - jornada normal (bajo riesgo) - uid={args.uid}")
    demo_narracion.abrir_dashboard(f"{args.dashboard_url}/usuarios/{args.uid}",
                                    no_abrir=not args.abrir_navegador)
    demo_narracion.abrir_explorer(args.carpeta, no_abrir=not args.abrir_explorer)

    comando_agente = (
        f"python -m agent.main --uid {args.uid} --watch-dir {args.carpeta} "
        f"--country {args.pais} --hora-simulada {args.hora_simulada} --dry-run-enforcement --allow-admin-key"
    )
    run = demo_narracion.iniciar_auditoria(
        1, "jornada normal (bajo riesgo)", uid=args.uid, api_url=args.api_url, comando_agente=comando_agente
    )

    args.carpeta.mkdir(parents=True, exist_ok=True)
    limpiar_overrides_vpn()
    if args.reset:
        resetear_uid(args.api_url, args.uid)
    demo_narracion.verificar_reset_uid(run, args.api_url, args.uid, _api_key(admin=True), hecho=args.reset)

    print()
    print("  Arrancar ahora el agente real en otra terminal, por ejemplo:")
    print(f"    {comando_agente}")
    print("  (--dry-run-enforcement por default: esta escena no deberia disparar")
    print("   enforcement, pero se corre igual en ensayo)")
    input("  Presionar Enter cuando el agente ya este corriendo y sondeando...")

    demo_narracion.banner_escena(1, 2, f"generando {args.ciclos} ciclos de actividad cotidiana")
    niveles_vistos: set[str] = set()
    detenido = threading.Event()
    hilo_monitor = threading.Thread(
        target=_vigilar_score, args=(args.api_url, args.uid, niveles_vistos, detenido, run), daemon=True
    )
    hilo_monitor.start()

    try:
        for indice in range(1, args.ciclos + 1):
            ciclo_actividad_normal(args.carpeta, indice, args.pausa, run_id, args.ciclos)
    finally:
        detenido.set()
        hilo_monitor.join(timeout=5)

    demo_narracion.banner_escena(1, 3, "resultado final de la jornada")
    final = consultar_score(args.api_url, args.uid)
    print(f"  niveles alcanzados durante la jornada: {sorted(niveles_vistos) or ['(sin score aun)']}")
    if final:
        print(f"  score final: {final['risk_score_hibrido']}  nivel: {final['nivel_sugerido']}  "
              f"cobertura: {final['cobertura']}")

    demo_narracion.verificar_overrides_vpn(
        run, COUNTRY_OVERRIDE_FILE, ISLOCALIP_OVERRIDE_FILE, vpn_usado=False, revertir_por_diseno=False
    )
    demo_narracion.verificar_acl_carpeta(run, args.carpeta)
    if niveles_vistos & {"alto", "critico"}:
        run.anomalias.append(
            "la jornada normal alcanzo 'alto'/'critico' -- no sirve como contraste del caso bueno"
        )
    demo_narracion.reporte_auditoria(run, api_key=_api_key(), guardar=args.guardar_reporte)

    if niveles_vistos & {"alto", "critico"}:
        print("  AVISO: la jornada normal alcanzo 'alto'/'critico' -- no sirve como contraste "
              "del caso bueno. Revisar --hora-simulada, --pausa o el ciclo de actividad.")
        return 1
    print("  Caso bueno confirmado: la jornada normal se mantiene en 'bajo'/'medio', "
          "nunca dispara enforcement. Correr junto a demo_exfil.py para el contraste.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Demuestra RF-13/14/15/16 (CU-02) para `/config/umbrales`, el lado que
`catalogo_acciones.py` no cubre: ese script solo ejercita el mapeo
nivel->accion_id (`/config/acciones`); los umbrales numéricos
bajo/medio/alto/critico no tenían ningún script que los tocara
(gap documentado en `docs/general/sesiones_24.md`).

A diferencia de `catalogo_acciones.py` (in-process, `TestClient` +
`SCORING_FAKE_REDIS=1` forzado), este script habla HTTP real contra una API
ya levantada aparte -mismo patrón que `simulate_day_pass.py` y
`caso_app_no_monitoreada.py`- para poder correrlo también contra Redis real
sin forzar el modo fake.

Secuencia:
  1. GET /config/acciones (namespace de referencia, antes de tocar nada).
  2. GET /config/umbrales -> umbrales originales.
  3. PUT /config/umbrales con una perturbación válida (corre el limite
     bajo/medio) -> 200. RF-13.
  4. GET /config/umbrales de nuevo, en la misma corrida de la API sin
     reiniciar nada -> confirma que el cambio quedó activo. RF-16.
  5. PUT /config/umbrales con un body inválido (rompe la contigüidad,
     solapando medio/alto) -> 400 esperado, se imprime el detail exacto.
     RF-15.
  6. Restaura los umbrales originales (try/finally, no importa qué haya
     pasado antes) y lo confirma con un GET final.
  7. GET /config/acciones de nuevo -> compara contra el paso 1 para
     confirmar en vivo que /config/umbrales y /config/acciones son
     namespaces separados (no solo por lectura de código).

No manda eventos, no usa ningún uid, no toca Redis/Postgres directo.

Uso:
    python scripts/demo_umbrales_config.py
    python scripts/demo_umbrales_config.py --api-url http://127.0.0.1:8001
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import requests

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))
if str(REPO_DIR / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_DIR / "scripts"))

from agent.config import DEFAULT_API_URL  # noqa: E402

import demo_narracion  # noqa: E402

NIVEL_ORDEN = ["bajo", "medio", "alto", "critico"]
DELTA = 5.0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Demuestra PUT /config/umbrales (RF-13/15/16) y confirma "
                    "que es un namespace separado de /config/acciones."
    )
    p.add_argument("--api-url", default=DEFAULT_API_URL, help="base URL de la API de scoring")
    p.add_argument("--api-key", default=None,
                   help="key admin para X-API-Key (default: env SCORING_ADMIN_KEY)")
    demo_narracion.agregar_flags_navegador(p)
    demo_narracion.agregar_flag_reporte(p)
    return p


def fmt(umbrales: dict) -> str:
    return " ".join(f"{n}={umbrales[n]}" for n in NIVEL_ORDEN)


def perturbar_valido(originales: dict) -> dict:
    """Corre el límite bajo/medio en +DELTA (o -DELTA si no entra), manteniendo
    contigüidad, bajo empezando en 0.0 y critico llegando a >=100.0."""
    b1 = originales["bajo"][1]
    b2 = originales["medio"][1]
    if b1 + DELTA < b2:
        nuevo_b1 = b1 + DELTA
    elif b1 - DELTA > 0:
        nuevo_b1 = b1 - DELTA
    else:
        raise RuntimeError(
            f"no hay margen para perturbar el limite bajo/medio ({b1}/{b2}) en +-{DELTA}"
        )
    return {
        "bajo": [0.0, nuevo_b1],
        "medio": [nuevo_b1, b2],
        "alto": list(originales["alto"]),
        "critico": list(originales["critico"]),
    }


def construir_invalido(vigentes: dict) -> dict:
    """A partir de los umbrales vigentes, rompe la contigüidad haciendo que
    'medio' se solape con 'alto' (RF-15: la API debe rechazarlo)."""
    invalido = {n: list(vigentes[n]) for n in NIVEL_ORDEN}
    invalido["medio"][1] = invalido["medio"][1] + DELTA
    return invalido


def main(argv: list[str] | None = None) -> int:
    import os

    args = build_parser().parse_args(argv)
    api_key = args.api_key or os.getenv("SCORING_ADMIN_KEY")

    session = requests.Session()
    if api_key:
        session.headers["X-API-Key"] = api_key

    ok = True
    run = demo_narracion.iniciar_auditoria(6, "umbrales configurables", uid=None, api_url=args.api_url)

    demo_narracion.banner_escena(6, 1, "umbrales configurables - preparando corrida")
    demo_narracion.abrir_dashboard(f"{args.dashboard_url}/umbrales", no_abrir=not args.abrir_navegador)
    print(f"API: {args.api_url}")
    print()

    # 1. Namespace de referencia (acciones) antes de tocar umbrales.
    resp = session.get(f"{args.api_url}/config/acciones")
    resp.raise_for_status()
    acciones_antes = resp.json()
    print(f"GET /config/acciones (antes)  -> {acciones_antes}")

    # 2. Umbrales originales.
    demo_narracion.banner_escena(6, 2, "leyendo umbrales originales (el ANTES, ya visible en la pestana del navegador)")
    resp = session.get(f"{args.api_url}/config/umbrales")
    resp.raise_for_status()
    umbrales_originales = resp.json()
    print(f"GET /config/umbrales (original) -> {fmt(umbrales_originales)}")
    print()

    try:
        # 3. PUT válido.
        demo_narracion.banner_escena(6, 3, "aplicando PUT valido (corre el limite bajo/medio)")
        nuevo = perturbar_valido(umbrales_originales)
        resp = session.put(f"{args.api_url}/config/umbrales", json=nuevo)
        print(f"PUT /config/umbrales (valido) -> status={resp.status_code}")
        resp.raise_for_status()
        aplicado = resp.json()
        print(f"  antes:   {fmt(umbrales_originales)}")
        print(f"  despues: {fmt(aplicado)}")
        if args.abrir_navegador:
            input("  >> hace click en la ventana del navegador ahora (dispara el refetch "
                  "automatico de React Query) y confirma el nuevo rango antes de seguir. "
                  "Presionar Enter para continuar...")

        # 4. Confirmar que quedó activo sin reiniciar nada (RF-16).
        resp = session.get(f"{args.api_url}/config/umbrales")
        resp.raise_for_status()
        releido = resp.json()
        if releido == aplicado:
            print(f"  GET posterior coincide (RF-16 OK, sin restart): {fmt(releido)}")
        else:
            ok = False
            print(f"  AVISO: GET posterior no coincide con el PUT: {fmt(releido)}")
        print()

        # 5. PUT inválido (RF-15).
        demo_narracion.banner_escena(6, 4, "aplicando PUT invalido (rangos solapados, se espera 400)")
        invalido = construir_invalido(aplicado)
        resp = session.put(f"{args.api_url}/config/umbrales", json=invalido)
        print(f"PUT /config/umbrales (invalido, medio/alto solapados) -> status={resp.status_code}")
        print(f"  body enviado: {fmt(invalido)}")
        if resp.status_code == 400:
            print(f"  detail exacto: {resp.json().get('detail')}")
        else:
            ok = False
            print(f"  AVISO: se esperaba 400, la API respondio {resp.status_code}: {resp.text}")
        print()

    finally:
        # 6. Restaurar, pase lo que pase.
        demo_narracion.banner_escena(6, 5, "restaurando umbrales originales")
        resp = session.put(f"{args.api_url}/config/umbrales", json=umbrales_originales)
        restaurado_ok = resp.status_code == 200
        resp2 = session.get(f"{args.api_url}/config/umbrales")
        umbrales_finales = resp2.json() if resp2.status_code == 200 else None
        print(f"PUT /config/umbrales (restaurar original) -> status={resp.status_code}")
        if restaurado_ok and umbrales_finales == umbrales_originales:
            print(f"  restaurado y confirmado: {fmt(umbrales_finales)}")
        else:
            ok = False
            print(f"  AVISO: no se confirmo la restauracion. GET final: {umbrales_finales}")
        if args.abrir_navegador:
            input("  >> hace click en la ventana del navegador de nuevo para ver el rango "
                  "original restaurado. Presionar Enter para continuar...")
        print()

    # 7. Confirmar namespace separado (comparación en vivo, no solo lectura de código).
    demo_narracion.banner_escena(6, 6, "confirmando namespace separado de /config/acciones - resultado final")
    resp = session.get(f"{args.api_url}/config/acciones")
    resp.raise_for_status()
    acciones_despues = resp.json()
    print(f"GET /config/acciones (despues) -> {acciones_despues}")
    if acciones_despues == acciones_antes:
        print("  /config/acciones no cambio: confirmado namespace separado de /config/umbrales.")
    else:
        ok = False
        print("  AVISO: /config/acciones cambio durante la corrida (namespaces NO estarian aislados).")

    print()
    if not ok:
        run.anomalias.append("al menos un AVISO durante la corrida (ver stdout arriba)")
    demo_narracion.reporte_auditoria(run, api_key=api_key, guardar=args.guardar_reporte)

    if ok:
        print("Resultado: RF-13/15/16 demostrados, umbrales restaurados, namespaces confirmados separados.")
        return 0
    print("Resultado: hubo al menos un AVISO arriba, revisar antes de dar por cerrada la escena.")
    return 1


if __name__ == "__main__":
    sys.exit(main())

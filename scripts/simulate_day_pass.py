"""Simulador reutilizable de N días consecutivos de actividad para un uid,
contra la API de scoring (POST /eventos), con el campo `time` seteado a mano
por día.

Reemplaza el mecanismo "armado a mano" usado en
docs/general/prueba_historial_scores.md: en vez de escribir cada POST /eventos
suelto, este script arma la secuencia de eventos, la manda, y al final imprime
qué filas debería esperar ver en `historial_scores` según el mecanismo de
cierre de día ya auditado (comparación de fecha `!=` en
api/app/scoring/hybrid_service.py:109, sin reconstrucción de días
intermedios).

No maneja "saltos" (gaps) como flag propio: para reproducir un salto de N días
entre dos eventos (p.ej. día 1 -> día 1+5), se invoca el script dos veces con
--days 1 y --start-date distinto para el mismo --uid. El gap lo resuelve la
API igual que si fueran dos POST /eventos sueltos con fechas no consecutivas.

Uso:
    python scripts/simulate_day_pass.py --uid smoketest-x --start-date 2026-08-05 --days 4 --dry-run
    python scripts/simulate_day_pass.py --uid smoketest-x --start-date 2026-08-05 --days 1
    python scripts/simulate_day_pass.py --uid smoketest-x --start-date 2026-08-10 --days 1
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from agent.api_client import ScoringClient  # noqa: E402 (requiere el sys.path.insert de arriba)

logger = logging.getLogger("simulate_day_pass")


def build_events(uid: str, uid_type: str, event_type: str, start_date: str,
                  days: int, events_per_day: int, base_hour: int, start_id: int) -> list[dict]:
    start = datetime.strptime(start_date, "%Y-%m-%d")
    events: list[dict] = []
    event_id = start_id
    for day_offset in range(days):
        day = start + timedelta(days=day_offset)
        for i in range(events_per_day):
            hour = base_hour + i
            ts = day.replace(hour=hour % 24, minute=0, second=0)
            events.append({
                "id": event_id,
                "time": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "uid": uid,
                "uidType": uid_type,
                "type": event_type,
                "params": {"file": f"sim_{event_id}.txt"},
            })
            event_id += 1
    return events


def print_expected_summary(start_date: str, days: int) -> None:
    start = datetime.strptime(start_date, "%Y-%m-%d")
    logger.info("--- Resumen esperado en historial_scores (segun cierre por fecha != ) ---")
    if days == 1:
        logger.info(
            "Esta corrida es un solo dia (%s): no cierra ningun dia por si sola. "
            "Si el uid ya tenia un dia abierto en Redis con fecha distinta a %s, "
            "ese dia previo cerro ahora con el primer evento de esta corrida "
            "(no verificable desde aca sin consultar el estado previo).",
            start_date, start_date,
        )
        return
    closing_days = [(start + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days - 1)]
    open_day = (start + timedelta(days=days - 1)).strftime("%Y-%m-%d")
    logger.info(
        "Dias que deberian cerrar y generar fila (cada uno cierra al llegar el "
        "primer evento del dia siguiente, dentro de esta misma corrida): %s",
        ", ".join(closing_days),
    )
    logger.info(
        "Dia que queda abierto (ultimo de la corrida, sin fila todavia salvo que "
        "llegue despues un evento de otra fecha): %s", open_day,
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Manda N dias consecutivos de eventos para un uid via POST /eventos, "
                    "con el campo time seteado a mano por dia."
    )
    p.add_argument("--uid", required=True, help="uid a simular")
    p.add_argument("--start-date", required=True, help="YYYY-MM-DD, primer dia a simular")
    p.add_argument("--days", type=int, default=1, help="cantidad de dias consecutivos (default 1)")
    p.add_argument("--events-per-day", type=int, default=1, help="eventos por dia (default 1)")
    p.add_argument("--event-type", default="file_created", help="valor de 'type' del evento")
    p.add_argument("--uid-type", default="user", help="valor de 'uidType' del evento")
    p.add_argument("--base-hour", type=int, default=10,
                   help="hora UTC (0-23) del primer evento de cada dia; eventos "
                        "adicionales del mismo dia se espacian en horas siguientes")
    p.add_argument("--start-id", type=int, default=None,
                   help="id inicial para los eventos (default: derivado de time.time())")
    p.add_argument("--api-url", default="http://127.0.0.1:8001",
                   help="base URL de la API de scoring (127.0.0.1, no localhost -- Windows, ver CLAUDE.md)")
    p.add_argument("--api-key", default=os.getenv("SCORING_ADMIN_KEY"),
                   help="key admin para el header X-API-Key (default: env SCORING_ADMIN_KEY)")
    p.add_argument("--dry-run", action="store_true", help="arma y muestra los eventos, sin hacer POST")
    return p


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    args = build_parser().parse_args(argv)

    if args.days < 1:
        logger.error("--days debe ser >= 1")
        return 1
    if not (1 <= args.events_per_day <= 24):
        logger.error("--events-per-day debe estar entre 1 y 24 (se espacian en horas dentro del mismo dia)")
        return 1
    if not (0 <= args.base_hour <= 23):
        logger.error("--base-hour debe estar entre 0 y 23")
        return 1
    if args.base_hour + args.events_per_day - 1 > 23:
        logger.error(
            "--base-hour (%d) + --events-per-day (%d) se pasa de las 23:00 UTC del mismo dia",
            args.base_hour, args.events_per_day,
        )
        return 1

    start_id = args.start_id if args.start_id is not None else int(time.time())
    events = build_events(
        args.uid, args.uid_type, args.event_type, args.start_date,
        args.days, args.events_per_day, args.base_hour, start_id,
    )

    logger.info(
        "uid=%s start_date=%s days=%d events_per_day=%d total_eventos=%d api=%s dry_run=%s",
        args.uid, args.start_date, args.days, args.events_per_day, len(events),
        args.api_url, args.dry_run,
    )

    if args.dry_run:
        for event in events:
            logger.info("[dry-run] %s", event)
        print_expected_summary(args.start_date, args.days)
        return 0

    with ScoringClient(args.api_url, args.api_key) as client:
        try:
            for event in events:
                result = client.post_event(event)
                logger.info(
                    "%s %s -> score=%s nivel=%s cobertura=%s accion=%s",
                    event["time"], event["type"],
                    result.get("risk_score_hibrido"), result.get("nivel_sugerido"),
                    result.get("cobertura"), result.get("accion_id"),
                )
        except requests.RequestException as exc:
            logger.error("Fallo POST contra %s: %s", args.api_url, exc)
            return 1

    print_expected_summary(args.start_date, args.days)
    return 0


if __name__ == "__main__":
    sys.exit(main())

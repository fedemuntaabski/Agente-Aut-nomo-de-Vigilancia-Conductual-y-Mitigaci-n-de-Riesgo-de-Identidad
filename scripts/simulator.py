"""Simulador/replayer de eventos contra la API de scoring (POST /eventos).

Cliente HTTP externo: reproduce los historiales reales ya extraidos por
scripts/extract_user_events.py (reports/score_hibrido/regresion_fase7/{uid}.jsonl)
contra una API de scoring ya levantada. No importa modulos internos del motor
(redis_state, hybrid_service, history_store): habla con la API solo por HTTP.

Por defecto apunta a la API local (Redis de docker_config/docker-compose.yml).
Usar --target upstash de forma explicita para correr contra Upstash real, que
consume cuota del plan free.

Asume estado fresco por uid: el motor acumula estado (EWMA/decaimiento) en
Redis, asi que reproducir el mismo uid sobre estado ya poblado compone los
valores y el motor termina devolviendo 500. Antes de re-reproducir un uid,
resetear su estado. Opciones:
  - POST /usuarios/{uid}/reset (endpoint HTTP; borra la key scoring:{uid} en
    caliente sin tocar el historial en Postgres). Requiere tier admin si la API
    corre con auth (SCORING_ADMIN_KEY / --api-key).
  - o reiniciar la API con SCORING_FAKE_REDIS=1, o limpiar la key manualmente en
    el Redis local.

Auth: si la API corre con SCORING_ADMIN_KEY seteada, pasar la misma key via
--api-key o la env SCORING_ADMIN_KEY; se envia como header X-API-Key. Sin key
configurada en la API, no hace falta.

Uso:
    python scripts/simulator.py --uid sin-lstm --dry-run
    python scripts/simulator.py --uid sin-lstm --speed 5
    python scripts/simulator.py --uid <uid-real> --target upstash
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

REPO_DIR = Path(__file__).resolve().parent.parent
EVENTS_DIR = REPO_DIR / "reports" / "score_hibrido" / "regresion_fase7"
SECONDS_PER_DAY = 86400

# Perfiles documentados en Fase 7 (informe): atajos hacia los uids conocidos.
PRESETS = {
    "sin-lstm": "digital-harlequin-possum-procuratorfiscal",   # 24 eventos, sin cobertura LSTM
    "completa": "structural-teal-starfish-homeeconomist",       # cobertura completa
    "largo": "big-maroon-lynx-radiocontroller",                 # 5 años, historico largo
}

logger = logging.getLogger("simulator")


def resolve_uid(uid_arg: str) -> str:
    return PRESETS.get(uid_arg, uid_arg)


def parse_time(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def load_events(path: Path, max_events: int | None, max_date: str | None) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(
            f"No existe {path}. Genera el .jsonl con scripts/extract_user_events.py."
        )
    events: list[dict] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            event = json.loads(line)
            if max_date is not None and event["time"][:10] > max_date:
                continue
            events.append(event)
            if max_events is not None and len(events) >= max_events:
                break
    return events


def sleep_between(prev: dict | None, curr: dict, speed: float) -> None:
    """Respeta el delta real entre eventos escalado por `speed` (1 dia real = speed seg)."""
    if speed <= 0 or prev is None:
        return
    delta = (parse_time(curr["time"]) - parse_time(prev["time"])).total_seconds()
    if delta > 0:
        time.sleep(delta * speed / SECONDS_PER_DAY)


def post_event(session: requests.Session, api_url: str, event: dict) -> dict:
    resp = session.post(f"{api_url}/eventos", json=event, timeout=30)
    resp.raise_for_status()
    return resp.json()


def replay(events: list[dict], api_url: str, speed: float, dry_run: bool,
           session: requests.Session) -> int:
    prev: dict | None = None
    sent = 0
    for event in events:
        sleep_between(prev, event, speed)
        prev = event
        if dry_run:
            logger.info("[dry-run] %s %s uid=%s", event["time"], event["type"], event["uid"])
            continue
        result = post_event(session, api_url, event)
        logger.info(
            "%s %s -> score=%s nivel=%s cobertura=%s",
            event["time"], event["type"],
            result.get("risk_score_hibrido"), result.get("nivel_sugerido"),
            result.get("cobertura"),
        )
        sent += 1
    return sent


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Replayer de eventos contra la API de scoring.")
    p.add_argument("--uid", required=True,
                   help="preset (sin-lstm|completa|largo) o uid real con .jsonl extraido")
    p.add_argument("--speed", type=float, default=0.0,
                   help="factor de aceleracion: 1 dia real = X seg de wall-clock. 0 = sin demora")
    p.add_argument("--target", choices=("local", "upstash"), default="local",
                   help="local (Redis docker, default) o upstash (consume cuota, explicito)")
    p.add_argument("--api-url", default="http://localhost:8001",
                   help="base URL de la API de scoring")
    p.add_argument("--api-key", default=os.getenv("SCORING_ADMIN_KEY"),
                   help="key admin para el header X-API-Key (default: env SCORING_ADMIN_KEY)")
    p.add_argument("--dry-run", action="store_true",
                   help="parsea y muestra que enviaria, sin hacer POST")
    p.add_argument("--max-events", type=int, default=None, help="limite de eventos a reproducir")
    p.add_argument("--max-date", default=None, help="YYYY-MM-DD: ignora eventos posteriores")
    return p


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    args = build_parser().parse_args(argv)

    if args.target == "upstash":
        logger.warning(
            "target=upstash: se asume que la API en %s corre contra Upstash real; "
            "esto CONSUME cuota. Usa --target local para el Redis de docker.",
            args.api_url,
        )

    uid = resolve_uid(args.uid)
    try:
        events = load_events(EVENTS_DIR / f"{uid}.jsonl", args.max_events, args.max_date)
    except FileNotFoundError as exc:
        logger.error("%s", exc)
        return 1

    logger.info("uid=%s eventos=%d speed=%s target=%s dry_run=%s api=%s",
                uid, len(events), args.speed, args.target, args.dry_run, args.api_url)

    start = time.monotonic()
    with requests.Session() as session:
        if args.api_key:
            session.headers["X-API-Key"] = args.api_key
        try:
            sent = replay(events, args.api_url, args.speed, args.dry_run, session)
        except requests.RequestException as exc:
            logger.error("Fallo POST contra %s: %s", args.api_url, exc)
            return 1
    logger.info("Fin. enviados=%d de %d en %.1fs", sent, len(events), time.monotonic() - start)
    return 0


if __name__ == "__main__":
    sys.exit(main())

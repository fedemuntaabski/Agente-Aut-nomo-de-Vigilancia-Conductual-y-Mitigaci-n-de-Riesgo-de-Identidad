"""Buffer en disco (JSONL) para eventos cuyo POST agoto los reintentos de
`ScoringClient`. Prioriza no perder eventos ante un crash/reconexion, con TTL
corto y tope de tamano para no reintentar indefinidamente ni crecer sin cota.

El timestamp de bufferizado (`buffered_at`) es siempre el reloj real
(`time.time()`), nunca `event["time"]`: `AgentConfig.hora_simulada` puede
sellar los eventos con una hora simulada para la demo, y usar ese valor para
decidir el TTL rompería el TTL bajo esa simulacion.
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

import requests

from agent.api_client import ScoringClient, es_error_auth, es_rechazo_definitivo

logger = logging.getLogger("agent.event_buffer")


def append_event(path: Path, event: dict, max_events: int) -> None:
    """Persiste `event` en el buffer JSONL. Si ya alcanzo `max_events`
    lineas, descarta las mas antiguas (orden de escritura) con un log
    explicito: para deteccion importa conservar la actividad reciente (E75 C5)."""
    try:
        if path.exists():
            with path.open("r", encoding="utf-8") as fh:
                lineas = fh.readlines()
            if len(lineas) >= max_events:
                conservar = lineas[len(lineas) - max(max_events - 1, 0):]
                logger.warning(
                    "Buffer lleno (%d/%d eventos), se descartan los %d mas antiguos para bufferizar %s",
                    len(lineas), max_events, len(lineas) - len(conservar), event.get("type"),
                )
                _reemplazar(path, conservar)

        path.parent.mkdir(parents=True, exist_ok=True)
        record = {"buffered_at": time.time(), "event": event}
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
    except OSError as exc:
        # Disco lleno / permiso denegado: se pierde este evento, pero el loop del agente sigue.
        logger.error("No se pudo bufferizar el evento %s en %s, se descarta: %s",
                     event.get("type"), path, exc)


def _read_pending(path: Path) -> list[dict]:
    records = []
    with path.open("r", encoding="utf-8") as fh:
        for line_num, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except ValueError as exc:
                logger.error("Linea %d de %s corrupta, se descarta: %s", line_num, path, exc)
    records.sort(key=lambda r: r.get("buffered_at", 0.0))
    return records


def _reemplazar(path: Path, lineas: list[str]) -> None:
    """Escribe en un temporal y lo renombra encima: un corte a mitad de escritura deja el buffer viejo entero."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        fh.writelines(lineas)
    os.replace(tmp, path)


def _write_pending(path: Path, records: list[dict]) -> None:
    _reemplazar(path, [json.dumps(record) + "\n" for record in records])


def flush_pending(path: Path, client: ScoringClient, ttl_hours: float) -> None:
    """Reintenta lo bufferizado, oldest-first, antes de que el llamador
    procese senales nuevas. Corta al primer envio fallido (se asume que la
    API sigue caida; reintentar el resto en el mismo ciclo no tiene sentido),
    salvo un 4xx definitivo (400/413/422...): ese evento se descarta con log
    y el flush sigue, para que no bloquee la cola hasta vencer su TTL."""
    try:
        if not path.exists():
            return
        records = _read_pending(path)
    except OSError as exc:
        logger.error("No se pudo leer el buffer %s, se reintenta en el proximo ciclo: %s", path, exc)
        return
    if not records:
        return

    pending: list[dict] = []
    changed = False
    now = time.time()
    stop_sending = False

    for record in records:
        if stop_sending:
            pending.append(record)
            continue

        age_hours = (now - record.get("buffered_at", now)) / 3600.0
        if age_hours > ttl_hours:
            logger.warning(
                "Evento bufferizado descartado por TTL vencido (%.1fh > %.1fh): %s",
                age_hours, ttl_hours, record.get("event", {}).get("type"),
            )
            changed = True
            continue

        try:
            client.post_event(record["event"])
        except requests.RequestException as exc:
            if es_rechazo_definitivo(exc):
                event = record.get("event", {})
                logger.warning(
                    "Evento bufferizado descartado, la API lo rechazo de forma definitiva: "
                    "uid=%s tipo=%s time=%s status=%s: %s",
                    event.get("uid"), event.get("type"), event.get("time"), exc.response.status_code, exc,
                )
                changed = True
                continue
            if es_error_auth(exc):
                logger.error(
                    "Reenvio de evento bufferizado corta el flush: credencial revocada o "
                    "invalida (breaker_open=%s), no un problema de red: %s",
                    client.breaker_open, exc,
                )
            else:
                logger.warning("Reenvio de evento bufferizado sigue fallando, se corta el flush: %s", exc)
            pending.append(record)
            stop_sending = True
            continue

        changed = True

    if changed:
        try:
            _write_pending(path, pending)
        except OSError as exc:
            # Lo ya enviado se reenviaria; el dedup server-side (6h) lo absorbe.
            logger.error("No se pudo reescribir el buffer %s: %s", path, exc)

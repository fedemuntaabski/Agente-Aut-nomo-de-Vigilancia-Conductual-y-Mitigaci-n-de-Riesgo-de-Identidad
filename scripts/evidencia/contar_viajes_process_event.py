"""Cuenta los viajes de red a Redis que hace un POST /eventos (process_event).

Corre process_event con los artefactos reales y Redis en memoria envuelto en un
proxy que cuenta una ida y vuelta por comando, igual que lo haria redis-py contra
un servidor: WATCH y el GET inmediato de un pipeline cuentan 1 cada uno, los
comandos bufferizados entre MULTI y EXECUTE cuentan 0 y EXECUTE cuenta 1. Los
eventos son los primeros de un uid real de data/clue.json (time re-estampado).
Postgres no se ejecuta (SUPABASE_DB_URL vacia); sus viajes se cuentan leyendo
history_store.write_evento_crudo (ver el informe).

    python scripts/evidencia/contar_viajes_process_event.py --n 40
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for var in ("SUPABASE_DB_URL", "SMTP_HOST", "GEMINI_API_KEY", "SCORING_ADMIN_KEY", "SCORING_API_KEY"):
    os.environ[var] = ""
os.environ.update({"SCORING_FAKE_REDIS": "1", "IAM_PROVIDER": "none", "SCORING_DISABLE_SCHEDULER": "1"})
sys.path.insert(0, str(REPO / "api"))

from app.scoring import artifacts as artifacts_mod  # noqa: E402
from app.scoring import dedup_service, redis_state  # noqa: E402
from app.scoring.hybrid_service import process_event  # noqa: E402

BUFFERIZADOS = {"multi", "set", "mset", "delete", "lpush", "ltrim", "expire"}


class Contador:
    def __init__(self) -> None:
        self.viajes: Counter = Counter()


class PipelineProxy:
    def __init__(self, real, c: Contador) -> None:
        self._real, self._c, self._en_multi, self._vigilado = real, c, False, False

    def multi(self):
        self._en_multi = True
        return self._real.multi()

    def execute(self):
        self._c.viajes["execute"] += 1
        self._en_multi = False
        return self._real.execute()

    def __getattr__(self, nombre):
        attr = getattr(self._real, nombre)
        if not callable(attr):
            return attr

        def llamada(*a, **k):
            self._vigilado |= nombre == "watch"
            # sin WATCH, redis-py bufferiza todo hasta EXECUTE; con WATCH, lo de antes de MULTI va inmediato
            if nombre != "reset" and self._vigilado and not self._en_multi:
                self._c.viajes[f"pipe.{nombre}"] += 1
            return attr(*a, **k)
        return llamada


class ClienteProxy:
    def __init__(self, real, c: Contador) -> None:
        self._real, self._c = real, c

    def pipeline(self, *a, **k):
        return PipelineProxy(self._real.pipeline(*a, **k), self._c)

    def __getattr__(self, nombre):
        attr = getattr(self._real, nombre)
        if not callable(attr):
            return attr

        def llamada(*a, **k):
            self._c.viajes[nombre] += 1
            return attr(*a, **k)
        return llamada


def eventos_reales(clue: Path, cantidad: int) -> list[dict]:
    out, uid0 = [], None
    with open(clue, encoding="utf-8") as f:
        for linea in f:
            ev = json.loads(linea)
            uid0 = uid0 or ev["uid"]
            if ev["uid"] == uid0:
                out.append(ev)
                if len(out) == cantidad:
                    return out
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--clue", default=str(REPO / "data" / "clue.json"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    arts = artifacts_mod.load_artifacts()
    c = Contador()
    redis_state.get_redis_client()
    redis_state._redis_client = ClienteProxy(redis_state._redis_client, c)

    t_base = datetime.now(timezone.utc) - timedelta(minutes=30)
    por_evento = []
    for i, real in enumerate(eventos_reales(Path(a.clue), a.n)):
        ev = {"id": i, "uid": "viajes-redis-1", "uidType": real["uidType"], "type": real["type"],
              "time": (t_base + timedelta(seconds=i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "params": {**real.get("params", {}), "agent_id": "viajes"}, "location": real.get("location"),
              "role": None, "isLocalIP": real.get("isLocalIP")}
        c.viajes.clear()
        h = dedup_service.compute_event_hash(ev)
        dedup_service.get_cached_response(h)  # routes.post_evento: chequeo de duplicado
        res = process_event(ev["uid"], ev, arts)
        dedup_service.store_response(h, res)  # routes.post_evento: guarda la respuesta
        por_evento.append((sum(c.viajes.values()), dict(c.viajes)))

    totales = [t for t, _ in por_evento]
    resumen = {
        "n": len(totales), "primer_evento": totales[0], "minimo": min(totales), "maximo": max(totales),
        "mediana": statistics.median(totales), "media": round(statistics.fmean(totales), 2),
        "desglose_evento_tipico": por_evento[len(por_evento) // 2][1],
        "nota": "no incluye la validacion de la key de agente (+1 GET en produccion) ni los viajes a Postgres",
    }
    print(json.dumps(resumen, indent=2))
    if a.out:
        Path(a.out).write_text(json.dumps(resumen, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

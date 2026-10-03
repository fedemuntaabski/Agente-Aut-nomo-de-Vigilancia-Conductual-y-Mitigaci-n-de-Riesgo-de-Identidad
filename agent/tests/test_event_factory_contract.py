"""Contrato del evento agente->API (EventFactory.build): los modelos se
entrenaron contra este feature set exacto y el agente solo manda metadatos.
Cambiar estas keys implica reentrenar (CLAUDE.md, invariantes).

Mismo patron de sys.path que el resto de agent/tests/.
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.collectors import EventFactory, Signal  # noqa: E402

KEYS_EVENTO = {"id", "time", "uid", "uidType", "type", "params", "location", "role", "isLocalIP"}
PROHIBIDAS = {"cmdline", "username", "user", "exe", "path", "ruta", "contenido", "content"}


def _build(params):
    factory = EventFactory("demo-pfi", "agente-1", lambda: "AR",
                           lambda: datetime(2026, 10, 2, 10, 0, tzinfo=timezone.utc),
                           lambda: False)
    return factory.build(Signal("file_created", params, "k"))


def test_keys_exactas_del_evento():
    event = _build({"file": "informe.xlsx"})
    assert set(event) == KEYS_EVENTO
    assert event["uidType"] == "name"
    assert event["role"] is None
    assert event["location"] == {"countryCode": "AR"}
    assert event["time"] == "2026-10-02T10:00:00Z"


def test_params_es_la_senal_mas_agent_id_y_nada_mas():
    assert _build({"file": "informe.xlsx"})["params"] == {"file": "informe.xlsx", "agent_id": "agente-1"}


def test_sin_cmdline_ni_username_ni_rutas():
    event = _build({"file": "informe.xlsx"})
    assert not (PROHIBIDAS & set(event)) and not (PROHIBIDAS & set(event["params"]))
    valores = [event["uid"], *event["params"].values()]
    assert not any("/" in v or "\\" in v for v in valores)

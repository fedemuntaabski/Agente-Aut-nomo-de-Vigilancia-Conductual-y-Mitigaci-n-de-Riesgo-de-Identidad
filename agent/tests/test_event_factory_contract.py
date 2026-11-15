"""Contrato del evento agente->API (EventFactory.build): los modelos se
entrenaron contra este feature set exacto y el agente solo manda metadatos.
Cambiar estas keys implica reentrenar (docs/contexto/decisiones.md, invariantes).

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


def _reloj_fijo(monkeypatch, ahora):
    from agent import collectors
    monkeypatch.setattr(collectors, "_reloj_real", lambda: ahora)
    return collectors


def test_hora_simulada_ya_pasada_sella_hoy(monkeypatch):
    # 15:00 UTC = 12:00 ART: las 11 ART de hoy ya pasaron.
    collectors = _reloj_fijo(monkeypatch, datetime(2026, 10, 9, 15, 0, tzinfo=timezone.utc))
    assert collectors.time_provider(11)() == datetime(2026, 10, 9, 14, 0, tzinfo=timezone.utc)


def test_hora_simulada_futura_usa_el_dia_anterior(monkeypatch):
    # 02:00 UTC = 23:00 ART del dia anterior: las 11 ART (14 UTC) del dia UTC
    # todavia no llegaron y la API rechazaria el evento (>5 min de futuro).
    ahora = datetime(2026, 10, 10, 2, 0, tzinfo=timezone.utc)
    collectors = _reloj_fijo(monkeypatch, ahora)
    sellado = collectors.time_provider(11)()
    assert sellado == datetime(2026, 10, 9, 14, 0, tzinfo=timezone.utc)
    assert sellado <= ahora

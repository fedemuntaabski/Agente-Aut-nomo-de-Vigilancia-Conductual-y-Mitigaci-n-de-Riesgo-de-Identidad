"""RNF-05: un OSError del buffer (disco lleno, permiso denegado) se loguea y
el loop del agente sigue; no propaga.

Mismo patron de sys.path que el resto de agent/tests/.
"""
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import requests  # noqa: E402

from agent import main as agent_main  # noqa: E402
from agent.event_buffer import append_event, flush_pending  # noqa: E402

EVENT = {"id": 1, "uid": "u-test", "type": "file_created", "time": "2026-10-02T10:00:00Z"}


def _boom(*args, **kwargs):
    raise OSError(28, "No space left on device")


class _Client:
    breaker_open = False

    def post_event(self, event):
        return {}


def test_append_event_no_propaga_oserror_y_lo_loguea(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(Path, "open", _boom)
    with caplog.at_level(logging.ERROR, logger="agent.event_buffer"):
        append_event(tmp_path / "buf.jsonl", EVENT, 100)  # no lanza
    assert "No se pudo bufferizar" in caplog.text


def test_flush_pending_no_propaga_si_falla_la_lectura(tmp_path, monkeypatch, caplog):
    path = tmp_path / "buf.jsonl"
    path.write_text('{"buffered_at": 1, "event": {}}\n', encoding="utf-8")
    monkeypatch.setattr(Path, "open", _boom)
    with caplog.at_level(logging.ERROR, logger="agent.event_buffer"):
        flush_pending(path, _Client(), 3.0)  # no lanza
    assert "No se pudo leer el buffer" in caplog.text


def test_flush_pending_no_propaga_si_falla_la_reescritura(tmp_path, monkeypatch, caplog):
    path = tmp_path / "buf.jsonl"
    append_event(path, EVENT, 100)
    monkeypatch.setattr("agent.event_buffer._write_pending", _boom)
    with caplog.at_level(logging.ERROR, logger="agent.event_buffer"):
        flush_pending(path, _Client(), 3.0)  # el envio ok dispara la reescritura -> no lanza
    assert "No se pudo reescribir el buffer" in caplog.text


def test_handle_signal_con_api_caida_y_buffer_roto_no_lanza(tmp_path, monkeypatch):
    class _Caida:
        breaker_open = False

        def post_event(self, event):
            raise requests.ConnectionError("API caida")

    monkeypatch.setattr(Path, "open", _boom)
    cfg = SimpleNamespace(event_buffer_path=tmp_path / "buf.jsonl", buffer_max_events=100)
    factory = SimpleNamespace(build=lambda signal: EVENT)
    agent_main.handle_signal(SimpleNamespace(event_type="file_created"), factory, _Caida(),
                             SimpleNamespace(), cfg)

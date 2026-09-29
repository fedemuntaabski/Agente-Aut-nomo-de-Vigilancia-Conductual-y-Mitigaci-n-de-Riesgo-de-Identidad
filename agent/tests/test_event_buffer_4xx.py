"""Auditoria v7, §1 punto 5 (RNF-05): un 4xx definitivo (400/413/422...) no
se bufferiza ni bloquea el flush; 401/403, 408, 429, 5xx y errores de red
siguen bufferizandose como antes.

Mismo patron de sys.path que el resto de agent/tests/.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest  # noqa: E402
import requests  # noqa: E402

from agent import main as agent_main  # noqa: E402
from agent.event_buffer import append_event, flush_pending  # noqa: E402


class _FakeResponse:
    def __init__(self, status_code: int):
        self.status_code = status_code


class _FakeClient:
    """post_event responde segun `statuses` (en orden); None = 2xx."""

    breaker_open = False

    def __init__(self, statuses):
        self._statuses = list(statuses)
        self.sent = []

    def post_event(self, event):
        status = self._statuses.pop(0)
        if status == "red":
            raise requests.ConnectionError("API caida")
        if status is not None:
            raise requests.HTTPError(f"HTTP {status}", response=_FakeResponse(status))
        self.sent.append(event["id"])
        return {}


def _event(id_: int) -> dict:
    return {"id": id_, "uid": "u-test", "type": "file_created", "time": "2026-09-28T10:00:00Z"}


def _buffered_ids(path: Path) -> list[int]:
    if not path.exists():
        return []
    return [json.loads(line)["event"]["id"] for line in path.read_text(encoding="utf-8").splitlines() if line]


def _handle(tmp_path: Path, status) -> Path:
    buffer_path = tmp_path / "event_buffer.jsonl"
    cfg = SimpleNamespace(event_buffer_path=buffer_path, buffer_max_events=100)
    factory = SimpleNamespace(build=lambda signal: _event(1))
    signal = SimpleNamespace(event_type="file_created")
    agent_main.handle_signal(signal, factory, _FakeClient([status]), SimpleNamespace(), cfg)
    return buffer_path


@pytest.mark.parametrize("status", [400, 413, 422])
def test_4xx_definitivo_no_entra_al_buffer(tmp_path, caplog, status):
    caplog.set_level("WARNING", logger="agent.main")
    assert _buffered_ids(_handle(tmp_path, status)) == []
    assert any("u-test" in r.getMessage() and str(status) in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("status", [401, 403, 408, 429, 500, 503, "red"])
def test_auth_transitorios_y_red_siguen_bufferizandose(tmp_path, status):
    assert _buffered_ids(_handle(tmp_path, status)) == [1]


def _fill_buffer(path: Path, n: int) -> None:
    for i in range(1, n + 1):
        append_event(path, _event(i), max_events=100)


def test_flush_422_en_el_medio_no_frena_a_los_demas(tmp_path):
    path = tmp_path / "event_buffer.jsonl"
    _fill_buffer(path, 3)
    client = _FakeClient([None, 422, None])
    flush_pending(path, client, ttl_hours=3)
    assert client.sent == [1, 3]
    assert _buffered_ids(path) == []


def test_flush_descarta_422_y_corta_en_5xx(tmp_path):
    path = tmp_path / "event_buffer.jsonl"
    _fill_buffer(path, 3)
    flush_pending(path, _FakeClient([422, 503]), ttl_hours=3)
    assert _buffered_ids(path) == [2, 3]


def test_flush_401_en_el_medio_sigue_cortando(tmp_path):
    path = tmp_path / "event_buffer.jsonl"
    _fill_buffer(path, 3)
    client = _FakeClient([None, 401])
    flush_pending(path, client, ttl_hours=3)
    assert client.sent == [1]
    assert _buffered_ids(path) == [2, 3]

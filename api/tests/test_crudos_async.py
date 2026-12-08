"""Item 11: eventos crudos a Postgres en un hilo aparte con SCORING_CRUDOS_ASYNC=1 (history_store.registrar_evento_crudo)."""
import threading
from datetime import datetime, timezone

import pytest

from app.scoring import history_store as hs

TS = datetime(2026, 12, 8, tzinfo=timezone.utc)


@pytest.fixture
def escritos(monkeypatch):
    out = []
    monkeypatch.setattr(hs, "write_evento_crudo", lambda *a: out.append((a, threading.current_thread().name)))
    monkeypatch.setattr(hs, "_crudos_cola", None)
    return out


def test_sin_flag_escribe_en_linea(escritos, monkeypatch):
    monkeypatch.delenv("SCORING_CRUDOS_ASYNC", raising=False)
    hs.registrar_evento_crudo("u1", TS, "file_created", {"a": 1})
    assert escritos == [(("u1", TS, "file_created", {"a": 1}), threading.current_thread().name)]
    assert hs.pendientes_crudos() == 0


def test_con_flag_escribe_en_el_hilo_y_en_orden(escritos, monkeypatch):
    monkeypatch.setenv("SCORING_CRUDOS_ASYNC", "1")
    for i in range(50):
        hs.registrar_evento_crudo(f"u{i}", TS, "file_created", {"i": i})
    assert hs.vaciar_cola_crudos(5) == 0
    assert [a[0] for a, _ in escritos] == [f"u{i}" for i in range(50)]
    assert {hilo for _, hilo in escritos} == {"eventos-crudos"}


def test_el_payload_se_copia_al_encolar(escritos, monkeypatch):
    monkeypatch.setenv("SCORING_CRUDOS_ASYNC", "1")
    payload = {"params": {"x": 1}}
    bloqueo = threading.Event()
    real = hs.write_evento_crudo
    monkeypatch.setattr(hs, "write_evento_crudo", lambda *a: (bloqueo.wait(2), real(*a)))
    hs.registrar_evento_crudo("u1", TS, "file_created", payload)
    payload["params"]["x"] = 999  # el request sigue mutando el evento
    bloqueo.set()
    hs.vaciar_cola_crudos(5)
    assert escritos[0][0][3] == {"params": {"x": 1}}


def test_cola_llena_escribe_en_linea(escritos, monkeypatch):
    import queue
    monkeypatch.setenv("SCORING_CRUDOS_ASYNC", "1")
    llena = queue.Queue(maxsize=1)
    llena.put_nowait(("ocupado",))
    monkeypatch.setattr(hs, "_crudos_cola", llena)
    hs.registrar_evento_crudo("u9", TS, "file_created", {})
    assert escritos == [(("u9", TS, "file_created", {}), threading.current_thread().name)]


def test_vaciar_informa_lo_que_queda(monkeypatch):
    import queue
    cola = queue.Queue()
    cola.put_nowait(("pendiente",))  # sin hilo que la consuma
    monkeypatch.setattr(hs, "_crudos_cola", cola)
    assert hs.vaciar_cola_crudos(0.1) == 1
    monkeypatch.setattr(hs, "_crudos_cola", None)
    assert hs.vaciar_cola_crudos(0.1) == 0

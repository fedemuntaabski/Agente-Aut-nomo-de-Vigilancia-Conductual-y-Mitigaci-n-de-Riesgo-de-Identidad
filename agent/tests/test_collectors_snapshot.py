"""Tests para P1 (docs/general/auditoria_seguridad_mantenibilidad_agent.md):
`ProcessCollector`, `AppAccessCollector` y `NetworkCollector` dejaron de
llamar `psutil.process_iter()` cada uno por su cuenta y ahora reciben la
lista de procesos ya armada (snapshot compartido, tomado una vez por ciclo
en `main.py:run()`). Estos tests confirman, con una lista fake de procesos
(sin depender de procesos reales del SO), que cada colector sigue
produciendo las mismas señales que producía antes con su propio barrido.

Mismo patron de sys.path que test_enforcement_revert.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import psutil  # noqa: E402

from agent.collectors import (  # noqa: E402
    NETWORK_CONNECTION,
    PROCESS_ENDED,
    PROCESS_STARTED,
    AppAccessCollector,
    NetworkCollector,
    ProcessCollector,
)

OWN_PID = 1000
OWN_USER = "tester"


class _FakeProc:
    def __init__(self, pid: int, name: str, username: str = OWN_USER, cmdline=None):
        self.pid = pid
        self._name = name
        self._username = username
        self._cmdline = cmdline or []

    def name(self):
        return self._name

    def username(self):
        return self._username

    def cmdline(self):
        return self._cmdline


class _FakeAddr:
    def __init__(self, ip: str, port: int):
        self.ip = ip
        self.port = port


class _FakeConn:
    def __init__(self, status: str, raddr):
        self.status = status
        self.raddr = raddr


class _FakePsutilProcess:
    """Reemplazo de `psutil.Process(pid)` para NetworkCollector._snapshot."""

    _conns_by_pid: dict[int, list] = {}

    def __init__(self, pid: int):
        self.pid = pid

    def net_connections(self, kind="inet"):
        return self._conns_by_pid.get(self.pid, [])


# --- ProcessCollector ----------------------------------------------------

def test_process_collector_detecta_inicio_y_fin():
    notepad = _FakeProc(1, "notepad.exe")
    collector = ProcessCollector(denylist=(), procesos=[notepad])

    chrome = _FakeProc(2, "chrome.exe")
    signals = collector.poll([notepad, chrome])
    assert len(signals) == 1
    assert signals[0].event_type == PROCESS_STARTED
    assert signals[0].params["process"] == "chrome.exe"

    signals = collector.poll([chrome])  # notepad termino
    assert len(signals) == 1
    assert signals[0].event_type == PROCESS_ENDED
    assert signals[0].params["process"] == "notepad.exe"


def test_process_collector_respeta_denylist():
    svchost = _FakeProc(1, "svchost.exe")
    collector = ProcessCollector(denylist=("svchost.exe",), procesos=[])

    signals = collector.poll([svchost])
    assert signals == []  # nunca entra al snapshot, no genera señal de inicio


# --- AppAccessCollector ---------------------------------------------------

def test_app_access_collector_solo_detecta_apps_marcadas():
    sevenzip = _FakeProc(1, "7z.exe")
    notepad = _FakeProc(2, "notepad.exe")
    collector = AppAccessCollector(app_markers=("7z.exe",), procesos=[])

    signals = collector.poll([sevenzip, notepad])
    assert len(signals) == 1
    assert signals[0].event_type == PROCESS_STARTED
    assert signals[0].params["process"] == "7z.exe"
    assert signals[0].params["categoria"] == "app_vigilada"

    signals = collector.poll([notepad])  # 7z.exe cerro
    assert len(signals) == 1
    assert signals[0].event_type == PROCESS_ENDED
    assert signals[0].params["process"] == "7z.exe"


# --- NetworkCollector ------------------------------------------------------

def test_network_collector_solo_consulta_conexiones_de_pids_matcheados(monkeypatch):
    monkeypatch.setattr("agent.collectors.os.getpid", lambda: OWN_PID)
    monkeypatch.setattr("agent.collectors.getpass.getuser", lambda: OWN_USER)
    monkeypatch.setattr("agent.collectors.psutil.Process", _FakePsutilProcess)

    marcado = _FakeProc(2000, "python.exe", cmdline=["python.exe", "demo_exfil.py"])
    sin_marker = _FakeProc(2001, "notepad.exe", cmdline=["notepad.exe"])
    _FakePsutilProcess._conns_by_pid = {
        2000: [_FakeConn(psutil.CONN_ESTABLISHED, _FakeAddr("1.2.3.4", 443))],
        2001: [_FakeConn(psutil.CONN_ESTABLISHED, _FakeAddr("9.9.9.9", 80))],
    }

    collector = NetworkCollector(("demo_exfil",), procesos=[])
    signals = collector.poll([marcado, sin_marker])

    assert len(signals) == 1
    assert signals[0].event_type == NETWORK_CONNECTION
    assert signals[0].params["ip_remota"] == "1.2.3.4"


def test_network_collector_ignora_conexiones_no_establecidas(monkeypatch):
    monkeypatch.setattr("agent.collectors.os.getpid", lambda: OWN_PID)
    monkeypatch.setattr("agent.collectors.getpass.getuser", lambda: OWN_USER)
    monkeypatch.setattr("agent.collectors.psutil.Process", _FakePsutilProcess)

    marcado = _FakeProc(2000, "python.exe", cmdline=["python.exe", "demo_exfil.py"])
    _FakePsutilProcess._conns_by_pid = {
        2000: [_FakeConn(psutil.CONN_CLOSE_WAIT, _FakeAddr("1.2.3.4", 443))],
    }

    collector = NetworkCollector(("demo_exfil",), procesos=[])
    signals = collector.poll([marcado])
    assert signals == []

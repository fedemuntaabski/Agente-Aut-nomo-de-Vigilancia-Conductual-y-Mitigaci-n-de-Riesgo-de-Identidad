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
from agent.config import DEFAULT_PROCESS_COALESCE_LIST  # noqa: E402

OWN_PID = 1000
OWN_USER = "tester"


class _FakeProc:
    def parent(self):
        return None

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
    def name(self):
        return "fake.exe"

    """Reemplazo de `psutil.Process(pid)` para NetworkCollector._snapshot."""

    _conns_by_pid: dict[int, list] = {}

    def __init__(self, pid: int):
        self.pid = pid

    def net_connections(self, kind="inet"):
        return self._conns_by_pid.get(self.pid, [])


# --- ProcessCollector ----------------------------------------------------

def test_process_collector_detecta_inicio_y_fin():
    # Nombres deliberadamente fuera de DEFAULT_PROCESS_COALESCE_LIST, y
    # coalesce_names=() explicito: este test fija el comportamiento per-PID,
    # que es el default para todo nombre no coalescido. Antes usaba chrome.exe
    # como fixture de proceso "normal" -- pasaba igual, pero afirmaba
    # comportamiento per-PID justo sobre un nombre que produccion coalesce.
    notepad = _FakeProc(1, "notepad.exe")
    collector = ProcessCollector(denylist=(), procesos=[notepad], coalesce_names=())

    calc = _FakeProc(2, "calc.exe")
    signals = collector.poll([notepad, calc])
    assert len(signals) == 1
    assert signals[0].event_type == PROCESS_STARTED
    assert signals[0].params["process"] == "calc.exe"

    signals = collector.poll([calc])  # notepad termino
    assert len(signals) == 1
    assert signals[0].event_type == PROCESS_ENDED
    assert signals[0].params["process"] == "notepad.exe"


def test_process_collector_respeta_denylist():
    svchost = _FakeProc(1, "svchost.exe")
    collector = ProcessCollector(denylist=("svchost.exe",), procesos=[])

    signals = collector.poll([svchost])
    assert signals == []  # nunca entra al snapshot, no genera señal de inicio


# --- ProcessCollector: coalescencia de apps multiproceso -------------------
# Una señal por transicion de NOMBRE (no corria -> corre, corre -> dejo de
# correr), no por PID: el churn de renderers de Chromium agotaba el
# umbral_aprendizaje en ~2.3 min sin accion del usuario.

BRAVE = ("brave.exe",)


def _drenar_cierre(collector, procesos):
    """Aplica la histeresis: `COALESCE_ZERO_POLLS` polls con el nombre ausente."""
    signals = []
    for _ in range(ProcessCollector.COALESCE_ZERO_POLLS):
        signals += collector.poll(procesos)
    return signals


def test_coalescencia_emite_una_sola_señal_al_arrancar():
    collector = ProcessCollector(denylist=(), procesos=[], coalesce_names=BRAVE)

    signals = collector.poll([_FakeProc(10, "brave.exe")])
    assert len(signals) == 1
    assert signals[0].event_type == PROCESS_STARTED
    assert signals[0].params["process"] == "brave.exe"

    # Los renderers que se suman despues no son accion del usuario.
    signals = collector.poll([_FakeProc(10, "brave.exe"), _FakeProc(11, "brave.exe"),
                              _FakeProc(12, "brave.exe")])
    assert signals == []


def test_coalescencia_ignora_churn_intermedio():
    procesos = [_FakeProc(10, "brave.exe"), _FakeProc(11, "brave.exe"),
                _FakeProc(12, "brave.exe")]
    collector = ProcessCollector(denylist=(), procesos=procesos, coalesce_names=BRAVE)

    # Mueren dos renderers y nace otro: la cuenta nunca toca 0, no hay señal.
    assert collector.poll([_FakeProc(10, "brave.exe")]) == []
    assert collector.poll([_FakeProc(10, "brave.exe"), _FakeProc(13, "brave.exe")]) == []


def test_coalescencia_emite_una_sola_señal_al_cerrar():
    collector = ProcessCollector(denylist=(), procesos=[], coalesce_names=BRAVE)
    collector.poll([_FakeProc(10, "brave.exe"), _FakeProc(11, "brave.exe")])

    signals = _drenar_cierre(collector, [])
    assert len(signals) == 1
    assert signals[0].event_type == PROCESS_ENDED
    assert signals[0].params["process"] == "brave.exe"

    # Ya cerrado, no se repite en polls sucesivos.
    assert collector.poll([]) == []


def test_coalescencia_histeresis_ignora_desaparicion_de_un_solo_poll():
    """`_snapshot` se traga psutil.Error/OSError y descarta ese PID: sin
    histeresis, un fallo de lectura sobre el ultimo PID del navegador
    fabricaria un par app_disabled+app_enabled que nunca ocurrio."""
    collector = ProcessCollector(denylist=(), procesos=[], coalesce_names=BRAVE)
    collector.poll([_FakeProc(10, "brave.exe")])

    assert collector.poll([]) == []  # lectura fallida de un solo ciclo
    assert collector.poll([_FakeProc(10, "brave.exe")]) == []  # reaparece, sin señal espuria


def test_coalescencia_no_afecta_a_procesos_fuera_de_la_lista():
    collector = ProcessCollector(denylist=(), procesos=[], coalesce_names=BRAVE)

    signals = collector.poll([_FakeProc(10, "brave.exe"), _FakeProc(20, "python.exe"),
                              _FakeProc(21, "python.exe")])
    tipos = sorted(s.params["process"] for s in signals)
    assert tipos == ["brave.exe", "python.exe", "python.exe"]  # brave 1, python per-PID


def test_denylist_gana_sobre_coalescencia():
    """Un nombre en ambas listas queda muteado: la denylist se aplica en
    `_snapshot`, antes de que el nombre llegue a la logica de coalescencia."""
    collector = ProcessCollector(denylist=("brave.exe",), procesos=[], coalesce_names=BRAVE)

    assert collector.poll([_FakeProc(10, "brave.exe")]) == []
    assert _drenar_cierre(collector, []) == []


def test_coalescencia_navegador_ya_abierto_no_emite_inicio_pero_si_cierre():
    """Limitacion conocida, fijada a proposito: si el navegador ya corria
    cuando arranco el agente, la transicion de arranque ocurrio antes y no hay
    `app_enabled`. El cierre posterior si emite."""
    collector = ProcessCollector(denylist=(), procesos=[_FakeProc(10, "brave.exe")],
                                 coalesce_names=BRAVE)

    assert collector.poll([_FakeProc(10, "brave.exe")]) == []

    signals = _drenar_cierre(collector, [])
    assert len(signals) == 1
    assert signals[0].event_type == PROCESS_ENDED


def test_coalescencia_usa_dedup_key_por_nombre():
    """El `dedup_key` no puede seguir siendo por PID: si lo fuera, la ventana
    de 2s del Debouncer volveria a fragmentarse por renderer."""
    collector = ProcessCollector(denylist=(), procesos=[], coalesce_names=BRAVE)

    inicio = collector.poll([_FakeProc(10, "brave.exe")])[0]
    assert inicio.dedup_key == "proc_group:start:brave.exe"

    fin = _drenar_cierre(collector, [])[0]
    assert fin.dedup_key == "proc_group:end:brave.exe"


def test_python_exe_nunca_en_la_lista_de_coalescencia():
    """El agente mismo corre como python.exe (cuenta nunca baja a 0) y
    scripts/demo_exfil.py:_lanzar_auxiliar depende de un python.exe efimero
    para aportar el par app_enabled/app_disabled sin el cual la demo no llega
    a nivel 'alto'. La regresion seria invisible: la demo simplemente dejaria
    de escalar."""
    assert "python.exe" not in DEFAULT_PROCESS_COALESCE_LIST
    assert "pythonw.exe" not in DEFAULT_PROCESS_COALESCE_LIST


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


def test_app_access_collector_no_coalesce():
    """La coalescencia es exclusiva de ProcessCollector. Sobre la allowlist de
    exfiltracion la fidelidad per-PID se preserva entera: 3 instancias de una
    app vigilada son 3 señales, aunque el nombre este en la lista de
    coalescencia del otro colector."""
    collector = AppAccessCollector(app_markers=("brave.exe",), procesos=[])

    signals = collector.poll([_FakeProc(10, "brave.exe"), _FakeProc(11, "brave.exe"),
                              _FakeProc(12, "brave.exe")])
    assert len(signals) == 3
    assert all(s.event_type == PROCESS_STARTED for s in signals)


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

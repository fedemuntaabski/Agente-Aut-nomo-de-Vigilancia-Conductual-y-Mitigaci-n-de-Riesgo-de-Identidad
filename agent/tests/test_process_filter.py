"""Tests para M2 (docs/general/auditoria_seguridad_mantenibilidad_agent.md):
`matches_process_filter` reemplaza el filtro casi-triplicado que antes vivia
inline en `Enforcer._terminate_marked_processes`, `Enforcer._suspend_marked_processes`
y `NetworkCollector._matched_pids`. Cubre el helper directamente (una sola
logica, no un test por cada viejo call-site) y los tres call-sites reales para
confirmar que siguen matcheando igual que antes del refactor.

Mismo patron de sys.path que test_enforcement_revert.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.collectors import NetworkCollector  # noqa: E402
from agent.enforcement import Enforcer, EnforcementPolicy  # noqa: E402
from agent.process_filter import (  # noqa: E402
    NETWORK_SCOPE_ALL,
    NETWORK_SCOPE_MARKED,
    matches_process_filter,
)

OWN_PID = 1000
OWN_USER = "tester"
MARKERS = ("demo_exfil",)


class _FakeProc:
    def __init__(self, pid: int, username: str, cmdline: list[str], name: str = "proc.exe"):
        self.pid = pid
        self._username = username
        self._cmdline = cmdline
        self._name = name

    def username(self):
        return self._username

    def cmdline(self):
        return self._cmdline

    def name(self):
        return self._name


# --- matches_process_filter, directo -----------------------------------

def test_matches_process_filter_excluye_pid_propio():
    proc = _FakeProc(OWN_PID, OWN_USER, ["python.exe", "demo_exfil.py"])
    assert matches_process_filter(proc, OWN_PID, OWN_USER, MARKERS) is False


def test_matches_process_filter_excluye_usuario_distinto():
    proc = _FakeProc(2000, "otro_usuario", ["python.exe", "demo_exfil.py"])
    assert matches_process_filter(proc, OWN_PID, OWN_USER, MARKERS) is False


def test_matches_process_filter_excluye_sin_marker():
    proc = _FakeProc(2000, OWN_USER, ["notepad.exe"])
    assert matches_process_filter(proc, OWN_PID, OWN_USER, MARKERS) is False


def test_matches_process_filter_matchea_con_marker():
    proc = _FakeProc(2000, OWN_USER, ["python.exe", "demo_exfil.py"])
    assert matches_process_filter(proc, OWN_PID, OWN_USER, MARKERS) is True


def test_matches_process_filter_normaliza_usuario_con_dominio():
    proc = _FakeProc(2000, "DOMAIN\\Tester", ["python.exe", "demo_exfil.py"])
    assert matches_process_filter(proc, OWN_PID, OWN_USER, MARKERS) is True


def test_matches_process_filter_scope_all_bypasea_marker():
    proc = _FakeProc(2000, OWN_USER, ["notepad.exe"])  # sin marker
    assert matches_process_filter(proc, OWN_PID, OWN_USER, MARKERS,
                                   scope=NETWORK_SCOPE_ALL) is True


def test_matches_process_filter_scope_all_sigue_excluyendo_pid_y_usuario():
    propio = _FakeProc(OWN_PID, OWN_USER, [])
    otro_usuario = _FakeProc(2000, "otro", [])
    assert matches_process_filter(propio, OWN_PID, OWN_USER, MARKERS,
                                   scope=NETWORK_SCOPE_ALL) is False
    assert matches_process_filter(otro_usuario, OWN_PID, OWN_USER, MARKERS,
                                   scope=NETWORK_SCOPE_ALL) is False


def test_matches_process_filter_scope_marked_default_exige_marker():
    proc = _FakeProc(2000, OWN_USER, ["notepad.exe"])
    assert matches_process_filter(proc, OWN_PID, OWN_USER, MARKERS,
                                   scope=NETWORK_SCOPE_MARKED) is False


# --- Call-site: NetworkCollector._matched_pids --------------------------

def test_network_collector_matched_pids_usa_el_helper(monkeypatch):
    monkeypatch.setattr("agent.collectors.os.getpid", lambda: OWN_PID)
    monkeypatch.setattr("agent.collectors.getpass.getuser", lambda: OWN_USER)

    marcado = _FakeProc(2000, OWN_USER, ["python.exe", "demo_exfil.py"])
    sin_marker = _FakeProc(2001, OWN_USER, ["notepad.exe"])
    propio = _FakeProc(OWN_PID, OWN_USER, ["python.exe", "demo_exfil.py"])
    procesos = [marcado, sin_marker, propio]

    collector = NetworkCollector(MARKERS, procesos)
    assert collector._matched_pids(procesos) == [2000]


def test_network_collector_scope_all_incluye_sin_marker(monkeypatch):
    monkeypatch.setattr("agent.collectors.os.getpid", lambda: OWN_PID)
    monkeypatch.setattr("agent.collectors.getpass.getuser", lambda: OWN_USER)

    sin_marker = _FakeProc(2001, OWN_USER, ["notepad.exe"])
    procesos = [sin_marker]

    collector = NetworkCollector(MARKERS, procesos, scope=NETWORK_SCOPE_ALL)
    assert collector._matched_pids(procesos) == [2001]


# --- Call-sites: Enforcer._terminate_marked_processes / _suspend_marked_processes

def _policy(tmp_path: Path) -> EnforcementPolicy:
    return EnforcementPolicy(
        process_markers=MARKERS,
        protected_path=tmp_path / "protected",
        acl_backup_path=tmp_path / "acl_backup.txt",
        suspended_state_path=tmp_path / "suspended.json",
    )


def test_enforcer_terminate_usa_el_helper_pid_propio_excluido(tmp_path, monkeypatch):
    policy = _policy(tmp_path)
    enforcer = Enforcer(policy, dry_run=True)  # dry-run: no ejecuta, solo verifica el filtro

    propio = _FakeProc(OWN_PID, OWN_USER, ["python.exe", "demo_exfil.py"])
    monkeypatch.setattr("agent.enforcement.os.getpid", lambda: OWN_PID)
    monkeypatch.setattr("agent.enforcement.getpass.getuser", lambda: OWN_USER)
    monkeypatch.setattr("agent.enforcement.psutil.process_iter", lambda: iter([propio]))

    resultado = enforcer._terminate_marked_processes()
    assert resultado == []


def test_enforcer_terminate_usa_el_helper_marker_ausente_excluido(tmp_path, monkeypatch):
    policy = _policy(tmp_path)
    enforcer = Enforcer(policy, dry_run=True)

    sin_marker = _FakeProc(2000, OWN_USER, ["notepad.exe"])
    monkeypatch.setattr("agent.enforcement.os.getpid", lambda: OWN_PID)
    monkeypatch.setattr("agent.enforcement.getpass.getuser", lambda: OWN_USER)
    monkeypatch.setattr("agent.enforcement.psutil.process_iter", lambda: iter([sin_marker]))

    resultado = enforcer._terminate_marked_processes()
    assert resultado == []


def test_enforcer_terminate_usa_el_helper_matchea(tmp_path, monkeypatch):
    policy = _policy(tmp_path)
    enforcer = Enforcer(policy, dry_run=True)

    marcado = _FakeProc(2000, OWN_USER, ["python.exe", "demo_exfil.py"])
    monkeypatch.setattr("agent.enforcement.os.getpid", lambda: OWN_PID)
    monkeypatch.setattr("agent.enforcement.getpass.getuser", lambda: OWN_USER)
    monkeypatch.setattr("agent.enforcement.psutil.process_iter", lambda: iter([marcado]))

    resultado = enforcer._terminate_marked_processes()
    assert len(resultado) == 1
    assert "dry-run" in resultado[0]


def test_enforcer_suspend_usa_el_helper_usuario_distinto_excluido(tmp_path, monkeypatch):
    policy = _policy(tmp_path)
    enforcer = Enforcer(policy, dry_run=True)

    otro_usuario = _FakeProc(2000, "otro_usuario", ["python.exe", "demo_exfil.py"])
    monkeypatch.setattr("agent.enforcement.os.getpid", lambda: OWN_PID)
    monkeypatch.setattr("agent.enforcement.getpass.getuser", lambda: OWN_USER)
    monkeypatch.setattr("agent.enforcement.psutil.process_iter", lambda: iter([otro_usuario]))

    resultado = enforcer._suspend_marked_processes()
    assert resultado == []

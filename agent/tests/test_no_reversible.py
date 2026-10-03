"""HU-04 c3: terminar procesos no es reversible y el agente lo informa, tanto
en el detalle de la accion como en la salida de --revert.

psutil falseado: no depende del SO. Mismo patron de sys.path que el resto de
agent/tests/.
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent import config as agent_config  # noqa: E402
from agent import main as agent_main  # noqa: E402
from agent.enforcement import Enforcer, EnforcementPolicy, RevertOutcome  # noqa: E402


class _FakeProc:
    pid = 4321

    def name(self):
        return "demo_exfil.exe"

    def terminate(self):
        pass

    def wait(self, timeout):
        pass


def test_terminar_procesos_informa_no_reversible_con_nombre_y_pid(tmp_path, monkeypatch):
    policy = EnforcementPolicy(
        process_markers=("demo_exfil",),
        protected_path=tmp_path / "protected",
        acl_backup_path=tmp_path / "acl.txt",
        suspended_state_path=tmp_path / "suspended.json",
    )
    monkeypatch.setattr("agent.enforcement.psutil.process_iter", lambda: iter([_FakeProc()]))
    monkeypatch.setattr("agent.enforcement.matches_process_filter", lambda *a, **k: True)

    actions = Enforcer(policy).apply(None, "terminar_procesos")

    assert len(actions) == 1
    assert "no reversible" in actions[0]
    assert "demo_exfil.exe" in actions[0] and "4321" in actions[0]


def test_revert_avisa_que_los_procesos_terminados_no_son_reversibles(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(Enforcer, "revert", lambda self: RevertOutcome(actions=[], ok=True))
    monkeypatch.setattr(Enforcer, "resume_suspended_processes",
                        lambda self: RevertOutcome(actions=[], ok=True))
    # --revert valida la config: DEMO_ROOT en tmp_path y carpeta vigilada existente.
    monkeypatch.setattr(agent_config, "DEMO_ROOT", tmp_path)
    watch = tmp_path / "confidencial"
    watch.mkdir()
    with caplog.at_level(logging.INFO, logger="agent"):
        assert agent_main.main(["--revert", "--watch-dir", str(watch),
                                "--protected-path", str(watch)]) == 0
    assert "no son reversibles" in caplog.text

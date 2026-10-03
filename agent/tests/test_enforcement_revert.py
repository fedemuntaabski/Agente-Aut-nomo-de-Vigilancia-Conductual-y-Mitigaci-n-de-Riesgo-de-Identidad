"""Tests puntuales para Fix 1 (RNF-06 + S1b) y Fix 2 (S1) de
docs/general/auditoria_seguridad_mantenibilidad_agent.md: `revert()` y
`resume_suspended_processes()` deben distinguir "nada que hacer" de un fallo
real, y una falla de `_save_suspended_state` no debe perderse en silencio.

Mismo patron de sys.path que api/tests/test_hybrid_service_backdated.py, para
poder importar `agent.*` sin depender de un pytest.ini/pythonpath.
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import psutil  # noqa: E402
import pytest  # noqa: E402

from agent import config as agent_config  # noqa: E402
from agent import main as agent_main  # noqa: E402
from agent.enforcement import Enforcer, EnforcementPolicy, RevertOutcome  # noqa: E402


def _policy(tmp_path: Path) -> EnforcementPolicy:
    return EnforcementPolicy(
        process_markers=("demo_exfil",),
        protected_path=tmp_path / "protected",
        acl_backup_path=tmp_path / "acl_backup.txt",
        suspended_state_path=tmp_path / "suspended.json",
    )


def test_revert_falla_si_icacls_falla(tmp_path, monkeypatch):
    policy = _policy(tmp_path)
    policy.protected_path.mkdir(parents=True)
    enforcer = Enforcer(policy, dry_run=False)

    def _raise(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "icacls")

    monkeypatch.setattr("agent.enforcement.subprocess.run", _raise)

    outcome = enforcer.revert()
    assert isinstance(outcome, RevertOutcome)
    assert outcome.ok is False


def test_revert_nada_que_hacer_no_es_fallo(tmp_path):
    policy = _policy(tmp_path)  # protected_path nunca creado
    enforcer = Enforcer(policy, dry_run=False)

    outcome = enforcer.revert()
    assert outcome.ok is True
    assert outcome.actions == []


def test_save_suspended_state_devuelve_false_si_falla_escritura(tmp_path, monkeypatch):
    policy = _policy(tmp_path)
    enforcer = Enforcer(policy, dry_run=False)

    def _raise(self, *args, **kwargs):
        raise OSError("disco lleno (simulado)")

    monkeypatch.setattr(Path, "write_text", _raise)

    assert enforcer._save_suspended_state([{"exe": "x.exe"}]) is False


def test_resume_falla_si_save_suspended_state_falla(tmp_path, monkeypatch):
    policy = _policy(tmp_path)
    # Entrada pendiente: el proceso no esta corriendo, asi que
    # resume_suspended_processes() reintenta guardar `pendientes` al final.
    policy.suspended_state_path.parent.mkdir(parents=True, exist_ok=True)
    policy.suspended_state_path.write_text(
        '[{"exe": "no_corre.exe", "suspendido_en": "2026-01-01T00:00:00Z"}]',
        encoding="utf-8",
    )
    enforcer = Enforcer(policy, dry_run=False)
    monkeypatch.setattr(Enforcer, "_save_suspended_state", lambda self, entradas: False)

    outcome = enforcer.resume_suspended_processes()
    assert isinstance(outcome, RevertOutcome)
    assert outcome.ok is False


def test_suspend_marca_advertencia_si_save_falla(tmp_path, monkeypatch):
    policy = _policy(tmp_path)
    enforcer = Enforcer(policy, dry_run=False)

    class _FakeProc:
        def __init__(self):
            self.pid = 999999
            self.suspended = False

        def username(self):
            return "tester"

        def cmdline(self):
            return ["python.exe", "demo_exfil.py"]

        def name(self):
            return "demo_exfil.exe"

        def status(self):
            return psutil.STATUS_RUNNING

        def exe(self):
            return "C:/fake/demo_exfil.exe"

        def suspend(self):
            self.suspended = True

    fake_proc = _FakeProc()
    monkeypatch.setattr("agent.enforcement.os.getpid", lambda: 1)
    monkeypatch.setattr("agent.enforcement.getpass.getuser", lambda: "tester")
    monkeypatch.setattr("agent.enforcement.psutil.process_iter", lambda: iter([fake_proc]))
    monkeypatch.setattr(Enforcer, "_save_suspended_state", lambda self, entradas: False)

    resultado = enforcer._suspend_marked_processes()

    assert fake_proc.suspended is True
    assert any("SIN registro recuperable" in accion for accion in resultado)


def _argv_revert(tmp_path, monkeypatch, protected: Path | None = None) -> list[str]:
    """--revert valida solo que protected_path este dentro de DEMO_ROOT, que
    aca apunta a tmp_path. `protected` permite probar un path fuera de root."""
    monkeypatch.setattr(agent_config, "DEMO_ROOT", tmp_path)
    return ["--revert", "--protected-path", str(protected or tmp_path / "confidencial")]


def test_revert_ok_pero_resume_falla_exit_code_1(tmp_path, monkeypatch):
    monkeypatch.setattr(Enforcer, "revert", lambda self: RevertOutcome(actions=["ok"], ok=True))
    monkeypatch.setattr(
        Enforcer, "resume_suspended_processes",
        lambda self: RevertOutcome(actions=[], ok=False),
    )
    assert agent_main.main(_argv_revert(tmp_path, monkeypatch)) == 1


def test_revert_falla_pero_resume_ok_exit_code_1(tmp_path, monkeypatch):
    monkeypatch.setattr(Enforcer, "revert", lambda self: RevertOutcome(actions=[], ok=False))
    monkeypatch.setattr(
        Enforcer, "resume_suspended_processes",
        lambda self: RevertOutcome(actions=["ok"], ok=True),
    )
    assert agent_main.main(_argv_revert(tmp_path, monkeypatch)) == 1


def test_revert_y_resume_ok_exit_code_0(tmp_path, monkeypatch):
    monkeypatch.setattr(Enforcer, "revert", lambda self: RevertOutcome(actions=[], ok=True))
    monkeypatch.setattr(
        Enforcer, "resume_suspended_processes",
        lambda self: RevertOutcome(actions=[], ok=True),
    )
    assert agent_main.main(_argv_revert(tmp_path, monkeypatch)) == 0


def test_revert_con_protected_path_fuera_de_demo_root_aborta_con_1(tmp_path, monkeypatch):
    llamadas = []
    monkeypatch.setattr(Enforcer, "revert", lambda self: llamadas.append("revert"))
    monkeypatch.setattr(Enforcer, "resume_suspended_processes", lambda self: llamadas.append("resume"))
    monkeypatch.setattr("agent.enforcement.subprocess.run", lambda *a, **k: llamadas.append("icacls"))
    root = tmp_path / "root"
    fuera = tmp_path / "fuera"

    assert agent_main.main(_argv_revert(root, monkeypatch, protected=fuera)) == 1
    assert llamadas == []


def test_revert_con_carpeta_vigilada_inexistente_no_aborta_ni_crea_carpetas(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_AUTO_CREATE_DEMO_DIR", "1")
    monkeypatch.setattr(Enforcer, "revert", lambda self: RevertOutcome(actions=[], ok=True))
    monkeypatch.setattr(Enforcer, "resume_suspended_processes",
                        lambda self: RevertOutcome(actions=[], ok=True))
    vigilada = tmp_path / "no_existe"
    protegida = tmp_path / "tampoco_existe"
    monkeypatch.setattr(agent_config, "DEMO_ROOT", tmp_path)

    assert agent_main.main(["--revert", "--watch-dir", str(vigilada),
                            "--protected-path", str(protegida)]) == 0
    assert not vigilada.exists() and not protegida.exists()

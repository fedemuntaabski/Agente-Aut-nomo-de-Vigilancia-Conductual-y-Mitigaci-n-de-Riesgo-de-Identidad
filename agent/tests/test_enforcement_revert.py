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
    assert any("proceso suspendido" in accion for accion in resultado)
    # E75 C3: la advertencia va a ultimos_fallos (confirmacion 'parcial'), no a las acciones.
    assert any("SIN registro recuperable" in fallo for fallo in enforcer.ultimos_fallos)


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


# --- E75 obj. 4: revert() restaura desde acl_backup.txt; /remove:d solo como respaldo ---

PRINCIPAL = r"DOM\tester"


def _fake_icacls(monkeypatch, comportamientos):
    """`subprocess.run` falso: cada llamada consume un comportamiento, que es
    el stdout a devolver (exit 0) o una excepcion a levantar. Devuelve la
    lista de argv recibidos."""
    llamadas = []
    pendientes = list(comportamientos)

    def _run(args, **kwargs):
        llamadas.append(list(args))
        comp = pendientes.pop(0) if pendientes else ""
        if isinstance(comp, BaseException):
            raise comp
        return subprocess.CompletedProcess(args, 0, comp, "")

    monkeypatch.setattr("agent.enforcement.subprocess.run", _run)
    monkeypatch.setattr("agent.enforcement._current_principal", lambda: PRINCIPAL)
    return llamadas


def _con_backup(tmp_path):
    policy = _policy(tmp_path)
    policy.protected_path.mkdir(parents=True)
    policy.acl_backup_path.write_text("backup", encoding="utf-8")
    return policy


def _restore_argv(policy):
    return ["icacls", str(policy.protected_path.parent), "/restore",
            str(policy.acl_backup_path), "/C"]


def _remove_d_argv(policy):
    return ["icacls", str(policy.protected_path), "/remove:d", PRINCIPAL, "/T", "/C"]


OK_EN = "Successfully processed 3 files; Failed processing 0 files"


def test_restore_exitoso_no_llama_remove_d(tmp_path, monkeypatch):
    policy = _con_backup(tmp_path)
    llamadas = _fake_icacls(monkeypatch, [OK_EN])

    outcome = Enforcer(policy).revert()

    assert llamadas == [_restore_argv(policy)]
    assert outcome.ok is True
    assert outcome.respaldo_remove_d is False
    assert not policy.acl_backup_path.exists()


def test_sin_backup_usa_respaldo_remove_d(tmp_path, monkeypatch):
    policy = _policy(tmp_path)
    policy.protected_path.mkdir(parents=True)
    llamadas = _fake_icacls(monkeypatch, [OK_EN])

    outcome = Enforcer(policy).revert()

    assert llamadas == [_remove_d_argv(policy)]
    assert outcome.ok is True
    assert outcome.respaldo_remove_d is True
    assert "sin backup" in outcome.detalle


def test_restore_falla_usa_respaldo_y_conserva_backup(tmp_path, monkeypatch):
    policy = _con_backup(tmp_path)
    llamadas = _fake_icacls(monkeypatch, [subprocess.CalledProcessError(1, "icacls"), OK_EN])

    outcome = Enforcer(policy).revert()

    assert llamadas == [_restore_argv(policy), _remove_d_argv(policy)]
    assert outcome.ok is True
    assert outcome.respaldo_remove_d is True
    assert policy.acl_backup_path.exists()


@pytest.mark.parametrize("salida", [
    "Successfully processed 2 files; Failed processing 1 files",
    "Se procesaron correctamente 2 archivos; error al procesar 1 archivos",
])
def test_restore_parcial_usa_respaldo(tmp_path, monkeypatch, salida):
    policy = _con_backup(tmp_path)
    llamadas = _fake_icacls(monkeypatch, [salida, OK_EN])

    outcome = Enforcer(policy).revert()

    assert llamadas == [_restore_argv(policy), _remove_d_argv(policy)]
    assert outcome.respaldo_remove_d is True
    assert policy.acl_backup_path.exists()


@pytest.mark.parametrize("salida", [
    "Successfully processed 3 files; Failed processing 2 files",
    "Se procesaron correctamente 3 archivos; error al procesar 2 archivos",
    "Se procesaron correctamente 3 archivos; No se pudieron procesar 2 archivos",
])
def test_remove_d_con_archivos_fallidos_ok_false(tmp_path, monkeypatch, salida):
    policy = _policy(tmp_path)
    policy.protected_path.mkdir(parents=True)
    _fake_icacls(monkeypatch, [salida])

    outcome = Enforcer(policy).revert()

    assert outcome.ok is False
    assert outcome.respaldo_remove_d is True
    assert "2" in outcome.detalle


def test_restore_y_respaldo_fallan_conserva_backup(tmp_path, monkeypatch):
    policy = _con_backup(tmp_path)
    _fake_icacls(monkeypatch, [subprocess.CalledProcessError(1, "icacls"),
                               subprocess.CalledProcessError(1, "icacls")])

    outcome = Enforcer(policy).revert()

    assert outcome.ok is False
    assert policy.acl_backup_path.exists()


def test_backup_parcial_no_deniega(tmp_path, monkeypatch):
    policy = _policy(tmp_path)
    policy.protected_path.mkdir(parents=True)

    def _save_parcial(args, **kwargs):
        llamadas.append(list(args))
        if "/save" in args:
            policy.acl_backup_path.write_text("parcial", encoding="utf-8")
            return subprocess.CompletedProcess(
                args, 0, "Successfully processed 2 files; Failed processing 1 files", "")
        return subprocess.CompletedProcess(args, 0, OK_EN, "")

    llamadas = []
    monkeypatch.setattr("agent.enforcement.subprocess.run", _save_parcial)
    monkeypatch.setattr("agent.enforcement._current_principal", lambda: PRINCIPAL)
    enforcer = Enforcer(policy)

    enforcer.apply(None, "denegar_carpeta")

    assert not any("/deny" in argv for argv in llamadas)
    assert enforcer.ultimos_fallos
    assert not policy.acl_backup_path.exists()

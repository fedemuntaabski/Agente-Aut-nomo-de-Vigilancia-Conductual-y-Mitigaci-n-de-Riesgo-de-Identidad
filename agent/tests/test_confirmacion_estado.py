"""RF-10: el estado que el agente confirma a la API distingue 'ejecutado',
'sin_cambios' (nada que hacer), 'fallido' (error real) y 'parcial'
(terminar_y_denegar con una mitad aplicada y otra no).

Sin tocar el SO: psutil falseado y carpeta protegida inexistente (el deny
falla antes de llamar a icacls). Mismo patron de sys.path que agent/tests/.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import psutil  # noqa: E402
import pytest  # noqa: E402

from agent import main as agent_main  # noqa: E402
from agent.enforcement import Enforcer, EnforcementPolicy  # noqa: E402


class _FakeProc:
    pid = 77

    def __init__(self, terminate_exc=None):
        self._exc = terminate_exc

    def name(self):
        return "demo_exfil.exe"

    def terminate(self):
        if self._exc:
            raise self._exc

    def wait(self, timeout):
        pass


def _enforcer(tmp_path, procs=(), dry_run=False, protected_existe=False, monkeypatch=None):
    protected = tmp_path / "protected"
    if protected_existe:
        protected.mkdir()
    policy = EnforcementPolicy(
        process_markers=("demo_exfil",),
        protected_path=protected,
        acl_backup_path=tmp_path / "acl.txt",
        suspended_state_path=tmp_path / "suspended.json",
    )
    monkeypatch.setattr("agent.enforcement.psutil.process_iter", lambda: iter(list(procs)))
    monkeypatch.setattr("agent.enforcement.matches_process_filter", lambda *a, **k: True)
    return Enforcer(policy, dry_run=dry_run)


def _estado(enforcer, accion_id):
    actions = enforcer.apply(None, accion_id)
    return agent_main._estado_confirmacion(actions, enforcer.ultimos_fallos)


@pytest.mark.parametrize("actions,fallos,esperado", [
    (["x"], [], "ejecutado"),
    ([], [], "sin_cambios"),
    ([], ["f"], "fallido"),
    (["x"], ["f"], "parcial"),
])
def test_estado_confirmacion_puro(actions, fallos, esperado):
    assert agent_main._estado_confirmacion(actions, fallos) == esperado


def test_terminar_sin_procesos_marcados_es_sin_cambios(tmp_path, monkeypatch):
    assert _estado(_enforcer(tmp_path, monkeypatch=monkeypatch), "terminar_procesos") == "sin_cambios"


def test_terminar_proceso_ok_es_ejecutado(tmp_path, monkeypatch):
    enf = _enforcer(tmp_path, procs=[_FakeProc()], monkeypatch=monkeypatch)
    assert _estado(enf, "terminar_procesos") == "ejecutado"


def test_terminar_proceso_con_error_real_es_fallido(tmp_path, monkeypatch):
    enf = _enforcer(tmp_path, procs=[_FakeProc(psutil.AccessDenied())], monkeypatch=monkeypatch)
    assert _estado(enf, "terminar_procesos") == "fallido"


def test_terminar_proceso_que_ya_murio_no_es_fallo(tmp_path, monkeypatch):
    enf = _enforcer(tmp_path, procs=[_FakeProc(psutil.NoSuchProcess(77))], monkeypatch=monkeypatch)
    assert _estado(enf, "terminar_procesos") == "sin_cambios"


def test_deny_ya_vigente_es_sin_cambios(tmp_path, monkeypatch):
    enf = _enforcer(tmp_path, dry_run=True, protected_existe=True, monkeypatch=monkeypatch)
    assert _estado(enf, "denegar_carpeta") == "ejecutado"
    assert _estado(enf, "denegar_carpeta") == "sin_cambios"


def test_deny_fallido_es_fallido_y_sigue_fallido_tras_desistir(tmp_path, monkeypatch):
    enf = _enforcer(tmp_path, protected_existe=False, monkeypatch=monkeypatch)
    assert _estado(enf, "denegar_carpeta") == "fallido"
    assert _estado(enf, "denegar_carpeta") == "fallido"  # _deny_abandonado, sigue sin aplicarse


def test_deny_abandonado_registra_su_propio_fallo_sin_acumular(tmp_path, monkeypatch):
    enf = _enforcer(tmp_path, protected_existe=False, monkeypatch=monkeypatch)
    for i in range(3):
        assert _estado(enf, "denegar_carpeta") == "fallido"
        assert len(enf.ultimos_fallos) == 1
        assert ("(desistido)" in enf.ultimos_fallos[0]) == (i > 0)


def test_fallo_en_un_apply_no_contamina_el_siguiente(tmp_path, monkeypatch):
    procs = [_FakeProc(psutil.AccessDenied())]
    enf = _enforcer(tmp_path, procs=procs, monkeypatch=monkeypatch)
    assert _estado(enf, "terminar_procesos") == "fallido"

    procs[:] = [_FakeProc()]
    actions = enf.apply(None, "terminar_procesos")
    assert agent_main._estado_confirmacion(actions, enf.ultimos_fallos) == "ejecutado"
    assert enf.ultimos_fallos == []

    enviados = []

    class _Client:
        breaker_open = False

        def confirmar_accion(self, uid, accion_id, estado, detalle, timestamp):
            enviados.append((estado, detalle))

    agent_main._confirmar_accion(_Client(), "u1", "terminar_procesos", actions, enf.ultimos_fallos)
    assert enviados[0][0] == "ejecutado"
    assert not any("FALLO" in d for d in enviados[0][1])


def test_terminar_y_denegar_con_exito_parcial_es_parcial(tmp_path, monkeypatch):
    enf = _enforcer(tmp_path, procs=[_FakeProc()], protected_existe=False, monkeypatch=monkeypatch)
    assert _estado(enf, "terminar_y_denegar") == "parcial"


def test_confirmar_accion_manda_estado_y_causa_en_el_detalle():
    enviados = []

    class _Client:
        breaker_open = False

        def confirmar_accion(self, uid, accion_id, estado, detalle, timestamp):
            enviados.append((uid, accion_id, estado, detalle))

    agent_main._confirmar_accion(_Client(), "u1", "terminar_y_denegar",
                                 ["proceso terminado a"], ["no se pudo denegar X"])
    assert enviados == [("u1", "terminar_y_denegar", "parcial",
                         ["proceso terminado a", "FALLO: no se pudo denegar X"])]


class _FakeProcSuspendible(_FakeProc):
    def __init__(self, suspend_exc=None):
        super().__init__()
        self._suspend_exc = suspend_exc

    def status(self):
        return psutil.STATUS_RUNNING

    def exe(self):
        return "C:/fake/demo_exfil.exe"

    def suspend(self):
        if self._suspend_exc:
            raise self._suspend_exc


def test_suspender_proceso_ok_es_ejecutado(tmp_path, monkeypatch):
    enf = _enforcer(tmp_path, procs=[_FakeProcSuspendible()], monkeypatch=monkeypatch)
    assert _estado(enf, "suspender_proceso") == "ejecutado"


def test_suspender_con_error_de_psutil_es_fallido(tmp_path, monkeypatch):
    enf = _enforcer(tmp_path, procs=[_FakeProcSuspendible(psutil.AccessDenied())], monkeypatch=monkeypatch)
    assert _estado(enf, "suspender_proceso") == "fallido"


def test_suspender_con_fallo_al_guardar_estado_no_es_ejecutado(tmp_path, monkeypatch):
    # E75 C3 (M7): suspendido pero sin registro recuperable para reanudarlo.
    enf = _enforcer(tmp_path, procs=[_FakeProcSuspendible()], monkeypatch=monkeypatch)
    monkeypatch.setattr(Enforcer, "_save_suspended_state", lambda self, entradas: False)
    assert _estado(enf, "suspender_proceso") == "parcial"
    assert any("SIN registro recuperable" in f for f in enf.ultimos_fallos)


# --- E75 ronda 2 (A2): sin mapeo de respaldo nivel -> accion ------------------

@pytest.mark.parametrize("nivel", ["bajo", "alto", "critico", "extremo"])
def test_sin_accion_id_no_se_ejecuta_nada_aunque_el_nivel_sea_alto(tmp_path, monkeypatch, nivel):
    enforcer = _enforcer(tmp_path, procs=[_FakeProc()], protected_existe=True, monkeypatch=monkeypatch)
    assert enforcer.apply(nivel) == []
    assert enforcer.apply(nivel, None) == []
    assert enforcer.ultimos_fallos == []


def test_accion_id_desconocida_no_se_ejecuta(tmp_path, monkeypatch, caplog):
    enforcer = _enforcer(tmp_path, procs=[_FakeProc()], protected_existe=True, monkeypatch=monkeypatch)
    assert enforcer.apply("critico", "formatear_disco") == []
    assert "desconocida" in caplog.text

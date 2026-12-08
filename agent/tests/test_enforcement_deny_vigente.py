"""`Enforcer._deny_vigente` cuando el listado de la carpeta funciona aunque la
denegacion siga aplicada (proceso elevado con SeBackupPrivilege, como el runner
de CI): se confirma en la ACL que devuelve icacls, sin mocks de Windows."""
import subprocess

import pytest

from agent import enforcement
from agent.enforcement import ACCION_DENEGAR_CARPETA, EnforcementPolicy, Enforcer, _deny_en_acl

PRINCIPAL = "PC-DEMO\\lucia"


def _salida(tmp_path, *aces):
    ruta = str(tmp_path)
    lineas = [f"{ruta} {aces[0]}"] + [" " * (len(ruta) + 1) + a for a in aces[1:]]
    return "\n".join(lineas) + "\n\nSe procesaron correctamente 1 archivos; error al procesar 0 archivos\n"


def _icacls(monkeypatch, stdout=None, exc=None, rc=0):
    llamadas = []

    def _run(args, **kwargs):
        llamadas.append(args)
        if exc is not None:
            raise exc
        return subprocess.CompletedProcess(args, rc, stdout, "")
    monkeypatch.setattr("agent.enforcement.subprocess.run", _run)
    return llamadas


@pytest.mark.parametrize("ace", ["PC-DEMO\\lucia:(OI)(CI)(N)", "pc-demo\\LUCIA:(OI)(CI)(N)", "PC-DEMO\\lucia:(DENY)(W)"])
def test_deny_en_acl_reconoce_la_denegacion(tmp_path, monkeypatch, ace):
    _icacls(monkeypatch, _salida(tmp_path, ace, "NT AUTHORITY\\SYSTEM:(I)(OI)(CI)(F)", "PC-DEMO\\lucia:(I)(OI)(CI)(F)"))
    assert _deny_en_acl(tmp_path, PRINCIPAL)


@pytest.mark.parametrize("aces", [
    ("NT AUTHORITY\\SYSTEM:(I)(OI)(CI)(F)", "PC-DEMO\\lucia:(I)(OI)(CI)(F)"),
    ("PC-DEMO\\otro:(OI)(CI)(N)", "PC-DEMO\\lucia:(I)(OI)(CI)(F)"),
])
def test_deny_en_acl_sin_denegacion_del_usuario(tmp_path, monkeypatch, aces):
    _icacls(monkeypatch, _salida(tmp_path, *aces))
    assert not _deny_en_acl(tmp_path, PRINCIPAL)


@pytest.mark.parametrize("kwargs", [{"exc": OSError("sin icacls")}, {"exc": subprocess.TimeoutExpired("icacls", 30)},
                                    {"stdout": "", "rc": 5}, {"stdout": None}])
def test_deny_en_acl_ante_error_responde_false(tmp_path, monkeypatch, kwargs):
    _icacls(monkeypatch, **kwargs)
    assert not _deny_en_acl(tmp_path, PRINCIPAL)


def _enforcer(tmp_path):
    protegida = tmp_path / "confidencial"
    protegida.mkdir()
    policy = EnforcementPolicy(process_markers=(), protected_path=protegida,
                               acl_backup_path=tmp_path / "acl_backup.txt",
                               suspended_state_path=tmp_path / "suspendidos.json")
    enforcer = Enforcer(policy)
    enforcer._path_denied = True  # una denegacion previa de este proceso
    return enforcer, protegida


def test_listado_ok_pero_acl_con_denegacion_sigue_vigente(tmp_path, monkeypatch):
    enforcer, protegida = _enforcer(tmp_path)
    monkeypatch.setattr("agent.enforcement._current_principal", lambda: PRINCIPAL)
    llamadas = _icacls(monkeypatch, _salida(protegida, "PC-DEMO\\lucia:(OI)(CI)(N)"))
    assert enforcer.apply("critico", ACCION_DENEGAR_CARPETA) == []
    assert llamadas == [["icacls", str(protegida)]]  # solo la consulta: no se vuelve a denegar
    assert enforcer._path_denied


def test_listado_ok_y_acl_sin_denegacion_vuelve_a_denegar(tmp_path, monkeypatch):
    enforcer, protegida = _enforcer(tmp_path)
    monkeypatch.setattr("agent.enforcement._current_principal", lambda: PRINCIPAL)
    _icacls(monkeypatch, _salida(protegida, "PC-DEMO\\lucia:(I)(OI)(CI)(F)"))
    assert not enforcer._deny_vigente()
    assert not enforcer._path_denied


def test_listado_denegado_no_consulta_la_acl(tmp_path, monkeypatch):
    enforcer, _ = _enforcer(tmp_path)
    llamadas = _icacls(monkeypatch, "")

    def _denegado(path):
        raise PermissionError(path)
    monkeypatch.setattr(enforcement.os, "scandir", _denegado)
    assert enforcer._deny_vigente()
    assert llamadas == []

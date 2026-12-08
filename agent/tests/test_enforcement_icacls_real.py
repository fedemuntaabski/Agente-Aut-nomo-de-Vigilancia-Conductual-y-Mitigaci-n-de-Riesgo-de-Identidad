"""Mitigación de carpeta con `icacls` real (sin mocks): solo en Windows.

El resto de la suite simula `icacls`. Acá el Enforcer deniega de verdad una
carpeta temporal, se comprueba que el acceso falla, se revierte y la ACL tiene
que quedar idéntica a la previa (`icacls /save` antes y después). Cubre los dos
caminos de `revert`: `/restore` desde el backup y el respaldo `/remove:d`.
"""
import subprocess
import sys
from pathlib import Path

import pytest

from agent.enforcement import ACCION_DENEGAR_CARPETA, EnforcementPolicy, Enforcer

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="icacls real solo existe en Windows")


def _acl(carpeta: Path, destino: Path) -> bytes:
    subprocess.run(["icacls", str(carpeta), "/save", str(destino), "/T", "/C"], check=True, capture_output=True)
    return destino.read_bytes()


@pytest.fixture
def entorno(tmp_path):
    protegida = tmp_path / "confidencial"
    (protegida / "sub").mkdir(parents=True)
    (protegida / "x.txt").write_text("dato", encoding="utf-8")
    (protegida / "sub" / "y.txt").write_text("otro", encoding="utf-8")
    # ACL normal, heredada del padre (la de una carpeta de DEMO_ROOT). En el
    # runner de GitHub el tmp de pytest tiene ACEs explicitas sin herencia
    # automatica (sin "AI"): la propagacion de icacls /deny las convierte en
    # heredadas y la ACL final ya no es identica a la previa aunque los permisos
    # sean los mismos, y tras un /restore una ACE explicita de permiso le gana a
    # la denegacion heredada. Eso es del entorno, no del agente.
    subprocess.run(["icacls", str(protegida), "/reset", "/T", "/C"], check=True, capture_output=True)
    policy = EnforcementPolicy(process_markers=(), protected_path=protegida,
                               acl_backup_path=tmp_path / "acl_backup.txt",
                               suspended_state_path=tmp_path / "suspendidos.json")
    antes = _acl(protegida, tmp_path / "antes.txt")
    yield policy, antes, tmp_path
    # Si una asercion falla con la carpeta denegada, que tmp_path se pueda borrar.
    subprocess.run(["icacls", str(protegida), "/reset", "/T", "/C"], capture_output=True)


def _sin_acceso(protegida: Path) -> bool:
    try:
        (protegida / "x.txt").read_text(encoding="utf-8")
    except PermissionError:
        return True
    return False


def _privilegios() -> str:
    """Diagnostico para el mensaje de una asercion fallida."""
    salida = subprocess.run(["whoami", "/priv"], capture_output=True, text=True)
    return salida.stdout

def _elevado() -> bool:
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def test_deniega_y_revierte_con_backup(entorno):
    """Con privilegios (SeRestorePrivilege, proceso elevado: el runner de CI) el
    `/restore` del backup es exacto. Sin elevar, `icacls /restore` sale con 1300
    (ERROR_NOT_ALL_ASSIGNED) y el agente cae al respaldo `/remove:d`."""
    policy, antes, tmp = entorno
    enforcer = Enforcer(policy)

    assert enforcer.apply("critico", ACCION_DENEGAR_CARPETA) == [f"acceso denegado a {policy.protected_path}"]
    assert enforcer.ultimos_fallos == []
    assert _sin_acceso(policy.protected_path)
    # idempotente: sigue vigente (tambien elevado, donde el listado saltea la DACL)
    assert enforcer.apply("critico", ACCION_DENEGAR_CARPETA) == [], _privilegios()

    outcome = enforcer.revert()
    assert outcome.ok, outcome
    if _elevado():
        assert not outcome.respaldo_remove_d, outcome
        assert not policy.acl_backup_path.exists()  # el proximo deny regraba la linea de base
    else:
        assert outcome.respaldo_remove_d and "1300" in outcome.detalle, outcome
        assert policy.acl_backup_path.exists()  # se conserva para restaurar a mano
    assert not _sin_acceso(policy.protected_path)
    assert (policy.protected_path / "sub" / "y.txt").read_text(encoding="utf-8") == "otro"
    assert _acl(policy.protected_path, tmp / "despues.txt") == antes


def test_sin_backup_revierte_con_remove_d(entorno):
    policy, antes, tmp = entorno
    enforcer = Enforcer(policy)
    enforcer.apply("critico", ACCION_DENEGAR_CARPETA)
    assert _sin_acceso(policy.protected_path)
    policy.acl_backup_path.unlink()

    outcome = enforcer.revert()
    assert outcome.ok and outcome.respaldo_remove_d, outcome
    assert "sin backup" in outcome.detalle
    assert not _sin_acceso(policy.protected_path)
    # Sin denegaciones previas del usuario, /remove:d tambien deja la ACL como estaba.
    assert _acl(policy.protected_path, tmp / "despues.txt") == antes


def test_tras_revertir_puede_volver_a_denegar(entorno):
    policy, _, _ = entorno
    enforcer = Enforcer(policy)
    enforcer.apply("critico", ACCION_DENEGAR_CARPETA)
    assert enforcer.revert().ok
    assert enforcer.apply("critico", ACCION_DENEGAR_CARPETA) == [f"acceso denegado a {policy.protected_path}"]
    assert _sin_acceso(policy.protected_path)
    assert enforcer.revert().ok

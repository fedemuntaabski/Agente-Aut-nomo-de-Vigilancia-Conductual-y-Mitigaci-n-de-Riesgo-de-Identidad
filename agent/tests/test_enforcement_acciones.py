"""Decision y ejecucion de acciones del Enforcer sin tocar el SO: icacls se
reemplaza por un registro de llamadas (`_run_icacls` falso) y los procesos son
dobles de psutil. Verifica que cada accion_id dispare lo que corresponde, el
fallback por nivel, la idempotencia/desistimiento de la denegacion, y el
manejo de errores al terminar, suspender y reanudar procesos."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import psutil  # noqa: E402
import pytest  # noqa: E402

from agent import enforcement as enf  # noqa: E402
from agent.enforcement import Enforcer, EnforcementPolicy  # noqa: E402


@pytest.fixture
def policy(tmp_path):
    p = EnforcementPolicy(
        process_markers=("demo_exfil",),
        protected_path=tmp_path / "protected",
        acl_backup_path=tmp_path / "backup" / "acl.txt",
        suspended_state_path=tmp_path / "suspended.json",
    )
    p.protected_path.mkdir()
    return p


@pytest.fixture
def icacls(monkeypatch):
    """Registra cada invocacion; `fallar` es un set de subcomandos que levantan."""
    llamadas, fallar = [], set()

    def _run(args):
        llamadas.append(args)
        if args[1] in fallar:
            raise subprocess.CalledProcessError(1, "icacls")
        if args[1] == "/save":
            Path(args[2]).write_text("acl", encoding="utf-8")
    monkeypatch.setattr(enf, "_run_icacls", _run)
    return llamadas, fallar


class _Proc:
    def __init__(self, pid=10, name="demo_exfil.exe", exe="C:\\demo_exfil.exe", status=psutil.STATUS_RUNNING,
                 falla=None, wait_timeout=False):
        self.pid = pid
        self._name, self._exe, self._status = name, exe, status
        self._falla = falla
        self._wait_timeout = wait_timeout
        self.hechos = []

    def name(self):
        return self._name

    def exe(self):
        if self._exe is None:
            raise psutil.AccessDenied(self.pid)
        return self._exe

    def status(self):
        return self._status

    def _accion(self, nombre):
        if self._falla:
            raise self._falla
        self.hechos.append(nombre)

    def terminate(self):
        self._accion("terminate")

    def wait(self, timeout):
        if self._wait_timeout:
            raise psutil.TimeoutExpired(timeout)

    def kill(self):
        self.hechos.append("kill")

    def suspend(self):
        self._accion("suspend")

    def resume(self):
        self._accion("resume")


@pytest.fixture
def procesos(monkeypatch):
    lista = []
    monkeypatch.setattr(enf.psutil, "process_iter", lambda: iter(lista))
    monkeypatch.setattr(enf, "matches_process_filter", lambda proc, *a: "demo_exfil" in proc.name())
    return lista


# ---------- dispatch ----------

@pytest.mark.parametrize("accion, esperado", [
    ("alertar", []), ("notificar_admin", []), ("accion_inventada", []),
    ("terminar_procesos", ["T"]), ("denegar_carpeta", ["D"]),
    ("terminar_y_denegar", ["T", "D"]), ("suspender_proceso", ["S"]),
])
def test_apply_por_accion_id(policy, monkeypatch, accion, esperado):
    e = Enforcer(policy)
    monkeypatch.setattr(e, "_do_terminate", lambda: ["T"])
    monkeypatch.setattr(e, "_do_deny", lambda: ["D"])
    monkeypatch.setattr(e, "_do_suspend", lambda: ["S"])
    assert e.apply("critico", accion) == esperado  # accion_id manda sobre el nivel


@pytest.mark.parametrize("nivel, esperado", [
    ("bajo", []), ("medio", []), ("alto", ["T"]), ("critico", ["T", "D"]), ("nivel_raro", []), (None, []),
])
def test_apply_fallback_por_nivel_sin_accion_id(policy, monkeypatch, nivel, esperado):
    e = Enforcer(policy)
    monkeypatch.setattr(e, "_do_terminate", lambda: ["T"])
    monkeypatch.setattr(e, "_do_deny", lambda: ["D"])
    assert e.apply(nivel, None) == esperado


# ---------- denegar carpeta / revertir ----------

def test_denegar_real_hace_backup_y_deny_una_sola_vez(policy, icacls, monkeypatch):
    llamadas, _ = icacls
    monkeypatch.setattr(enf.os, "scandir", lambda p: (_ for _ in ()).throw(PermissionError("denegado")))
    e = Enforcer(policy)
    assert e.apply(None, "denegar_carpeta") == [f"acceso denegado a {policy.protected_path}"]
    assert [a[1] for a in llamadas] == ["/save", "/deny"]
    assert e.dry_run is False
    assert e.apply(None, "denegar_carpeta") == []  # sigue vigente: idempotente
    assert len(llamadas) == 2 and e.ultimos_fallos == []


def test_denegar_se_reaplica_si_otro_proceso_la_revirtio(policy, icacls):
    llamadas, _ = icacls
    e = Enforcer(policy)
    e.apply(None, "denegar_carpeta")
    # la carpeta vuelve a ser legible (--revert en otro proceso): se reaplica sin backup nuevo
    assert e.apply(None, "denegar_carpeta") == [f"acceso denegado a {policy.protected_path}"]
    assert [a[1] for a in llamadas] == ["/save", "/deny", "/deny"]


def test_deny_vigente_ante_oserror_se_asume_vigente(policy, icacls, monkeypatch):
    e = Enforcer(policy)
    e.apply(None, "denegar_carpeta")
    monkeypatch.setattr(enf.os, "scandir", lambda p: (_ for _ in ()).throw(OSError("red")))
    assert e._deny_vigente() is True


@pytest.mark.parametrize("falla", ["/save", "/deny"])
def test_denegar_fallida_se_reporta_y_luego_desiste(policy, icacls, falla):
    llamadas, fallar = icacls
    fallar.add(falla)
    e = Enforcer(policy)
    assert e.apply(None, "denegar_carpeta") == []
    assert e.ultimos_fallos == [f"no se pudo denegar {policy.protected_path}"]
    n = len(llamadas)
    assert e.apply(None, "denegar_carpeta") == []
    assert e.ultimos_fallos == [f"no se pudo denegar {policy.protected_path} (desistido)"]
    assert len(llamadas) == n  # no reintenta icacls


def test_denegar_carpeta_inexistente_falla(policy, icacls):
    policy.protected_path.rmdir()
    e = Enforcer(policy)
    assert e.apply(None, "denegar_carpeta") == []
    assert icacls[0] == []


def test_backup_existente_no_se_regraba(policy, icacls):
    llamadas, _ = icacls
    policy.acl_backup_path.parent.mkdir(parents=True)
    policy.acl_backup_path.write_text("linea de base", encoding="utf-8")
    Enforcer(policy).apply(None, "denegar_carpeta")
    assert [a[1] for a in llamadas] == ["/deny"]
    assert policy.acl_backup_path.read_text(encoding="utf-8") == "linea de base"


def test_dry_run_no_llama_icacls(policy, icacls):
    e = Enforcer(policy, dry_run=True)
    assert e.apply(None, "denegar_carpeta") == [f"acceso denegado a {policy.protected_path}"]
    assert e._deny_vigente() is True
    out = e.revert()
    assert out.ok and out.actions == [f"[dry-run] restaurar acceso en {policy.protected_path}"]
    assert icacls[0] == []


def test_revert_real_restaura_y_descarta_backup(policy, icacls):
    llamadas, _ = icacls
    e = Enforcer(policy)
    e.apply(None, "denegar_carpeta")
    out = e.revert()
    assert out.ok
    assert out.actions == [f"acceso restaurado en {policy.protected_path}", "backup de ACL descartado (acl.txt)"]
    assert llamadas[-1][1] == "/remove:d"
    assert not policy.acl_backup_path.exists()


def test_descartar_backup_que_no_se_puede_borrar(policy, monkeypatch):
    policy.acl_backup_path.parent.mkdir(parents=True)
    policy.acl_backup_path.write_text("x", encoding="utf-8")
    monkeypatch.setattr(Path, "unlink", lambda self: (_ for _ in ()).throw(OSError("en uso")))
    assert Enforcer(policy)._descartar_backup_acl() is False


# ---------- terminar ----------

def test_terminar_mata_si_no_responde_y_omite_no_marcados(policy, procesos):
    lento = _Proc(pid=1, wait_timeout=True)
    ajeno = _Proc(pid=2, name="notepad.exe")
    procesos.extend([lento, ajeno])
    acciones = Enforcer(policy).apply(None, "terminar_procesos")
    assert lento.hechos == ["terminate", "kill"] and ajeno.hechos == []
    assert acciones == ["proceso terminado demo_exfil.exe (pid=1) - no reversible"]


@pytest.mark.parametrize("falla, registra", [
    (psutil.AccessDenied(1), True), (psutil.NoSuchProcess(1), False), (psutil.Error("raro"), True),
])
def test_terminar_registra_fallos_reales(policy, procesos, falla, registra):
    procesos.append(_Proc(pid=1, falla=falla))
    e = Enforcer(policy)
    assert e.apply(None, "terminar_procesos") == []
    assert bool(e.ultimos_fallos) is registra


def test_terminar_dry_run(policy, procesos):
    p = _Proc(pid=1)
    procesos.append(p)
    assert Enforcer(policy, dry_run=True).apply(None, "terminar_procesos") == [
        "[dry-run] terminar demo_exfil.exe (pid=1)"]
    assert p.hechos == []


# ---------- suspender / reanudar ----------

def test_suspender_persiste_estado_y_salta_ya_suspendidos(policy, procesos):
    activo = _Proc(pid=1)
    sin_exe = _Proc(pid=2, exe=None)
    ya_parado = _Proc(pid=3, status=psutil.STATUS_STOPPED)
    procesos.extend([activo, sin_exe, ya_parado])
    acciones = Enforcer(policy).apply(None, "suspender_proceso")
    assert acciones == ["proceso suspendido demo_exfil.exe (pid=1)", "proceso suspendido demo_exfil.exe (pid=2)"]
    assert ya_parado.hechos == []
    estado = json.loads(policy.suspended_state_path.read_text(encoding="utf-8"))
    assert [e["exe"] for e in estado] == ["C:\\demo_exfil.exe", "demo_exfil.exe"]  # sin exe -> nombre


@pytest.mark.parametrize("falla", [psutil.AccessDenied(1), psutil.Error("raro")])
def test_suspender_con_error_no_persiste(policy, procesos, falla):
    procesos.append(_Proc(pid=1, falla=falla))
    e = Enforcer(policy)
    assert e.apply(None, "suspender_proceso") == []
    assert e.ultimos_fallos and not policy.suspended_state_path.exists()


def test_suspender_dry_run(policy, procesos):
    procesos.append(_Proc(pid=1))
    assert Enforcer(policy, dry_run=True).apply(None, "suspender_proceso") == [
        "[dry-run] suspender demo_exfil.exe (pid=1)"]


def test_estado_suspendidos_corrupto_se_trata_como_vacio(policy):
    policy.suspended_state_path.write_text("{no es json", encoding="utf-8")
    assert Enforcer(policy)._load_suspended_state() == []


def test_reanudar_procesos_registrados(policy, monkeypatch):
    policy.suspended_state_path.write_text(json.dumps(
        [{"exe": "C:\\demo_exfil.exe"}, {"exe": "C:\\ya_no_existe.exe"}]), encoding="utf-8")
    parado = _Proc(pid=1, status=psutil.STATUS_STOPPED)
    corriendo = _Proc(pid=2, status=psutil.STATUS_RUNNING)
    otro_exe = _Proc(pid=3, exe=None, name="otro.exe", status=psutil.STATUS_STOPPED)
    monkeypatch.setattr(enf.psutil, "process_iter", lambda: iter([corriendo, otro_exe, parado]))
    out = Enforcer(policy).resume_suspended_processes()
    assert out.ok and out.actions == ["proceso reanudado demo_exfil.exe (pid=1)"]
    assert parado.hechos == ["resume"]
    pendientes = json.loads(policy.suspended_state_path.read_text(encoding="utf-8"))
    assert pendientes == [{"exe": "C:\\ya_no_existe.exe"}]


def test_reanudar_dry_run_no_toca_estado(policy, monkeypatch):
    contenido = json.dumps([{"exe": "C:\\demo_exfil.exe"}])
    policy.suspended_state_path.write_text(contenido, encoding="utf-8")
    parado = _Proc(pid=1, status=psutil.STATUS_STOPPED)
    monkeypatch.setattr(enf.psutil, "process_iter", lambda: iter([parado]))
    out = Enforcer(policy, dry_run=True).resume_suspended_processes()
    assert out.actions == ["[dry-run] reanudar demo_exfil.exe (pid=1)"] and parado.hechos == []
    assert policy.suspended_state_path.read_text(encoding="utf-8") == contenido


def test_reanudar_con_errores(policy, monkeypatch):
    policy.suspended_state_path.write_text(json.dumps([{"exe": "C:\\demo_exfil.exe"}]), encoding="utf-8")
    desaparecido = _Proc(pid=1, status=psutil.STATUS_STOPPED, falla=psutil.NoSuchProcess(1))
    trabado = _Proc(pid=2, status=psutil.STATUS_STOPPED, falla=psutil.AccessDenied(2))
    monkeypatch.setattr(enf.psutil, "process_iter", lambda: iter([desaparecido, trabado]))
    out = Enforcer(policy).resume_suspended_processes()
    assert out.ok is False and out.actions == []
    assert json.loads(policy.suspended_state_path.read_text(encoding="utf-8")) == [{"exe": "C:\\demo_exfil.exe"}]

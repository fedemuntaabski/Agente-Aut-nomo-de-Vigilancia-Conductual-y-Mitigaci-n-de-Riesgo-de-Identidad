"""Params opcionales del evento: carpeta, process en conexiones, padre. Tolerantes a su ausencia."""
from types import SimpleNamespace

import psutil
import pytest

from agent import collectors as c
from agent.collectors import FileSystemCollector, NetworkCollector, ProcessCollector
from agent.config import DEMO_ROOT, etiqueta_carpeta


class Proc:
    def __init__(self, pid, nombre, padre=None, error=None):
        self.pid, self._n, self._p, self._e = pid, nombre, padre, error

    def name(self):
        return self._n

    def parent(self):
        if self._e:
            raise self._e
        return self._p


def test_etiqueta_es_relativa_a_demo_root():
    assert etiqueta_carpeta(DEMO_ROOT / "confidencial") == "confidencial"
    assert etiqueta_carpeta(DEMO_ROOT) == "."


def test_carpeta_opcional_en_archivos(tmp_path):
    con = FileSystemCollector(tmp_path, "confidencial")
    sin = FileSystemCollector(tmp_path)
    (tmp_path / "a.txt").write_text("x")
    assert con.poll()[0].params == {"file": "a.txt", "carpeta": "confidencial"}
    assert sin.poll()[0].params == {"file": "a.txt"}


def test_padre_en_proceso_iniciado():
    col = ProcessCollector((), [])
    s = col.poll([Proc(10, "cmd.exe", Proc(1, "explorer.exe"))])
    assert s[0].params == {"process": "cmd.exe", "padre": "explorer.exe"}


@pytest.mark.parametrize("error", [psutil.NoSuchProcess(10), psutil.AccessDenied(10), OSError(87, "x")])
def test_padre_tolerante(error):
    col = ProcessCollector((), [])
    assert col.poll([Proc(10, "cmd.exe", error=error)])[0].params == {"process": "cmd.exe"}


def test_padre_sin_padre():
    assert ProcessCollector((), []).poll([Proc(10, "cmd.exe")])[0].params == {"process": "cmd.exe"}


def test_padre_en_coalescencia():
    col = ProcessCollector((), [], coalesce_names=("brave.exe",))
    s = col.poll([Proc(10, "brave.exe", Proc(1, "explorer.exe"))])
    assert s[0].params == {"process": "brave.exe", "padre": "explorer.exe"}


def test_process_en_conexion(monkeypatch):
    col = NetworkCollector((), [])
    monkeypatch.setattr(col, "_snapshot", lambda p: {(7, "1.1.1.1", 443)})
    monkeypatch.setattr(c.psutil, "Process", lambda pid: SimpleNamespace(name=lambda: "curl.exe"))
    assert col.poll([])[0].params == {"pid": "7", "ip_remota": "1.1.1.1", "puerto_remoto": "443", "process": "curl.exe"}


def test_conexion_con_proceso_terminado(monkeypatch):
    col = NetworkCollector((), [])
    monkeypatch.setattr(col, "_snapshot", lambda p: {(7, "1.1.1.1", 443)})

    def falla(pid):
        raise psutil.NoSuchProcess(pid)
    monkeypatch.setattr(c.psutil, "Process", falla)
    assert "process" not in col.poll([])[0].params


# --- 3d: archivos abiertos por el proceso de la conexion ---------------------------------------------------------

def _con_archivos(monkeypatch, rutas):
    class P:
        def __init__(self, pid):
            pass

        def open_files(self):
            return [SimpleNamespace(path=str(r)) for r in rutas]

        def name(self):
            return "python.exe"

        def net_connections(self, kind="inet"):
            return [SimpleNamespace(status=psutil.CONN_ESTABLISHED, raddr=SimpleNamespace(ip="1.1.1.1", port=443))]
    monkeypatch.setattr(c.psutil, "Process", P)


def test_archivos_abiertos_solo_bajo_la_raiz_con_antiguedad(tmp_path, monkeypatch):
    import datetime as dt
    dentro, fuera = tmp_path / "raiz" / "sueldos.xlsx", tmp_path / "otro.txt"
    dentro.parent.mkdir()
    dentro.write_text("x")
    fuera.write_text("y")
    _con_archivos(monkeypatch, [dentro, fuera, tmp_path / "raiz" / "borrado.txt"])
    manana = dt.date.today() + dt.timedelta(days=2)
    assert c.archivos_abiertos(1, tmp_path / "raiz", hoy=manana) == [{"file": "sueldos.xlsx", "dias": 2}]
    assert c.archivos_abiertos(1, None) == []


def test_archivos_abiertos_tolera_acceso_denegado(monkeypatch, tmp_path):
    class P:
        def __init__(self, pid):
            raise psutil.AccessDenied(pid)
    monkeypatch.setattr(c.psutil, "Process", P)
    assert c.archivos_abiertos(1, tmp_path) == []


def test_conexion_lleva_archivos_abiertos_solo_si_hay(tmp_path, monkeypatch):
    archivo = tmp_path / "a.txt"
    archivo.write_text("x")
    _con_archivos(monkeypatch, [archivo])
    monkeypatch.setattr(c, "matches_process_filter", lambda *a, **k: True)
    col = NetworkCollector(("demo_exfil",), [], raiz=tmp_path)
    s = col.poll([Proc(7, "python.exe")])
    assert s[0].params["archivos_abiertos"] == [{"file": "a.txt", "dias": 0}]
    sin_raiz = NetworkCollector(("demo_exfil",), [])
    sin_raiz._known = set()
    assert "archivos_abiertos" not in sin_raiz.poll([Proc(7, "python.exe")])[0].params

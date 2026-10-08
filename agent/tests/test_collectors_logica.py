"""Logica de los colectores del agente sin depender del SO: debouncer, cambios
de archivos sobre una carpeta temporal (alta, modificacion, renombre, baja,
carpeta denegada), procesos y conexiones con dobles de psutil, y los
proveedores de hora/pais/isLocalIP simulados para la demo."""
import os
import socket
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import psutil  # noqa: E402
import pytest  # noqa: E402

from agent import collectors as c  # noqa: E402


class _Proc:
    def __init__(self, pid, name, falla=None):
        self.pid = pid
        self._name = name
        self._falla = falla

    def name(self):
        if self._falla:
            raise self._falla
        return self._name


def _sig(clave="k", tipo=c.FILE_WRITTEN):
    return c.Signal(tipo, {}, clave)


# ---------- Debouncer ----------

def test_debouncer_colapsa_repetidos_dentro_de_la_ventana(monkeypatch):
    reloj = [100.0]
    monkeypatch.setattr(c.time, "monotonic", lambda: reloj[0])
    d = c.Debouncer(window_sec=5, max_events_per_minute=100)
    assert d.allow(_sig("a")) is True
    reloj[0] = 104.9
    assert d.allow(_sig("a")) is False
    assert d.allow(_sig("b")) is True  # otra clave pasa
    reloj[0] = 105.1
    assert d.allow(_sig("a")) is True


def test_debouncer_tope_por_minuto(monkeypatch):
    reloj = [0.0]
    monkeypatch.setattr(c.time, "monotonic", lambda: reloj[0])
    d = c.Debouncer(window_sec=0, max_events_per_minute=3)
    assert [d.allow(_sig(str(i))) for i in range(4)] == [True, True, True, False]
    reloj[0] = 60.5  # los anteriores salen de la ventana de 60 s
    assert d.allow(_sig("nuevo")) is True


# ---------- FileSystemCollector ----------

def _tipos(signals):
    return sorted((s.event_type, s.params.get("file"), s.params.get("anterior")) for s in signals)


def test_filesystem_alta_modificacion_renombre_y_baja(tmp_path):
    (tmp_path / "a.txt").write_text("aaa")
    (tmp_path / "b.txt").write_text("bb")
    (tmp_path / "sub").mkdir()  # las carpetas se ignoran
    col = c.FileSystemCollector(tmp_path)
    assert col.poll() == []

    (tmp_path / "nuevo.txt").write_text("1234567")
    (tmp_path / "b.txt").write_text("bb modificado")
    os.utime(tmp_path / "b.txt", ns=(1, 1))
    assert _tipos(col.poll()) == [(c.FILE_CREATED, "nuevo.txt", None), (c.FILE_WRITTEN, "b.txt", None)]

    (tmp_path / "a.txt").rename(tmp_path / "a_renombrado.txt")  # mismo tamaño -> renombre
    (tmp_path / "nuevo.txt").unlink()
    assert _tipos(col.poll()) == [(c.FILE_DELETED, "nuevo.txt", None),
                                  (c.FILE_RENAMED, "a_renombrado.txt", "a.txt")]


def test_filesystem_alta_y_baja_de_distinto_tamano_no_es_renombre(tmp_path):
    (tmp_path / "viejo.txt").write_text("x")
    col = c.FileSystemCollector(tmp_path)
    (tmp_path / "viejo.txt").unlink()
    (tmp_path / "otro.txt").write_text("mucho mas largo")
    assert _tipos(col.poll()) == [(c.FILE_CREATED, "otro.txt", None), (c.FILE_DELETED, "viejo.txt", None)]


def test_filesystem_carpeta_denegada_reporta_una_vez_y_se_recupera(tmp_path, monkeypatch, caplog):
    col = c.FileSystemCollector(tmp_path)
    real = os.scandir
    monkeypatch.setattr(c.os, "scandir", lambda p: (_ for _ in ()).throw(PermissionError("denegado")))
    with caplog.at_level("ERROR", logger="agent.collectors"):
        assert col.poll() == [] and col.poll() == []
    assert sum("Sin acceso" in r.message for r in caplog.records) == 1
    monkeypatch.setattr(c.os, "scandir", lambda p: (_ for _ in ()).throw(OSError("disco")))
    assert col.poll() == []  # sigue inaccesible, no vuelve a loguear
    monkeypatch.setattr(c.os, "scandir", real)
    (tmp_path / "x.txt").write_text("x")
    assert _tipos(col.poll()) == [(c.FILE_CREATED, "x.txt", None)]


@pytest.mark.parametrize("exc", [PermissionError("denegado"), OSError("no existe")])
def test_filesystem_inaccesible_al_arrancar_no_crashea(tmp_path, monkeypatch, exc):
    def _falla(p):
        raise exc
    monkeypatch.setattr(c.os, "scandir", _falla)
    col = c.FileSystemCollector(tmp_path)
    assert col.poll() == []


def test_filesystem_ignora_archivo_que_no_se_puede_leer(tmp_path, monkeypatch):
    class _Entrada:
        name, path = "roto.txt", "roto.txt"

        def is_file(self):
            return True

        def stat(self):
            raise OSError("bloqueado")
    monkeypatch.setattr(c.os, "scandir", lambda p: [_Entrada()])
    assert c.FileSystemCollector(tmp_path)._known == {}


# ---------- procesos y red ----------

def test_process_y_app_collector_ignoran_procesos_inaccesibles():
    procesos = [_Proc(1, "7z.exe"), _Proc(2, "x", falla=psutil.AccessDenied(2)), _Proc(3, "y", falla=OSError(87, "x"))]
    assert c.ProcessCollector((), procesos)._known == {1: "7z.exe"}
    assert c.AppAccessCollector(("7z.exe",), procesos)._known == {1: "7z.exe"}


def test_app_collector_emite_inicio_y_fin_con_categoria():
    col = c.AppAccessCollector(("rclone.exe",), [])
    inicio = col.poll([_Proc(9, "rclone.exe"), _Proc(10, "notepad.exe")])
    assert [(s.event_type, s.params) for s in inicio] == [
        (c.PROCESS_STARTED, {"process": "rclone.exe", "categoria": "app_vigilada"})]
    fin = col.poll([])
    assert [s.event_type for s in fin] == [c.PROCESS_ENDED]


class _ProcRed:
    def __init__(self, pid):
        self.pid = pid

    def net_connections(self, kind):
        if self.pid == 666:
            raise psutil.AccessDenied(self.pid)
        return [SimpleNamespace(status=psutil.CONN_ESTABLISHED, raddr=SimpleNamespace(ip="8.8.8.8", port=443)),
                SimpleNamespace(status=psutil.CONN_ESTABLISHED, raddr=())]


def test_network_collector_solo_emite_conexiones_nuevas(monkeypatch):
    activos = {5}
    monkeypatch.setattr(c, "matches_process_filter", lambda proc, *a: proc.pid in activos)
    monkeypatch.setattr(c.psutil, "Process", _ProcRed)
    col = c.NetworkCollector(("demo",), [_Proc(5, "p"), _Proc(666, "p")])
    assert col.poll([_Proc(5, "p")]) == []  # ya conocida al arrancar
    activos.update({7, 666})  # 666 no deja leer sus conexiones
    (s,) = col.poll([_Proc(5, "p"), _Proc(7, "p"), _Proc(666, "p")])
    assert s.event_type == c.NETWORK_CONNECTION
    assert s.params == {"pid": "7", "ip_remota": "8.8.8.8", "puerto_remoto": "443"}


def test_network_collector_tolera_errores(monkeypatch):
    def _filtro_falla(proc, *a):
        raise psutil.ZombieProcess(proc.pid)
    monkeypatch.setattr(c, "matches_process_filter", _filtro_falla)
    col = c.NetworkCollector(("demo",), [_Proc(5, "p")])
    assert col._known == set()
    monkeypatch.setattr(col, "_snapshot", lambda p: (_ for _ in ()).throw(psutil.Error("x")))
    assert col.poll([]) == []


# ---------- hora, pais e isLocalIP declarados ----------

def test_base_simulada_fija_la_hora_argentina():
    ahora = datetime(2026, 10, 8, 15, 42, 10, 5, tzinfo=timezone.utc)
    assert c.base_simulada(3, ahora) == datetime(2026, 10, 8, 6, 0, tzinfo=timezone.utc)
    assert c.base_simulada(22, ahora).hour == 1  # 22 ART = 01 UTC
    with pytest.raises(ValueError):
        c.base_simulada(24, ahora)


def test_time_provider_real_y_simulado(monkeypatch):
    assert c.time_provider(None) is c._reloj_real
    reloj = [datetime(2026, 10, 8, 15, 30, tzinfo=timezone.utc)]
    monkeypatch.setattr(c, "_reloj_real", lambda: reloj[0])
    prov = c.time_provider(3)
    assert prov() == datetime(2026, 10, 8, 6, 0, tzinfo=timezone.utc)
    reloj[0] += timedelta(minutes=7, seconds=5)  # los minutos siguen corriendo
    assert prov() == datetime(2026, 10, 8, 6, 7, 5, tzinfo=timezone.utc)


def test_resolve_country(tmp_path, monkeypatch):
    archivo = tmp_path / "pais.txt"
    assert c.resolve_country("AR", archivo) == "AR"  # sin override
    archivo.write_text(" br \n", encoding="utf-8")
    assert c.resolve_country("AR", archivo) == "BR"
    archivo.write_text("x", encoding="utf-8")
    assert c.resolve_country("AR", archivo) == "AR"  # override invalido
    monkeypatch.setattr(Path, "read_text", lambda *a, **k: (_ for _ in ()).throw(OSError("lock")))
    assert c.resolve_country("AR", archivo) == "AR"


def test_country_provider_avisa_solo_en_cambios(tmp_path, caplog):
    archivo = tmp_path / "pais.txt"
    prov = c.country_provider("AR", archivo)
    with caplog.at_level("INFO", logger="agent.collectors"):
        assert prov() == "AR"
        archivo.write_text("US", encoding="utf-8")
        assert prov() == "US" and prov() == "US"
        archivo.unlink()
        assert prov() == "AR"
    mensajes = [r.message for r in caplog.records]
    assert sum("SIMULADO" in m for m in mensajes) == 1
    assert sum("de vuelta en el configurado" in m for m in mensajes) == 1


def _iface(*ips):
    return {"eth": [SimpleNamespace(family=socket.AF_INET, address=ip) for ip in ips]
            + [SimpleNamespace(family=socket.AF_INET6, address="::1")]}


@pytest.mark.parametrize("ips, esperado", [
    (("127.0.0.1", "192.168.1.20"), True),
    (("10.1.2.3",), True),
    (("172.20.0.5",), True),
    (("127.0.0.1", "200.45.1.1"), False),
    (("no-es-ip",), False),
])
def test_detect_real_is_local_ip(monkeypatch, ips, esperado):
    monkeypatch.setattr(c.psutil, "net_if_addrs", lambda: _iface(*ips))
    assert c.detect_real_is_local_ip() is esperado


def test_detect_real_is_local_ip_fail_open(monkeypatch):
    monkeypatch.setattr(c.psutil, "net_if_addrs", lambda: (_ for _ in ()).throw(OSError("x")))
    assert c.detect_real_is_local_ip() is True


@pytest.mark.parametrize("contenido, esperado", [
    ("false", False), ("NO", False), ("0", False), ("true", True), ("si", True), ("quizas", "real"), (None, "real"),
])
def test_resolve_is_local_ip(tmp_path, monkeypatch, contenido, esperado):
    monkeypatch.setattr(c, "detect_real_is_local_ip", lambda: "real")
    archivo = tmp_path / "local.txt"
    if contenido is not None:
        archivo.write_text(contenido, encoding="utf-8")
    assert c.resolve_is_local_ip(archivo) == esperado


def test_resolve_is_local_ip_error_de_lectura(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "detect_real_is_local_ip", lambda: True)
    monkeypatch.setattr(Path, "read_text", lambda *a, **k: (_ for _ in ()).throw(OSError("lock")))
    assert c.resolve_is_local_ip(tmp_path / "x") is True


def test_is_local_ip_provider_avisa_solo_en_cambios(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(c, "detect_real_is_local_ip", lambda: True)
    archivo = tmp_path / "local.txt"
    prov = c.is_local_ip_provider(archivo)
    with caplog.at_level("INFO", logger="agent.collectors"):
        assert prov() is True
        archivo.write_text("false", encoding="utf-8")
        assert prov() is False and prov() is False
        archivo.unlink()
        assert prov() is True
    mensajes = [r.message for r in caplog.records]
    assert sum("SIMULADO" in m for m in mensajes) == 1
    assert sum("de vuelta" in m for m in mensajes) == 1

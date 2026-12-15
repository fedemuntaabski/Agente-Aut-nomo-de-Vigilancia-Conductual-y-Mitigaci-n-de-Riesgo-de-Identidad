"""Tests unitarios de agent/collectors.py que no cubre test_collectors_snapshot.py:
Debouncer (ventana y tope por minuto), FileSystemCollector sobre una carpeta
temporal real, tolerancia a errores de psutil en los colectores de procesos y
red, reloj simulado (`time_provider`), pais e isLocalIP declarados (archivos de
override y deteccion RFC1918 con interfaces falsas).

Sin procesos ni interfaces reales del SO: psutil se reemplaza por dobles."""
import logging
import socket
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import psutil  # noqa: E402
import pytest  # noqa: E402

from agent import collectors  # noqa: E402
from agent.collectors import (  # noqa: E402
    FILE_CREATED,
    FILE_DELETED,
    FILE_RENAMED,
    FILE_WRITTEN,
    PROCESS_STARTED,
    AppAccessCollector,
    Debouncer,
    FileSystemCollector,
    NetworkCollector,
    ProcessCollector,
    Signal,
)


# --- Debouncer --------------------------------------------------------------

class _Reloj:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def reloj(monkeypatch):
    r = _Reloj()
    monkeypatch.setattr(collectors.time, "monotonic", r)
    return r


def _senal(clave: str) -> Signal:
    return Signal(FILE_CREATED, {"file": clave}, clave)


def test_debouncer_descarta_la_misma_clave_dentro_de_la_ventana(reloj):
    d = Debouncer(window_sec=5.0, max_events_per_minute=100)
    assert d.allow(_senal("a")) is True
    reloj.t += 4.9
    assert d.allow(_senal("a")) is False
    assert d.allow(_senal("b")) is True  # otra clave no queda afectada
    reloj.t += 0.2  # 5.1 s desde la primera "a"
    assert d.allow(_senal("a")) is True


def test_debouncer_aplica_el_tope_por_minuto_y_libera_pasado_el_minuto(reloj, caplog):
    d = Debouncer(window_sec=0.0, max_events_per_minute=2)
    assert d.allow(_senal("a")) and d.allow(_senal("b"))
    with caplog.at_level(logging.WARNING, logger="agent.collectors"):
        assert d.allow(_senal("c")) is False
    assert "Tope de 2 eventos/minuto" in caplog.text
    reloj.t += 60.0
    assert d.allow(_senal("c")) is True


def test_debouncer_una_senal_descartada_por_tope_no_marca_la_clave(reloj):
    d = Debouncer(window_sec=30.0, max_events_per_minute=1)
    assert d.allow(_senal("a"))
    assert not d.allow(_senal("b"))  # tope
    reloj.t += 61.0
    # "b" nunca se registro como vista: pasa aunque no hayan pasado 30 s desde el rechazo
    assert d.allow(_senal("b"))


# --- FileSystemCollector ------------------------------------------------------

def _tipos(signals):
    return sorted((s.event_type, tuple(sorted(s.params.items()))) for s in signals)


def test_filesystem_detecta_alta_modificacion_y_baja(tmp_path):
    (tmp_path / "existente.txt").write_text("hola")
    (tmp_path / "subcarpeta").mkdir()  # las carpetas se ignoran
    c = FileSystemCollector(tmp_path)
    assert c.poll() == []

    (tmp_path / "nuevo.txt").write_text("x" * 10)
    (tmp_path / "existente.txt").write_text("hola mundo, otro tamano")
    assert _tipos(c.poll()) == [
        (FILE_CREATED, (("file", "nuevo.txt"),)),
        (FILE_WRITTEN, (("file", "existente.txt"),)),
    ]

    (tmp_path / "nuevo.txt").unlink()
    signals = c.poll()
    assert [(s.event_type, s.params, s.dedup_key) for s in signals] == [
        (FILE_DELETED, {"file": "nuevo.txt"}, "deleted:nuevo.txt"),
    ]


def test_filesystem_infiere_renombre_por_tamano_igual(tmp_path):
    (tmp_path / "informe.docx").write_text("contenido-123")
    (tmp_path / "otro.bin").write_text("abc")
    c = FileSystemCollector(tmp_path)

    (tmp_path / "informe.docx").rename(tmp_path / "informe_final.docx")
    signals = c.poll()
    assert len(signals) == 1
    assert signals[0].event_type == FILE_RENAMED
    assert signals[0].params == {"file": "informe_final.docx", "anterior": "informe.docx"}
    assert signals[0].dedup_key == "renamed:informe.docx->informe_final.docx"


def test_filesystem_alta_y_baja_de_distinto_tamano_no_son_renombre(tmp_path):
    (tmp_path / "viejo.txt").write_text("a")
    c = FileSystemCollector(tmp_path)
    (tmp_path / "viejo.txt").unlink()
    (tmp_path / "nuevo.txt").write_text("mucho mas largo")
    assert _tipos(c.poll()) == [
        (FILE_CREATED, (("file", "nuevo.txt"),)),
        (FILE_DELETED, (("file", "viejo.txt"),)),
    ]


def test_filesystem_ignora_un_archivo_cuyo_stat_falla(tmp_path, monkeypatch):
    (tmp_path / "ok.txt").write_text("1")
    (tmp_path / "roto.txt").write_text("2")
    real_scandir = collectors.os.scandir

    class _EntradaRota:
        def __init__(self, entry):
            self._e = entry
            self.name, self.path = entry.name, entry.path

        def is_file(self):
            return True

        def stat(self):
            raise OSError("bloqueado")

    def scandir_falso(path):
        return [_EntradaRota(e) if e.name == "roto.txt" else e for e in real_scandir(path)]

    monkeypatch.setattr(collectors.os, "scandir", scandir_falso)
    c = FileSystemCollector(tmp_path)
    assert list(c._known) == ["ok.txt"]


def test_filesystem_sin_acceso_al_arrancar_no_crashea_y_reporta_una_vez(tmp_path, monkeypatch, caplog):
    def denegado(_path):
        raise PermissionError("acceso denegado")

    monkeypatch.setattr(collectors.os, "scandir", denegado)
    with caplog.at_level(logging.ERROR, logger="agent.collectors"):
        c = FileSystemCollector(tmp_path)
        assert c.poll() == []
        assert c.poll() == []
    assert caplog.text.count("Sin acceso a") == 1


def test_filesystem_oserror_al_arrancar_y_recuperacion_del_acceso(tmp_path, monkeypatch, caplog):
    real_scandir = collectors.os.scandir
    estado = {"falla": True}

    def scandir(path):
        if estado["falla"]:
            raise OSError("disco desmontado")
        return real_scandir(path)

    monkeypatch.setattr(collectors.os, "scandir", scandir)
    (tmp_path / "a.txt").write_text("1")
    with caplog.at_level(logging.INFO, logger="agent.collectors"):
        c = FileSystemCollector(tmp_path)
        assert "No se pudo inspeccionar" in caplog.text
        estado["falla"] = False
        # el contenido previo es desconocido: todo lo presente se reporta como alta
        assert _tipos(c.poll()) == [(FILE_CREATED, (("file", "a.txt"),))]
    assert "Se recupero el acceso" in caplog.text


def test_filesystem_falla_durante_el_sondeo_devuelve_vacio_y_conserva_lo_conocido(tmp_path, monkeypatch, caplog):
    (tmp_path / "a.txt").write_text("1")
    c = FileSystemCollector(tmp_path)
    real_scandir = collectors.os.scandir
    errores = iter([PermissionError("denegado"), OSError("io")])

    def scandir(path):
        exc = next(errores, None)
        if exc:
            raise exc
        return real_scandir(path)

    monkeypatch.setattr(collectors.os, "scandir", scandir)
    with caplog.at_level(logging.ERROR, logger="agent.collectors"):
        assert c.poll() == []  # PermissionError
        assert c.poll() == []  # OSError: sigue inaccesible, no se vuelve a loguear
    assert caplog.text.count("Sin acceso a") == 1
    assert "No se pudo inspeccionar" not in caplog.text
    # recuperado: nada cambio en disco, no se fabrican eventos
    assert c.poll() == []


# --- Tolerancia a errores de psutil -------------------------------------------

class _ProcRoto:
    pid = 77

    def name(self):
        raise psutil.AccessDenied(pid=77)


class _Proc:
    def parent(self):
        return None

    def __init__(self, pid, name):
        self.pid, self._name = pid, name

    def name(self):
        return self._name


def test_process_collector_ignora_procesos_ilegibles():
    c = ProcessCollector((), [])
    signals = c.poll([_ProcRoto(), _Proc(5, "notepad.exe")])
    assert [(s.event_type, s.params) for s in signals] == [(PROCESS_STARTED, {"process": "notepad.exe"})]


def test_app_access_collector_ignora_procesos_ilegibles():
    c = AppAccessCollector(("7z.exe",), [])
    signals = c.poll([_ProcRoto(), _Proc(9, "7Z.EXE")])
    assert [(s.params["process"], s.params["categoria"]) for s in signals] == [("7Z.EXE", "app_vigilada")]


def test_network_collector_ignora_procesos_que_fallan_en_el_filtro(monkeypatch):
    monkeypatch.setattr(collectors, "matches_process_filter",
                        lambda proc, *a: (_ for _ in ()).throw(OSError("WinError 87")))
    c = NetworkCollector(("demo",), [_Proc(1, "x")])
    assert c.poll([_Proc(1, "x")]) == []


def test_network_collector_poll_devuelve_vacio_si_el_barrido_falla(monkeypatch, caplog):
    c = NetworkCollector(("demo",), [])

    def snapshot_roto(_procesos):
        raise psutil.Error("fallo general")

    monkeypatch.setattr(c, "_snapshot", snapshot_roto)
    with caplog.at_level(logging.ERROR, logger="agent.collectors"):
        assert c.poll([]) == []
    assert "No se pudo leer conexiones de red" in caplog.text


# --- Reloj simulado -------------------------------------------------------------

def test_base_simulada_fija_la_hora_argentina_en_utc():
    ahora = datetime(2026, 10, 9, 15, 42, 7, 123, tzinfo=timezone.utc)
    assert collectors.base_simulada(3, ahora) == datetime(2026, 10, 9, 6, 0, tzinfo=timezone.utc)
    # 22 hs ART = 01 UTC (el modulo 24 queda en el mismo dia de `ahora`)
    assert collectors.base_simulada(22, ahora).hour == 1


@pytest.mark.parametrize("hora", [-1, 24])
def test_base_simulada_rechaza_horas_fuera_de_rango(hora):
    with pytest.raises(ValueError, match="fuera de rango"):
        collectors.base_simulada(hora)


def test_time_provider_sin_hora_es_el_reloj_real():
    assert collectors.time_provider(None) is collectors._reloj_real


def test_time_provider_con_hora_mantiene_desfase_fijo(monkeypatch):
    instantes = iter([
        datetime(2026, 10, 9, 15, 0, 0, tzinfo=timezone.utc),   # inicio
        datetime(2026, 10, 9, 15, 0, 30, tzinfo=timezone.utc),  # primera lectura
        datetime(2026, 10, 9, 15, 2, 0, tzinfo=timezone.utc),   # segunda lectura
    ])
    monkeypatch.setattr(collectors, "_reloj_real", lambda: next(instantes))
    reloj = collectors.time_provider(4)  # 04 ART = 07 UTC
    primera, segunda = reloj(), reloj()
    assert primera == datetime(2026, 10, 9, 7, 0, 30, tzinfo=timezone.utc)
    assert segunda - primera == timedelta(seconds=90)  # los intervalos reales se conservan


def test_reloj_real_es_utc():
    assert collectors._reloj_real().tzinfo == timezone.utc


# --- Pais declarado -------------------------------------------------------------

def test_resolve_country_sin_archivo_usa_el_configurado(tmp_path):
    assert collectors.resolve_country("AR", tmp_path / "no_existe.txt") == "AR"


def test_resolve_country_toma_los_dos_primeros_caracteres_en_mayuscula(tmp_path):
    f = tmp_path / "pais.txt"
    f.write_text("  rusia\n", encoding="utf-8")
    assert collectors.resolve_country("AR", f) == "RU"


def test_resolve_country_override_demasiado_corto_se_ignora(tmp_path):
    f = tmp_path / "pais.txt"
    f.write_text("x", encoding="utf-8")
    assert collectors.resolve_country("AR", f) == "AR"


def test_resolve_country_error_de_lectura_usa_el_configurado(tmp_path, caplog):
    # una carpeta en lugar de archivo: read_text lanza un OSError que no es FileNotFoundError
    with caplog.at_level(logging.ERROR, logger="agent.collectors"):
        assert collectors.resolve_country("AR", tmp_path) == "AR"
    assert "No se pudo leer" in caplog.text


def test_country_provider_avisa_solo_cuando_cambia_el_pais(tmp_path, caplog):
    f = tmp_path / "pais.txt"
    resolver = collectors.country_provider("AR", f)
    with caplog.at_level(logging.INFO, logger="agent.collectors"):
        assert resolver() == "AR"
        assert caplog.text == ""  # arrancar en el configurado no es noticia
        f.write_text("BR", encoding="utf-8")
        assert resolver() == "BR"
        assert resolver() == "BR"
        f.unlink()
        assert resolver() == "AR"
    assert caplog.text.count("Pais SIMULADO") == 1
    assert caplog.text.count("de vuelta en el configurado") == 1


# --- isLocalIP --------------------------------------------------------------------

def _dir(ip, family=socket.AF_INET):
    return SimpleNamespace(family=family, address=ip)


@pytest.mark.parametrize("interfaces, esperado", [
    ({"eth0": [_dir("192.168.1.10")]}, True),
    ({"eth0": [_dir("10.2.3.4")]}, True),
    ({"eth0": [_dir("172.20.0.5")]}, True),
    ({"eth0": [_dir("200.45.1.1")]}, False),
    # loopback, IPv6 y direcciones invalidas no cuentan como red local
    ({"lo": [_dir("127.0.0.1")], "v6": [_dir("fe80::1", socket.AF_INET6)],
      "raro": [_dir("no-es-ip")]}, False),
    ({}, False),
])
def test_detect_real_is_local_ip_usa_rfc1918(monkeypatch, interfaces, esperado):
    monkeypatch.setattr(collectors.psutil, "net_if_addrs", lambda: interfaces)
    assert collectors.detect_real_is_local_ip() is esperado


def test_detect_real_is_local_ip_fail_open_si_no_se_pueden_enumerar(monkeypatch):
    def falla():
        raise OSError("sin permisos")

    monkeypatch.setattr(collectors.psutil, "net_if_addrs", falla)
    assert collectors.detect_real_is_local_ip() is True


@pytest.mark.parametrize("contenido, esperado", [
    ("false", False), ("0", False), ("NO", False),
    ("true", True), ("1", True), ("si", True), ("yes", True),
])
def test_resolve_is_local_ip_respeta_el_override(tmp_path, monkeypatch, contenido, esperado):
    monkeypatch.setattr(collectors, "detect_real_is_local_ip", lambda: "real")
    f = tmp_path / "local.txt"
    f.write_text(contenido, encoding="utf-8")
    assert collectors.resolve_is_local_ip(f) is esperado


def test_resolve_is_local_ip_sin_override_valido_calcula_el_real(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(collectors, "detect_real_is_local_ip", lambda: "real")
    f = tmp_path / "local.txt"
    assert collectors.resolve_is_local_ip(f) == "real"  # no existe
    f.write_text("quizas", encoding="utf-8")
    assert collectors.resolve_is_local_ip(f) == "real"  # valor no reconocido
    with caplog.at_level(logging.ERROR, logger="agent.collectors"):
        assert collectors.resolve_is_local_ip(tmp_path) == "real"  # error de lectura
    assert "No se pudo leer" in caplog.text


def test_is_local_ip_provider_avisa_al_simular_y_al_volver(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(collectors, "detect_real_is_local_ip", lambda: True)
    f = tmp_path / "local.txt"
    resolver = collectors.is_local_ip_provider(f)
    with caplog.at_level(logging.INFO, logger="agent.collectors"):
        assert resolver() is True
        f.write_text("false", encoding="utf-8")
        assert resolver() is False
        assert resolver() is False
        f.unlink()
        assert resolver() is True
    assert caplog.text.count("isLocalIP SIMULADO en False") == 1
    assert caplog.text.count("de vuelta al valor real") == 1

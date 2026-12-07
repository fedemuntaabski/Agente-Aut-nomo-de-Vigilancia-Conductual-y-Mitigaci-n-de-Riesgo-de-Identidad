"""3d: detector de exposición de contenido existente hacia un destino externo nuevo (exposicion_service)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.scoring import exposicion_service as ex  # noqa: E402


def _ev(tipo, **params):
    return {"type": tipo, "params": params}


def _link(item=7, perm=15, path="/a/b", tipo="public_share_update_permission"):
    return _ev(tipo, shareType=3, permissions=perm, itemSource=item, path=path)


def test_flag(monkeypatch):
    monkeypatch.delenv("SCORING_DETECTOR_EXPOSICION", raising=False)
    assert ex.detector_exposicion()  # encendido por defecto
    monkeypatch.setenv("SCORING_DETECTOR_EXPOSICION", "0")
    assert not ex.detector_exposicion()


def test_clue_link_publico_con_escritura_sobre_contenido_existente():
    e, d = ex.actualizar(None, _ev("file_accessed", path="/a/b/c.txt"), "2026-01-01")
    assert d is None
    e, d = ex.actualizar(e, _link(), "2026-01-02")
    assert d and "link público con escritura" in d and "/a/b" in d
    e, d = ex.actualizar(e, _ev("login_successful"), "2026-01-02")
    assert d  # vale el resto del dia
    e, d = ex.actualizar(e, _ev("login_successful"), "2026-01-03")
    assert d is None and e["alerta"] is None


def test_clue_no_dispara_sin_historia_sin_escritura_o_no_publico():
    e, _ = ex.actualizar(None, _ev("file_accessed", path="/a/b/c.txt"), "2026-01-01")
    assert ex.actualizar(e, _link(path="/otra"), "2026-01-02")[1] is None  # ruta sin historia
    assert ex.actualizar(e, _link(perm=1), "2026-01-02")[1] is None  # solo lectura
    no_publico = _ev("public_share_update_permission", shareType=0, permissions=31, itemSource=7, path="/a/b")
    assert ex.actualizar(e, no_publico, "2026-01-02")[1] is None
    e2, _ = ex.actualizar(None, _ev("file_accessed", path="/a/b/c.txt"), "2026-01-02")
    assert ex.actualizar(e2, _link(), "2026-01-02")[1] is None  # la ruta aparecio hoy: no existia antes del dia


def test_clue_shared_link_usa_el_nombre_del_item():
    e, _ = ex.actualizar(None, _ev("file_written", path="/x/informe/y.txt"), "2026-01-01")
    d = ex.actualizar(e, _ev("shared_link", shareType=3, permissions=15, itemSource=9, fileTarget="/raiz/informe"), "2026-01-02")[1]
    assert d and "informe" in d


def test_destino_ya_usado_en_la_ventana_no_es_nuevo():
    e, _ = ex.actualizar(None, _ev("file_accessed", path="/a/b/c.txt"), "2026-01-01")
    e, _ = ex.actualizar(e, _link(perm=1), "2026-01-01")  # el link ya existia (solo lectura)
    assert ex.actualizar(e, _link(), "2026-01-05")[1] is None
    e, _ = ex.actualizar(e, _ev("file_accessed", path="/a/b/c.txt"), "2026-05-31")
    assert ex.actualizar(e, _link(), "2026-06-01")[1]  # el link fuera de la ventana de 90 dias: nuevo otra vez


def test_destino_nuevo_hoy_sigue_nuevo_el_resto_del_dia():
    e, _ = ex.actualizar(None, _ev("file_accessed", path="/a/b/c.txt"), "2026-01-01")
    e, d = ex.actualizar(e, _link(perm=1), "2026-01-02")  # se crea hoy, solo lectura
    assert d is None
    assert ex.actualizar(e, _link(), "2026-01-02")[1]  # y hoy mismo se le da escritura


def test_host_conexion_externa_nueva_con_archivo_existente_abierto():
    red = _ev("public_share_accessed", ip_remota="1.1.1.1", puerto_remoto="443", process="python.exe",
              archivos_abiertos=[{"file": "sueldos.xlsx", "dias": 3}])
    e, d = ex.actualizar(None, red, "2026-01-02")
    assert d and "1.1.1.1" in d and "sueldos.xlsx" in d
    assert ex.actualizar(e, red, "2026-01-03")[1] is None  # misma IP al dia siguiente: ya no es nueva


def test_host_no_dispara_ip_privada_archivo_de_hoy_o_sin_archivos():
    base = {"ip_remota": "1.1.1.1", "puerto_remoto": "443"}
    assert ex.actualizar(None, _ev("public_share_accessed", **base), "2026-01-02")[1] is None
    hoy = _ev("public_share_accessed", **base, archivos_abiertos=[{"file": "a.txt", "dias": 0}])
    assert ex.actualizar(None, hoy, "2026-01-02")[1] is None
    lan = _ev("public_share_accessed", ip_remota="192.168.1.5", archivos_abiertos=[{"file": "a.txt", "dias": 9}])
    assert ex.actualizar(None, lan, "2026-01-02")[1] is None
    assert ex.actualizar(None, _ev("public_share_accessed", ip_remota="no-ip"), "2026-01-02")[1] is None


def test_poda_de_rutas_fuera_de_la_ventana():
    e, _ = ex.actualizar(None, _ev("file_accessed", path="/a/b"), "2026-01-01")
    e, _ = ex.actualizar(e, _ev("login_successful"), "2026-06-01")
    assert e["rutas"] == {}

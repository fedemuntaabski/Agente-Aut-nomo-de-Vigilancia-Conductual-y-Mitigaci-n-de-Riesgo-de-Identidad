"""Detector de novedad por usuario (novedad_service.py). La suite corre en lstm (conftest): novedad apagada salvo flag."""
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from app.scoring import novedad_service as ns
from app.scoring.redis_state import UserScoringState, _deserialize


def _ev(tipo, **params):
    return {"type": tipo, "params": params}


def _f(dia):
    return (datetime(2026, 1, 1) + timedelta(days=dia)).date().isoformat()


def _historia(dias=3):
    e = None
    for d in range(dias):
        e, _ = ns.actualizar(e, _ev("app_enabled", process="code.exe"), _f(d))
    return e


def test_recurso_de_cada_clase_y_sin_recurso():
    assert ns.recurso_de(_ev("public_share_accessed", ip_remota="1.2.3.4")) == "destino:1.2.3.4"
    assert ns.recurso_de(_ev("app_enabled", process="Rclone.EXE")) == "proceso:rclone.exe"
    assert ns.recurso_de(_ev("file_written", file="a\\b\\c.txt")) == "carpeta:a/b"
    assert ns.recurso_de(_ev("file_accessed", path="/seudo-a/seudo-b/x")) == "carpeta:seudo-a"
    assert ns.recurso_de(_ev("file_written", file="d/c.txt", path="/otra")) == "carpeta:d"  # file tiene prioridad
    assert ns.recurso_de(_ev("permission_changed", path="/seudo-a")) == "carpeta:seudo-a"
    assert ns.recurso_de(_ev("file_written", file="c.txt")) == "carpeta:."
    # contrato del agente: solo el nombre, la carpeta vigilada en params.carpeta
    assert ns.recurso_de(_ev("file_written", file="c.txt", carpeta="Administracion/Sueldos")) == "carpeta:Administracion/Sueldos"
    assert ns.recurso_de(_ev("file_written", file="d/c.txt", carpeta="otra")) == "carpeta:d"  # la ruta de file gana
    assert ns.recurso_de(_ev("login_successful")) is None
    assert ns.recurso_de(_ev("app_disabled", process="x")) is None


def test_sin_historia_no_reporta_novedad():
    e, r = ns.actualizar(None, _ev("app_enabled", process="nuevo.exe"), _f(0))
    assert r.recurso == "proceso:nuevo.exe" and not r.es_nuevo and r.nuevos_hoy is None


def test_primer_acceso_con_historia_y_repeticion_en_el_dia():
    e = _historia()
    e, r = ns.actualizar(e, _ev("app_enabled", process="rclone.exe"), _f(3))
    assert r.es_nuevo and r.nuevos_hoy == 1 and r.fraccion_hoy == 1.0
    e, r = ns.actualizar(e, _ev("app_enabled", process="rclone.exe"), _f(3))
    assert not r.es_nuevo and r.nuevos_hoy == 1
    e, r = ns.actualizar(e, _ev("app_enabled", process="code.exe"), _f(3))
    assert not r.es_nuevo and r.fraccion_hoy == 0.5


def test_ventana_olvida_recursos_viejos():
    e = _historia()
    e, r = ns.actualizar(e, _ev("app_enabled", process="code.exe"), _f(3 + ns.VENTANA_DIAS + 5))
    assert "proceso:code.exe" in e["vistos"] and r.nuevos_hoy is None  # días viejos fuera: sin historia de nuevo
    e2 = _historia()
    e2, _ = ns.actualizar(e2, _ev("app_enabled", process="otro.exe"), _f(3 + ns.VENTANA_DIAS + 5))
    assert "proceso:code.exe" not in e2["vistos"]


def test_backdated_no_reabre_dia_cerrado():
    e = _historia()
    vistos = dict(e["vistos"])
    e, r = ns.actualizar(e, _ev("app_enabled", process="viejo.exe"), _f(0))
    assert not r.es_nuevo and e["vistos"] == vistos


def test_blob_viejo_sin_novedad_y_roundtrip():
    viejo = json.loads(json.dumps(UserScoringState().__dict__, default=lambda o: o.__dict__))
    viejo.pop("novedad")
    assert _deserialize(json.dumps(viejo)).novedad is None
    viejo["novedad"] = _historia()
    assert _deserialize(json.dumps(viejo)).novedad == viejo["novedad"]


@pytest.mark.usefixtures("camino_v1")
def test_flag_apagado_por_defecto(monkeypatch):
    monkeypatch.delenv("SCORING_DETECTOR_NOVEDAD", raising=False)
    assert not ns.detector_novedad() and not ns.novedad_al_nivel()
    monkeypatch.setenv("SCORING_DETECTOR_NOVEDAD", "1")
    assert ns.detector_novedad() and not ns.novedad_al_nivel()
    monkeypatch.setenv("SCORING_DETECTOR_NOVEDAD", "nivel")
    assert ns.detector_novedad() and ns.novedad_al_nivel()
    monkeypatch.delenv("SCORING_DETECTOR_NOVEDAD")
    monkeypatch.setenv("SCORING_TERCER_MODELO", "")  # camino por defecto (iso): informativa desde el 16/11 (T4b)
    assert ns.detector_novedad() and not ns.novedad_al_nivel()
    monkeypatch.setenv("SCORING_TERCER_MODELO", "markov")  # camino markov: sigue al nivel
    assert ns.detector_novedad() and ns.novedad_al_nivel()
    monkeypatch.setenv("SCORING_DETECTOR_NOVEDAD", "0")
    assert not ns.detector_novedad() and not ns.novedad_al_nivel()


def test_recursos_nuevos_y_dia_cerrado():
    e = _historia()
    e, r = ns.actualizar(e, _ev("public_share_accessed", ip_remota="9.9.9.9"), _f(3))
    e, r = ns.actualizar(e, _ev("app_enabled", process="nuevo.exe"), _f(3))
    assert r.nuevos_hoy == 2 and r.dia_cerrado is None
    e, r = ns.actualizar(e, _ev("app_enabled", process="code.exe"), _f(4))
    assert r.dia_cerrado == (_f(3), 2) and r.nuevos_hoy == 0
    e, r = ns.actualizar(_historia(2), _ev("app_enabled", process="code.exe"), _f(5))
    assert r.dia_cerrado is None  # el día anterior no tenía historia suficiente: no se registra


def test_dia_sin_recursos_no_entra_al_cuantil():
    """Registrar dias en cero bajaba el cuantil; N1 en CLUE DEV daba 7,08 % contra los 5,46 % validados."""
    e = _historia(4)
    e, _ = ns.actualizar(e, _ev("login_successful"), _f(4))
    e, r = ns.actualizar(e, _ev("login_successful"), _f(5))
    assert r.dia_cerrado is None
    e, r = ns.actualizar(e, _ev("app_enabled", process="code.exe"), _f(6))
    assert r.dia_cerrado is None
    e, r = ns.actualizar(e, _ev("login_successful"), _f(7))
    assert r.dia_cerrado == (_f(6), 0)


def test_umbral_destinos_cold_start_y_cuantil(monkeypatch):
    from app.scoring.redis_state import get_redis_client
    get_redis_client().delete(ns.NOVEDAD_KEY)
    assert ns.umbral_nuevos(_f(40)) is None
    for i in range(60):
        ns.registrar_nuevos(_f(30 + i % 5), 0 if i < 58 else 4)
    assert ns.umbral_nuevos(_f(40)) == 0.0  # p95 (interpolación lineal) de 58 ceros y 2 cuatros
    get_redis_client().delete(ns.NOVEDAD_KEY)


def test_decaida_apagada_no_agrega_estado_y_usa_la_clave_de_siempre(monkeypatch):
    monkeypatch.delenv("SCORING_NOVEDAD_DECAIDA", raising=False)
    e, r = ns.actualizar(_historia(4), _ev("app_enabled", process="nuevo.exe"), _f(4))
    assert "decaida" not in e and r.valor == r.nuevos_hoy == 1 and ns._clave() == ns.NOVEDAD_KEY


def test_decaida_misma_formula_que_rareza_decaida(monkeypatch):
    monkeypatch.setenv("SCORING_NOVEDAD_DECAIDA", "1")
    e = _historia()
    e, r = ns.actualizar(e, _ev("app_enabled", process="a.exe"), _f(3))
    e, r = ns.actualizar(e, _ev("app_enabled", process="b.exe"), _f(3))
    assert r.valor == 2  # sin dias cerrados con historia todavia
    e, r = ns.actualizar(e, _ev("app_enabled", process="c.exe"), _f(6))  # 3 dias despues: media vida
    assert r.dia_cerrado == (_f(3), 2) and e["decaida"] == [_f(3), 2]
    assert r.nuevos_hoy == 1 and r.valor == pytest.approx(1 + 2 * 0.5)
    e, r = ns.actualizar(e, _ev("app_enabled", process="code.exe"), _f(9))
    assert r.dia_cerrado == (_f(6), pytest.approx(2.0)) and r.valor == pytest.approx(1.0)
    assert ns._clave() == ns.NOVEDAD_DECAIDA_KEY
    assert json.loads(json.dumps(e)) == e  # estado JSON-nativo


def test_blob_sin_decaida_arranca_de_cero_con_el_flag(monkeypatch):
    e = _historia(4)
    monkeypatch.setenv("SCORING_NOVEDAD_DECAIDA", "1")
    e, r = ns.actualizar(e, _ev("app_enabled", process="nuevo.exe"), _f(4))
    assert r.valor == 1


from conftest import _artefactos_reales  # noqa: E402

reales = pytest.mark.skipif(not _artefactos_reales(), reason="sin artefactos de modelo")


def _tr(dia, hora=9, minuto=0):
    base = datetime.now(timezone.utc).replace(hour=hora, minute=minuto, second=0, microsecond=0)
    return base - timedelta(days=10 - dia)


def _evento(uid, i, t, tipo="app_enabled", **params):
    return {"id": i, "time": t.isoformat().replace("+00:00", "Z"), "uid": uid, "uidType": "username", "type": tipo,
            "params": params}


def _correr(monkeypatch, uid, flag, eventos=None):
    # uids distintos por corrida: con el mismo uid y los mismos eventos, el dedup devolveria la respuesta cacheada
    os.environ["SCORING_API_KEY"] = ""
    os.environ["SCORING_ADMIN_KEY"] = ""
    if flag:
        monkeypatch.setenv("SCORING_DETECTOR_NOVEDAD", "1" if flag is True else flag)
    else:
        monkeypatch.delenv("SCORING_DETECTOR_NOVEDAD", raising=False)
    from fastapi.testclient import TestClient
    from app.scoring.main import app
    from app.scoring.redis_state import load_state, reset_state
    reset_state(uid)
    salidas = []
    with TestClient(app) as client:
        if eventos is None:
            eventos = [_evento(uid, d * 3 + m, _tr(d, 9, m), process="rclone.exe" if (d, m) == (3, 2) else "code.exe")
                       for d in range(4) for m in range(3)]
        for ev in eventos:
            r = client.post("/eventos", json=ev)
            assert r.status_code == 200
            salidas.append(r.json())
        estado = load_state(uid)
    return salidas, estado


@reales
@pytest.mark.usefixtures("camino_v1")
def test_flag_apagado_identico_y_servicio_no_se_llama(monkeypatch):
    off, s_off = _correr(monkeypatch, "test-novedad-off-a", False)
    monkeypatch.setattr(ns, "actualizar", lambda *a, **k: (_ for _ in ()).throw(AssertionError("novedad apagada")))
    off2, s_off2 = _correr(monkeypatch, "test-novedad-off-b", False)
    assert s_off.novedad is None and s_off2.novedad is None
    claves = ("risk_score_hibrido", "nivel_sugerido", "accion_id", "explicacion")
    assert [{k: o[k] for k in claves if k in o} for o in off] == [{k: o[k] for k in claves if k in o} for o in off2]


@reales
def test_flag_prendido_explica_primer_acceso_sin_cambiar_score(monkeypatch):
    off, _ = _correr(monkeypatch, "test-novedad-on-a", False)
    on, s = _correr(monkeypatch, "test-novedad-on-b", True)
    assert s.novedad is not None and "proceso:rclone.exe" in s.novedad["vistos"]
    for a, b in zip(off, on):
        assert (a["risk_score_hibrido"], a["nivel_sugerido"], a.get("accion_id")) == \
               (b["risk_score_hibrido"], b["nivel_sugerido"], b.get("accion_id"))
    feats = [c["feature"] for c in on[-1].get("explicacion") or []]
    assert "primer acceso a proceso:rclone.exe" in feats


@reales
def test_carpeta_del_agente_cuenta_como_novedad_sin_duplicar_explicacion(monkeypatch):
    uid = "test-novedad-carpeta"
    eventos = [_evento(uid, d * 3 + m, _tr(d, 9, m), tipo="file_written", file="a.xlsx",
                       carpeta="Administracion/Sueldos" if (d, m) == (3, 2) else "Administracion/Proveedores")
               for d in range(4) for m in range(3)]
    on, s = _correr(monkeypatch, uid, True, eventos)
    assert "carpeta:Administracion/Sueldos" in s.novedad["nuevos"]
    feats = [c["feature"] for c in on[-1].get("explicacion") or []]
    assert feats.count("primer acceso a carpeta:Administracion/Sueldos") == 1
    assert not any("carpeta_vigilada:" in f for f in feats)


def _eventos_destino(uid):
    """3 días al mismo destino y, el día 3, un destino nuevo en el último evento."""
    return [_evento(uid, d * 3 + m, _tr(d, 9, m), tipo="public_share_accessed",
                    ip_remota="10.0.0.9" if (d, m) == (3, 2) else "10.0.0.1") for d in range(4) for m in range(3)]


@reales
def test_novedad_al_nivel_sube_a_alto_y_cold_start_no(monkeypatch):
    from app.scoring.redis_state import get_redis_client
    r = get_redis_client()
    r.delete(ns.NOVEDAD_KEY)
    info, _ = _correr(monkeypatch, "test-nov-nivel-a", True, _eventos_destino("test-nov-nivel-a"))
    frio, _ = _correr(monkeypatch, "test-nov-nivel-b", "nivel", _eventos_destino("test-nov-nivel-b"))
    claves = ("risk_score_hibrido", "nivel_sugerido", "accion_id")
    assert [[o[k] for k in claves] for o in info] == [[o[k] for k in claves] for o in frio]  # cold start: igual a =1
    hoy = _tr(3).date()
    for i in range(60):
        ns.registrar_nuevos((hoy - timedelta(days=1 + i % 5)).isoformat(), 0)
    caliente, _ = _correr(monkeypatch, "test-nov-nivel-c", "nivel", _eventos_destino("test-nov-nivel-c"))
    r.delete(ns.NOVEDAD_KEY)
    assert [[o[k] for k in claves] for o in caliente[:-1]] == [[o[k] for k in claves] for o in info[:-1]]
    assert caliente[-1]["nivel_sugerido"] in ("alto", "critico") and "primer acceso a destino" in caliente[-1]["motivo"]
    assert caliente[-1]["risk_score_hibrido"] == info[-1]["risk_score_hibrido"]  # sube el nivel, no el score

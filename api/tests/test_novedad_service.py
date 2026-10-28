"""Detector de novedad por usuario (novedad_service.py, SCORING_DETECTOR_NOVEDAD=1). Ver 28_novedad.md."""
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
    assert ns.recurso_de(_ev("file_written", file="c.txt")) == "carpeta:."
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


def test_flag_apagado_por_defecto(monkeypatch):
    monkeypatch.delenv("SCORING_DETECTOR_NOVEDAD", raising=False)
    assert not ns.detector_novedad()
    monkeypatch.setenv("SCORING_DETECTOR_NOVEDAD", "1")
    assert ns.detector_novedad()


from conftest import _artefactos_reales  # noqa: E402

reales = pytest.mark.skipif(not _artefactos_reales(), reason="sin artefactos de modelo")


def _tr(dia, hora=9, minuto=0):
    base = datetime.now(timezone.utc).replace(hour=hora, minute=minuto, second=0, microsecond=0)
    return base - timedelta(days=10 - dia)


def _evento(uid, i, t, tipo="app_enabled", **params):
    return {"id": i, "time": t.isoformat().replace("+00:00", "Z"), "uid": uid, "uidType": "username", "type": tipo,
            "params": params}


def _correr(monkeypatch, uid, flag):
    # uids distintos por corrida: con el mismo uid y los mismos eventos, el dedup devolveria la respuesta cacheada
    os.environ["SCORING_API_KEY"] = ""
    os.environ["SCORING_ADMIN_KEY"] = ""
    if flag:
        monkeypatch.setenv("SCORING_DETECTOR_NOVEDAD", "1")
    else:
        monkeypatch.delenv("SCORING_DETECTOR_NOVEDAD", raising=False)
    from fastapi.testclient import TestClient
    from app.scoring.main import app
    from app.scoring.redis_state import load_state, reset_state
    reset_state(uid)
    salidas = []
    with TestClient(app) as client:
        i = 0
        for d in range(4):
            for m in range(3):
                proc = "rclone.exe" if (d, m) == (3, 2) else "code.exe"
                r = client.post("/eventos", json=_evento(uid, i, _tr(d, 9, m), process=proc))
                assert r.status_code == 200
                salidas.append(r.json())
                i += 1
        estado = load_state(uid)
    return salidas, estado


@reales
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

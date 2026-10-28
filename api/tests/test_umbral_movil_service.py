"""Umbral por cuantil móvil (umbral_movil_service.py, SCORING_UMBRAL_MOVIL=1). Ver 29_umbral_movil_api.md."""
import os
from datetime import date, datetime, timedelta, timezone

import pytest

from app.scoring import umbral_movil_service as um
from app.scoring.redis_state import get_redis_client, list_uids


@pytest.fixture(autouse=True)
def _limpio():
    get_redis_client().delete(um.UMBRAL_MOVIL_KEY)
    yield
    get_redis_client().delete(um.UMBRAL_MOVIL_KEY)


def _f(d):
    return (date(2026, 1, 1) + timedelta(days=d)).isoformat()


def test_flag_apagado_por_defecto(monkeypatch):
    monkeypatch.delenv("SCORING_UMBRAL_MOVIL", raising=False)
    assert not um.umbral_movil_activo()
    monkeypatch.setenv("SCORING_UMBRAL_MOVIL", "1")
    assert um.umbral_movil_activo()


def test_cold_start_con_pocas_muestras(monkeypatch):
    monkeypatch.setenv("SCORING_UMBRAL_MOVIL_COLD_START", "61")
    um.registrar_dia(_f(0), 99.0)
    assert um.umbral(_f(1)) == (61.0, True)


def test_cuantil_sobre_la_ventana_sin_el_dia_en_curso(monkeypatch):
    monkeypatch.setenv("SCORING_UMBRAL_MOVIL_MIN", "10")
    monkeypatch.setenv("SCORING_UMBRAL_MOVIL_VENTANA", "30")
    for i in range(100):
        um.registrar_dia(_f(10), float(i))      # dentro de la ventana para el día 20
    um.registrar_dia(_f(20), 1000.0)            # día en curso: no cuenta
    um.registrar_dia(_f(-30), 1000.0)           # fuera de la ventana
    valor, cold = um.umbral(_f(20))
    assert not cold and valor == pytest.approx(94.05)


def test_la_clave_global_no_es_un_uid():
    um.registrar_dia(_f(0), 1.0)
    assert not any(u.startswith("umbral_movil") for u in list_uids())


from conftest import _artefactos_reales  # noqa: E402

reales = pytest.mark.skipif(not _artefactos_reales(), reason="sin artefactos de modelo")


def _evento(uid, i, t):
    return {"id": i, "time": t.isoformat().replace("+00:00", "Z"), "uid": uid, "uidType": "username",
            "type": "file_accessed", "params": {}}


def _correr(monkeypatch, uid, flag):
    os.environ["SCORING_API_KEY"] = ""
    os.environ["SCORING_ADMIN_KEY"] = ""
    if flag:
        monkeypatch.setenv("SCORING_UMBRAL_MOVIL", "1")
    else:
        monkeypatch.delenv("SCORING_UMBRAL_MOVIL", raising=False)
    from fastapi.testclient import TestClient
    from app.scoring.main import app
    from app.scoring.redis_state import reset_state
    reset_state(uid)
    base = datetime.now(timezone.utc).replace(hour=9, minute=0, second=0, microsecond=0) - timedelta(days=5)
    with TestClient(app) as client:
        for d in range(3):
            for m in range(3):
                assert client.post("/eventos", json=_evento(uid, d * 3 + m, base + timedelta(days=d, minutes=m))).status_code == 200
        score = client.get(f"/usuarios/{uid}/score").json()
        lista = get_redis_client().lrange(um.UMBRAL_MOVIL_KEY, 0, -1)
    return score, lista


@reales
def test_flag_apagado_no_registra_ni_expone(monkeypatch):
    score, lista = _correr(monkeypatch, "test-umbral-movil-off", False)
    assert lista == [] and score["umbral_movil"] is None and score["supera_umbral_movil"] is None


@reales
def test_flag_prendido_registra_dias_cerrados_y_expone(monkeypatch):
    off, _ = _correr(monkeypatch, "test-umbral-movil-a", False)
    on, lista = _correr(monkeypatch, "test-umbral-movil-b", True)
    assert len(lista) == 2  # 3 días, 2 cerrados
    assert on["umbral_movil"] == 60.88 and on["umbral_movil_cold_start"] is True
    assert (on["risk_score_hibrido"], on["nivel_sugerido"]) == (off["risk_score_hibrido"], off["nivel_sugerido"])

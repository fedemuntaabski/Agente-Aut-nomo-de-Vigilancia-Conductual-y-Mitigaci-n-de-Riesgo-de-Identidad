"""Auditoria v7, §1 punto 2 (RF-13): PUT /config/umbrales no puede dejar
`acciones`/`notif_niveles` desalineados con los niveles nuevos, y un nivel
sin accion configurada cae a "alertar" en vez de KeyError -> 400.

Mismo patron de sys.path/env que test_hybrid_service_backdated.py.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import hybrid_service  # noqa: E402
from app.scoring.config_store import (  # noqa: E402
    ACCIONES_REDIS_KEY,
    NOTIF_NIVELES_REDIS_KEY,
    UMBRALES_REDIS_KEY,
)
from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import get_redis_client, reset_state  # noqa: E402

pytestmark = pytest.mark.usefixtures("artefactos_stub")

KEYS = (UMBRALES_REDIS_KEY, ACCIONES_REDIS_KEY, NOTIF_NIVELES_REDIS_KEY)

UMBRALES_4 = {"bajo": [0, 40], "medio": [40, 70], "alto": [70, 90], "critico": [90, 100.0001]}
UMBRALES_5 = {"bajo": [0, 40], "medio": [40, 70], "alto": [70, 90], "critico": [90, 95], "extremo": [95, 100.0001]}
ACCIONES_5 = {"bajo": "alertar", "medio": "alertar", "alto": "alertar", "critico": "terminar_procesos",
              "extremo": "terminar_y_denegar"}
NOTIF_5 = {"bajo": False, "medio": True, "alto": True, "critico": True, "extremo": True}


@pytest.fixture(autouse=True)
def _config_limpia():
    redis = get_redis_client()
    for key in KEYS:
        redis.delete(key)
    yield
    for key in KEYS:
        redis.delete(key)


def _snapshot() -> dict:
    redis = get_redis_client()
    return {key: redis.get(key) for key in KEYS}


def test_cambio_de_niveles_sin_acciones_devuelve_400_y_no_cambia_nada():
    with TestClient(app) as client:
        resp = client.put("/config/umbrales", json=UMBRALES_5)
    assert resp.status_code == 400
    assert "acciones" in resp.json()["detail"]
    assert _snapshot() == {key: None for key in KEYS}


def test_cambio_de_niveles_con_acciones_y_notif_validos_persiste_los_tres():
    with TestClient(app) as client:
        resp = client.put("/config/umbrales", json={**UMBRALES_5, "acciones": ACCIONES_5, "notif_niveles": NOTIF_5})
        assert resp.status_code == 200
        assert set(resp.json()) == set(UMBRALES_5)
        assert set(client.get("/config/umbrales").json()) == set(UMBRALES_5)
        assert client.get("/config/acciones").json() == ACCIONES_5
        assert client.get("/config/notificaciones").json()["notif_niveles"] == NOTIF_5


def test_acciones_invalidas_devuelve_400_y_no_cambia_nada():
    acciones_malas = {**ACCIONES_5, "extremo": "accion_inexistente"}
    with TestClient(app) as client:
        resp = client.put("/config/umbrales", json={**UMBRALES_5, "acciones": acciones_malas, "notif_niveles": NOTIF_5})
    assert resp.status_code == 400
    assert _snapshot() == {key: None for key in KEYS}


def test_acciones_con_niveles_viejos_devuelve_400_y_no_cambia_nada():
    acciones_viejas = {"bajo": "alertar", "medio": "alertar", "alto": "alertar", "critico": "alertar"}
    with TestClient(app) as client:
        resp = client.put("/config/umbrales", json={**UMBRALES_5, "acciones": acciones_viejas, "notif_niveles": NOTIF_5})
    assert resp.status_code == 400
    assert _snapshot() == {key: None for key in KEYS}


def test_solo_rangos_se_comporta_como_antes():
    rangos = {"bajo": [0, 30], "medio": [30, 60], "alto": [60, 85], "critico": [85, 100.0001]}
    get_redis_client().set(ACCIONES_REDIS_KEY, json.dumps({"bajo": "alertar", "medio": "alertar",
                                                            "alto": "alertar", "critico": "alertar"}))
    antes = _snapshot()
    with TestClient(app) as client:
        resp = client.put("/config/umbrales", json=rangos)
    assert resp.status_code == 200
    despues = _snapshot()
    assert json.loads(despues[UMBRALES_REDIS_KEY]) == rangos
    assert despues[ACCIONES_REDIS_KEY] == antes[ACCIONES_REDIS_KEY]
    assert despues[NOTIF_NIVELES_REDIS_KEY] is None


def test_body_actual_del_frontend_sigue_valido_con_4_niveles():
    with TestClient(app) as client:
        resp = client.put("/config/umbrales", json=UMBRALES_4)
    assert resp.status_code == 200
    assert resp.json() == UMBRALES_4


def test_evento_en_nivel_sin_accion_usa_alertar_y_no_devuelve_400(monkeypatch, caplog, requiere_artefactos_reales):
    uid = "test-config-umbrales-nivel-sin-accion"
    reset_state(uid)
    monkeypatch.setattr(hybrid_service, "get_acciones", lambda: {})
    monkeypatch.setattr(hybrid_service, "get_notif_niveles", lambda: {})
    caplog.set_level("WARNING", logger="app.scoring.hybrid_service")
    evento = {
        "id": 1,
        "time": datetime.now(timezone.utc).isoformat(),
        "uid": uid,
        "uidType": "username",
        "type": "file_created",  # recurso sensible: usa el mapeo nivel->accion aun en aprendizaje
        "params": {"file": "confidencial/doc.txt"},
    }
    with TestClient(app) as client:
        resp = client.post("/eventos", json=evento)
    reset_state(uid)
    assert resp.status_code == 200
    assert resp.json()["accion_id"] == "alertar"
    assert any("sin accion configurada" in r.getMessage() for r in caplog.records)

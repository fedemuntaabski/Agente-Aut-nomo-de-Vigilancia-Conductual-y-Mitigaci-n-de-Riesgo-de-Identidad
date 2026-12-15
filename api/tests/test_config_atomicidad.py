"""CU-02 4a: un PUT de config invalido no modifica la politica vigente.

PUT /config/notificaciones y PUT /config/reentrenamiento escribian un campo
antes de validar el siguiente; ahora validan todo antes del primer write.
Mismo patron de sys.path/env que test_config_umbrales_put.py.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring.config_store import (  # noqa: E402
    ACCIONES_REDIS_KEY,
    EMAILS_ADMIN_REDIS_KEY,
    NOTIF_NIVELES_REDIS_KEY,
    REENTRENAMIENTO_REDIS_KEY,
    UMBRALES_REDIS_KEY,
)
from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import get_redis_client  # noqa: E402

pytestmark = pytest.mark.usefixtures("artefactos_stub")

KEYS = (UMBRALES_REDIS_KEY, ACCIONES_REDIS_KEY, NOTIF_NIVELES_REDIS_KEY, EMAILS_ADMIN_REDIS_KEY,
        REENTRENAMIENTO_REDIS_KEY)

NOTIF_OK = {"bajo": False, "medio": True, "alto": True, "critico": False}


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


def test_notificaciones_invalidas_no_cambian_emails_ni_niveles():
    with TestClient(app) as client:
        assert client.put("/config/notificaciones",
                          json={"emails_admin": ["a@x.com"], "notif_niveles": NOTIF_OK}).status_code == 200
        antes = client.get("/config/notificaciones").json()
        snapshot = _snapshot()

        resp = client.put("/config/notificaciones",
                          json={"emails_admin": ["b@x.com"], "notif_niveles": {"bajo": False, "medio": True}})
        assert resp.status_code == 400
        assert "notif_niveles" in resp.json()["detail"]
        assert client.get("/config/notificaciones").json() == antes
        assert _snapshot() == snapshot


def test_notificaciones_con_email_invalido_no_cambian_niveles():
    with TestClient(app) as client:
        client.put("/config/notificaciones", json={"emails_admin": ["a@x.com"], "notif_niveles": NOTIF_OK})
        antes = client.get("/config/notificaciones").json()
        nuevos = {**NOTIF_OK, "bajo": True}

        resp = client.put("/config/notificaciones", json={"emails_admin": ["no-es-un-email"], "notif_niveles": nuevos})
        assert resp.status_code == 400
        assert "email" in resp.json()["detail"]
        assert client.get("/config/notificaciones").json() == antes


def test_notificaciones_validas_persisten_ambos_campos():
    with TestClient(app) as client:
        resp = client.put("/config/notificaciones", json={"emails_admin": ["b@x.com"], "notif_niveles": NOTIF_OK})
        assert resp.status_code == 200
        assert client.get("/config/notificaciones").json() == {"emails_admin": ["b@x.com"], "notif_niveles": NOTIF_OK}


def test_reentrenamiento_con_ventana_invalida_no_cambia_periodo_ni_flag():
    with TestClient(app) as client:
        assert client.put("/config/reentrenamiento",
                          json={"periodo_dias": 30, "reentrenamiento_automatico": False,
                                "ventana_horaria": "22:00-02:00"}).status_code == 200
        antes = client.get("/config/reentrenamiento").json()
        snapshot = _snapshot()

        resp = client.put("/config/reentrenamiento",
                          json={"periodo_dias": 7, "reentrenamiento_automatico": True, "ventana_horaria": "99:99"})
        assert resp.status_code == 400
        assert "ventana_horaria" in resp.json()["detail"]
        assert client.get("/config/reentrenamiento").json() == antes
        assert _snapshot() == snapshot


def test_reentrenamiento_con_periodo_invalido_no_cambia_nada():
    with TestClient(app) as client:
        antes = client.get("/config/reentrenamiento").json()
        resp = client.put("/config/reentrenamiento",
                          json={"periodo_dias": 0, "reentrenamiento_automatico": True, "ventana_horaria": "01:00-03:00"})
        assert resp.status_code == 400
        assert client.get("/config/reentrenamiento").json() == antes
        assert _snapshot()[REENTRENAMIENTO_REDIS_KEY] is None


def test_reentrenamiento_valido_persiste_los_tres_campos():
    with TestClient(app) as client:
        resp = client.put("/config/reentrenamiento",
                          json={"periodo_dias": 7, "reentrenamiento_automatico": True, "ventana_horaria": "01:00-03:00"})
        assert resp.status_code == 200
        data = client.get("/config/reentrenamiento").json()
        assert (data["periodo_dias"], data["reentrenamiento_automatico"], data["ventana_horaria"]) == (
            7, True, "01:00-03:00")


def test_reentrenamiento_sin_el_flag_preserva_el_valor_vigente():
    with TestClient(app) as client:
        client.put("/config/reentrenamiento",
                   json={"periodo_dias": 7, "reentrenamiento_automatico": True, "ventana_horaria": None})
        resp = client.put("/config/reentrenamiento", json={"periodo_dias": 14, "ventana_horaria": "01:00-03:00"})
        assert resp.status_code == 200
        assert resp.json()["reentrenamiento_automatico"] is True
        data = client.get("/config/reentrenamiento").json()
        assert (data["periodo_dias"], data["reentrenamiento_automatico"], data["ventana_horaria"]) == (
            14, True, "01:00-03:00")


def test_reentrenamiento_con_flag_explicito_false_lo_apaga():
    with TestClient(app) as client:
        client.put("/config/reentrenamiento", json={"periodo_dias": 7, "reentrenamiento_automatico": True})
        client.put("/config/reentrenamiento", json={"periodo_dias": 7, "reentrenamiento_automatico": False})
        assert client.get("/config/reentrenamiento").json()["reentrenamiento_automatico"] is False


def test_reentrenamiento_sin_flag_ni_valor_previo_queda_en_false():
    with TestClient(app) as client:
        resp = client.put("/config/reentrenamiento", json={"periodo_dias": 7})
        assert resp.status_code == 200
        assert resp.json()["reentrenamiento_automatico"] is False
        assert client.get("/config/reentrenamiento").json()["reentrenamiento_automatico"] is False

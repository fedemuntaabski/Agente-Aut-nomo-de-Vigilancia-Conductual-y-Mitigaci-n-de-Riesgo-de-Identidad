"""RF-17: cada PUT /config/* exitoso de umbrales, acciones, notificaciones,
reentrenamiento y aprendizaje deja su fila de auditoria desde la API, con el
before leido del store antes de escribir. `write_audit_entry` se espia, no se
toca Postgres. Mismo patron de sys.path/env que test_config_umbrales_put.py.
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

from app.scoring import routes  # noqa: E402
from app.scoring.config_store import (  # noqa: E402
    ACCIONES_REDIS_KEY,
    EMAILS_ADMIN_REDIS_KEY,
    NOTIF_NIVELES_REDIS_KEY,
    REENTRENAMIENTO_REDIS_KEY,
    UMBRAL_APRENDIZAJE_REDIS_KEY,
    UMBRALES_REDIS_KEY,
)
from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import get_redis_client  # noqa: E402

pytestmark = pytest.mark.usefixtures("artefactos_stub")

KEYS = (UMBRALES_REDIS_KEY, ACCIONES_REDIS_KEY, NOTIF_NIVELES_REDIS_KEY, EMAILS_ADMIN_REDIS_KEY,
        REENTRENAMIENTO_REDIS_KEY, UMBRAL_APRENDIZAJE_REDIS_KEY)

UMBRALES_A = {"bajo": [0, 40], "medio": [40, 70], "alto": [70, 90], "critico": [90, 100.0001]}
UMBRALES_B = {"bajo": [0, 30], "medio": [30, 60], "alto": [60, 85], "critico": [85, 100.0001]}
ACCIONES_A = {"bajo": "alertar", "medio": "alertar", "alto": "alertar", "critico": "terminar_y_denegar"}
ACCIONES_B = {"bajo": "alertar", "medio": "alertar", "alto": "terminar_procesos", "critico": "terminar_y_denegar"}
NOTIF_A = {"bajo": False, "medio": True, "alto": False, "critico": False}
NOTIF_B = {"bajo": False, "medio": True, "alto": True, "critico": True}

# Calculados con la implementacion JS original (lib/auditLog.ts, shortHash).
FNV_VECTORES = {"admin-k": "07678870", "a": "e40c292c", "clave-ñ": "f3a199e2"}


@pytest.fixture(autouse=True)
def _config_limpia():
    redis = get_redis_client()
    for key in KEYS:
        redis.delete(key)
    yield
    for key in KEYS:
        redis.delete(key)


@pytest.fixture
def filas(monkeypatch):
    registradas = []
    monkeypatch.setattr(routes, "write_audit_entry", lambda *args: registradas.append(args))
    return registradas


@pytest.mark.parametrize("key,esperado", FNV_VECTORES.items())
def test_actor_replica_el_fnv1a_del_frontend(key, esperado):
    assert routes._actor_desde_key(key) == esperado


@pytest.mark.parametrize("key", [None, ""])
def test_actor_sin_key(key):
    assert routes._actor_desde_key(key) == "sin-key"


def test_put_umbrales_audita_before_real_y_after_con_actor(filas):
    with TestClient(app) as client:
        client.put("/config/umbrales", json=UMBRALES_A)
        filas.clear()
        resp = client.put("/config/umbrales", json=UMBRALES_B, headers={"X-API-Key": "admin-k"})
    assert resp.status_code == 200
    assert filas == [("umbrales", "07678870", UMBRALES_A, UMBRALES_B)]


UMBRALES_5 = {"bajo": [0, 40], "medio": [40, 70], "alto": [70, 90], "critico": [90, 95], "extremo": [95, 100.0001]}
ACCIONES_5 = {**ACCIONES_A, "critico": "terminar_procesos", "extremo": "terminar_y_denegar"}
NOTIF_5 = {**NOTIF_B, "extremo": True}


def test_put_umbrales_con_acciones_y_notif_audita_un_form_por_cada_uno(filas):
    with TestClient(app) as client:
        client.put("/config/umbrales", json=UMBRALES_A)
        client.put("/config/acciones", json=ACCIONES_A)
        client.put("/config/notificaciones", json={"emails_admin": ["a@x.com"], "notif_niveles": NOTIF_A})
        filas.clear()
        resp = client.put("/config/umbrales", json={**UMBRALES_5, "acciones": ACCIONES_5, "notif_niveles": NOTIF_5})
    assert resp.status_code == 200
    assert filas == [
        ("umbrales", "sin-key", UMBRALES_A, UMBRALES_5),
        ("acciones", "sin-key", ACCIONES_A, ACCIONES_5),
        ("notificaciones", "sin-key",
         {"emails_admin": ["a@x.com"], "notif_niveles": NOTIF_A},
         {"emails_admin": ["a@x.com"], "notif_niveles": NOTIF_5}),
    ]


def test_put_umbrales_con_niveles_nuevos_rechazado_no_audita_nada(filas):
    with TestClient(app) as client:
        assert client.put("/config/umbrales", json={**UMBRALES_5, "acciones": ACCIONES_5}).status_code == 400
    assert filas == []


def test_put_acciones_audita_before_real_y_after(filas):
    with TestClient(app) as client:
        client.put("/config/acciones", json=ACCIONES_A)
        filas.clear()
        resp = client.put("/config/acciones", json=ACCIONES_B)
    assert resp.status_code == 200
    assert filas == [("acciones", "sin-key", ACCIONES_A, ACCIONES_B)]


def test_put_notificaciones_audita_before_real_y_after(filas):
    with TestClient(app) as client:
        client.put("/config/notificaciones", json={"emails_admin": ["a@x.com"], "notif_niveles": NOTIF_A})
        filas.clear()
        resp = client.put("/config/notificaciones", json={"emails_admin": ["b@x.com"], "notif_niveles": NOTIF_B})
    assert resp.status_code == 200
    assert filas == [(
        "notificaciones", "sin-key",
        {"emails_admin": ["a@x.com"], "notif_niveles": NOTIF_A},
        {"emails_admin": ["b@x.com"], "notif_niveles": NOTIF_B},
    )]


def test_put_reentrenamiento_audita_before_real_y_after(filas):
    with TestClient(app) as client:
        client.put("/config/reentrenamiento",
                   json={"periodo_dias": 30, "reentrenamiento_automatico": False, "ventana_horaria": None})
        filas.clear()
        resp = client.put("/config/reentrenamiento",
                          json={"periodo_dias": 7, "reentrenamiento_automatico": True, "ventana_horaria": "01:00-03:00"})
    assert resp.status_code == 200
    assert filas == [(
        "reentrenamiento", "sin-key",
        {"periodo_dias": 30, "reentrenamiento_automatico": False, "ventana_horaria": None},
        {"periodo_dias": 7, "reentrenamiento_automatico": True, "ventana_horaria": "01:00-03:00"},
    )]


def test_put_aprendizaje_audita_before_real_y_after(filas):
    with TestClient(app) as client:
        client.put("/config/aprendizaje", json={"umbral_usuario_nuevo_total_events": 50})
        filas.clear()
        resp = client.put("/config/aprendizaje", json={"umbral_usuario_nuevo_total_events": 80})
    assert resp.status_code == 200
    assert filas == [(
        "aprendizaje", "sin-key",
        {"umbral_usuario_nuevo_total_events": 50},
        {"umbral_usuario_nuevo_total_events": 80},
    )]


def test_put_invalido_no_audita(filas):
    with TestClient(app) as client:
        assert client.put("/config/acciones", json={**ACCIONES_A, "bajo": "inventada"}).status_code == 400
        assert client.put("/config/aprendizaje", json={"umbral_usuario_nuevo_total_events": 0}).status_code == 400
    assert filas == []


def test_si_la_auditoria_falla_el_put_sigue_ok(monkeypatch):
    def explota(*args):
        raise RuntimeError("postgres caido")

    monkeypatch.setattr(routes, "write_audit_entry", explota)
    with TestClient(app) as client:
        resp = client.put("/config/aprendizaje", json={"umbral_usuario_nuevo_total_events": 60})
        assert resp.status_code == 200
        assert client.get("/config/aprendizaje").json() == {"umbral_usuario_nuevo_total_events": 60}

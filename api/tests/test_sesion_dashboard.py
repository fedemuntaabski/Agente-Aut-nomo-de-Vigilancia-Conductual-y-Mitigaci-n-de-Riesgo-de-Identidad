"""Token de sesion opaco del dashboard (informes_codigo_e75/02_seguridad.md,
seccion 3, opcion a): el login devuelve un token y no la key fija, el token
vence, el de operador no entra al tier admin y el logout lo invalida. Redis
en memoria y app SIN lifespan (no carga modelos): /config/aprendizaje no usa
artefactos.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import main as scoring_main  # noqa: E402
from app.scoring import routes  # noqa: E402
from app.scoring.auth import _session_key  # noqa: E402
from app.scoring.redis_state import SESSION_KEY_PREFIX, get_redis_client, list_uids  # noqa: E402

ADMIN_KEY = "admin-key-test"
API_KEY = "dashboard-key-test"
PASSWORD = "password-propia-123"
APRENDIZAJE = "/config/aprendizaje"


def _borrar_sesiones():
    redis = get_redis_client()
    for key in list(redis.scan_iter(match=f"scoring:{SESSION_KEY_PREFIX}*")):
        redis.delete(key)


@pytest.fixture(autouse=True)
def _entorno(monkeypatch):
    monkeypatch.delenv("SCORING_STRICT_AUTH", raising=False)
    monkeypatch.setenv("SCORING_ADMIN_KEY", ADMIN_KEY)
    monkeypatch.setenv("SCORING_API_KEY", API_KEY)
    monkeypatch.setenv("ADMIN_PASSWORD", PASSWORD)
    monkeypatch.setenv("OPERADOR_PASSWORD", PASSWORD)
    _borrar_sesiones()
    yield
    _borrar_sesiones()


@pytest.fixture
def client():
    return TestClient(scoring_main.create_scoring_app())


def _token(client, usuario):
    resp = client.post("/auth/login", json={"username": usuario, "password": PASSWORD})
    assert resp.status_code == 200
    return resp.json()["api_key"]


def _get(client, key):
    return client.get(APRENDIZAJE, headers={"X-API-Key": key}).status_code


def _put(client, key):
    body = {"umbral_usuario_nuevo_total_events": 20}
    return client.put(APRENDIZAJE, json=body, headers={"X-API-Key": key}).status_code


@pytest.mark.parametrize("usuario", ["admin", "operador"])
def test_login_devuelve_token_y_no_la_key(client, usuario):
    token = _token(client, usuario)
    assert token not in (ADMIN_KEY, API_KEY)
    assert _get(client, token) == 200


def test_token_admin_pasa_el_tier_admin(client):
    assert _put(client, _token(client, "admin")) == 200


def test_token_operador_da_403_en_el_tier_admin(client):
    assert _put(client, _token(client, "operador")) == 403


def test_token_vencido_da_401_y_se_borra(client):
    token = _token(client, "admin")
    redis = get_redis_client()
    redis.set(_session_key(token), json.dumps({"role": "admin", "expira_epoch": 0}))
    assert _get(client, token) == 401
    assert redis.get(_session_key(token)) is None
    assert _put(client, token) == 403


def test_logout_invalida_el_token(client):
    token = _token(client, "admin")
    assert client.post("/auth/logout", headers={"X-API-Key": token}).status_code == 204
    assert _get(client, token) == 401
    # 204 tambien sin header.
    assert client.post("/auth/logout").status_code == 204


def test_key_fija_sigue_funcionando_para_scripts(client):
    assert _get(client, API_KEY) == 200
    assert _put(client, ADMIN_KEY) == 200
    assert _put(client, API_KEY) == 403


def test_token_inventado_da_401(client):
    assert _get(client, "token-que-no-existe") == 401


def test_list_uids_no_lista_sesiones(client):
    token = _token(client, "admin")
    assert get_redis_client().get(_session_key(token)) is not None
    assert not any(uid.startswith(SESSION_KEY_PREFIX) for uid in list_uids())


def test_auditoria_de_un_token_dice_el_rol(client):
    token = _token(client, "admin")
    assert routes._actor_desde_key(token).startswith("sesion-admin-")
    assert routes._actor_desde_key(ADMIN_KEY) == routes._actor_desde_key(ADMIN_KEY)[-8:]

"""Informe 18, riesgo 2: el reset de un uid no debe tocar las claves de sesion
(`scoring:session:*`) ni las de agente (`scoring:agent_key:*`). Login admin ->
reset de un uid -> el token sigue valido y la agent key tambien; idem con
DELETE /usuarios/{uid}. Redis en memoria y app SIN lifespan (no carga modelos)."""
import hashlib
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
from app.scoring.auth import require_agent_key  # noqa: E402
from app.scoring.redis_state import (  # noqa: E402
    AGENT_KEY_PREFIX, SESSION_KEY_PREFIX, UserScoringState, get_redis_client, list_uids, save_state,
)

ADMIN_KEY = "admin-key-test"
PASSWORD = "password-propia-123"
AGENT_KEY = "agente-reset-test"
UID = "uid-reset-test"


def _claves(prefijo):
    return sorted(get_redis_client().scan_iter(match=f"scoring:{prefijo}*"))


def _limpiar():
    redis = get_redis_client()
    for prefijo in (SESSION_KEY_PREFIX, AGENT_KEY_PREFIX):
        for key in _claves(prefijo):
            redis.delete(key)
    redis.delete(f"scoring:{UID}")


@pytest.fixture(autouse=True)
def _entorno(monkeypatch):
    monkeypatch.delenv("SCORING_STRICT_AUTH", raising=False)
    monkeypatch.setenv("SCORING_ADMIN_KEY", ADMIN_KEY)
    monkeypatch.setenv("SCORING_API_KEY", "")
    monkeypatch.setenv("ADMIN_PASSWORD", PASSWORD)
    monkeypatch.setenv("OPERADOR_PASSWORD", PASSWORD)
    monkeypatch.setattr(routes, "delete_historial", lambda uid: 0)  # sin Postgres
    _limpiar()
    yield
    _limpiar()


@pytest.fixture
def client():
    return TestClient(scoring_main.create_scoring_app())


def _preparar(client):
    """Sesion admin + agent key en Redis + un uid con estado. Devuelve el token."""
    token = client.post("/auth/login", json={"username": "admin", "password": PASSWORD}).json()["api_key"]
    h = hashlib.sha256(AGENT_KEY.encode("utf-8")).hexdigest()
    get_redis_client().set(f"scoring:{AGENT_KEY_PREFIX}{h}", json.dumps(
        {"agent_id": "agente-test", "enabled": True, "created_at": "2026-10-10T00:00:00Z", "label": None}))
    state = UserScoringState()
    state.total_events = 5
    save_state(UID, state)
    assert UID in list_uids()
    return token


def _verificar_intactas(client, token, sesiones, agentes):
    assert _claves(SESSION_KEY_PREFIX) == sesiones and len(sesiones) == 1
    assert _claves(AGENT_KEY_PREFIX) == agentes and len(agentes) == 1
    assert client.get("/config/notificaciones", headers={"X-API-Key": token}).status_code == 200
    assert require_agent_key(x_api_key=AGENT_KEY)["agent_id"] == "agente-test"


def test_reset_de_un_uid_no_invalida_sesion_ni_agent_key(client):
    token = _preparar(client)
    sesiones, agentes = _claves(SESSION_KEY_PREFIX), _claves(AGENT_KEY_PREFIX)

    resp = client.post(f"/usuarios/{UID}/reset", headers={"X-API-Key": token})

    assert resp.status_code == 200 and resp.json() == {"uid": UID, "reset": True}
    assert UID not in list_uids()  # el reset hizo su trabajo
    _verificar_intactas(client, token, sesiones, agentes)


def test_delete_de_un_uid_no_invalida_sesion_ni_agent_key(client):
    token = _preparar(client)
    sesiones, agentes = _claves(SESSION_KEY_PREFIX), _claves(AGENT_KEY_PREFIX)

    resp = client.delete(f"/usuarios/{UID}", headers={"X-API-Key": token})

    assert resp.status_code == 204
    assert UID not in list_uids()
    _verificar_intactas(client, token, sesiones, agentes)

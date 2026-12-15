"""Tier agente (RF 2.3) sin artefactos de modelo: Redis en memoria
(SCORING_FAKE_REDIS) y la app creada SIN lifespan (no entrar con `with
TestClient`, que es lo que carga los modelos). Mismo patron que
test_deploy_flags.py.
"""
import hashlib
import json
import os
from datetime import datetime, timezone
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import main as scoring_main  # noqa: E402
from app.scoring.redis_state import AGENT_KEY_PREFIX, get_redis_client  # noqa: E402

ADMIN = "admin-key-test"
AGENT = "agent-key-test"


def _borrar_agent_keys():
    redis = get_redis_client()
    for key in list(redis.scan_iter(match=f"scoring:{AGENT_KEY_PREFIX}*")):
        redis.delete(key)


AGENT_VIEJA = "agent-key-sin-uids"


def _provisionar(raw_key: str, enabled: bool = True, uids=("u-test",)) -> None:
    key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    entrada = {"agent_id": "host-test", "enabled": enabled,
               "created_at": "2026-10-02T00:00:00Z", "label": None}
    if uids is not None:
        entrada["uids"] = list(uids)
    get_redis_client().set(f"scoring:{AGENT_KEY_PREFIX}{key_hash}", json.dumps(entrada))


@pytest.fixture(autouse=True)
def _entorno(monkeypatch):
    for var in ("SCORING_API_KEY", "SCORING_ADMIN_KEY", "SCORING_STRICT_AUTH"):
        monkeypatch.delenv(var, raising=False)
    _borrar_agent_keys()
    yield
    _borrar_agent_keys()


# --- POST /usuarios/{uid}/confirmar-accion (RF-10) ----------------------

def _confirmar(client, key, estado="ejecutado", uid="u-test"):
    headers = {"X-API-Key": key} if key else {}
    body = {"accion_id": "terminar_y_denegar", "estado": estado, "detalle": [],
            "timestamp": "2026-10-02T10:00:00Z"}
    return client.post(f"/usuarios/{uid}/confirmar-accion", json=body, headers=headers)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SCORING_ADMIN_KEY", ADMIN)
    _provisionar(AGENT)
    _provisionar(AGENT_VIEJA, uids=None)
    return TestClient(scoring_main.create_scoring_app())


def test_confirmar_accion_acepta_key_de_agente(client):
    resp = _confirmar(client, AGENT)
    assert resp.status_code == 200
    assert resp.json()["registrado"] is True


def test_confirmar_accion_sigue_aceptando_key_de_admin(client):
    assert _confirmar(client, ADMIN).status_code == 200


@pytest.mark.parametrize("key", [None, "key-desconocida"])
def test_confirmar_accion_rechaza_sin_key_valida(client, key):
    assert _confirmar(client, key).status_code == 401


@pytest.mark.parametrize("estado", ["ejecutado", "sin_cambios", "fallido", "parcial"])
def test_confirmar_accion_acepta_los_cuatro_estados(client, estado):
    resp = _confirmar(client, AGENT, estado)
    assert resp.status_code == 200
    assert resp.json()["estado"] == estado


def test_confirmar_accion_rechaza_estado_fuera_del_conjunto(client):
    assert _confirmar(client, AGENT, "inventado").status_code == 422


# --- Validacion cruzada key <-> agent_id/uid (C2 §2) ---------------------
# Los 403 ocurren antes del dedup y del scoring: no hacen falta artefactos.

def test_confirmar_accion_de_uid_ajeno_da_403(client):
    assert _confirmar(client, AGENT, uid="otro-usuario").status_code == 403


def test_confirmar_accion_de_uid_ajeno_con_admin_pasa(client):
    assert _confirmar(client, ADMIN, uid="otro-usuario").status_code == 200


def test_confirmar_accion_con_key_vieja_sin_uids_da_403(client):
    resp = _confirmar(client, AGENT_VIEJA)
    assert resp.status_code == 403
    assert "--uid" in resp.json()["detail"]


def _evento(uid="u-test", agent_id="host-test"):
    params = {} if agent_id is None else {"agent_id": agent_id}
    return {"id": 1, "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "uid": uid, "uidType": "name", "type": "file_written", "params": params}


def _post(client, key, evento):
    return client.post("/eventos", json=evento, headers={"X-API-Key": key})


@pytest.mark.parametrize("agent_id", ["otro-host", None])
def test_evento_con_agent_id_ajeno_o_ausente_da_403(client, agent_id):
    resp = _post(client, AGENT, _evento(agent_id=agent_id))
    assert resp.status_code == 403
    assert "agent_id" in resp.json()["detail"]


def test_evento_de_uid_ajeno_da_403(client):
    resp = _post(client, AGENT, _evento(uid="otro-usuario"))
    assert resp.status_code == 403
    assert "uid" in resp.json()["detail"]


def test_evento_con_key_vieja_sin_uids_da_403(client):
    resp = _post(client, AGENT_VIEJA, _evento())
    assert resp.status_code == 403
    assert "--uid" in resp.json()["detail"]


# --- Modo estricto (SCORING_STRICT_AUTH=1, el de la EC2): la admin key no
# sirve en los endpoints del agente; en modo local sigue aceptada (arriba).

def test_estricto_admin_key_da_403_en_eventos(client, monkeypatch):
    monkeypatch.setenv("SCORING_STRICT_AUTH", "1")
    resp = _post(client, ADMIN, _evento())
    assert resp.status_code == 403
    assert "administración" in resp.json()["detail"]


def test_estricto_admin_key_da_403_en_confirmar_accion(client, monkeypatch):
    monkeypatch.setenv("SCORING_STRICT_AUTH", "1")
    resp = _confirmar(client, ADMIN)
    assert resp.status_code == 403
    assert "administración" in resp.json()["detail"]


def test_estricto_agent_key_ligada_al_uid_pasa(client, monkeypatch):
    monkeypatch.setenv("SCORING_STRICT_AUTH", "1")
    assert _confirmar(client, AGENT).status_code == 200


def test_estricto_agent_key_con_uid_ajeno_sigue_dando_403(client, monkeypatch):
    monkeypatch.setenv("SCORING_STRICT_AUTH", "1")
    assert _confirmar(client, AGENT, uid="otro-usuario").status_code == 403
    assert _post(client, AGENT, _evento(uid="otro-usuario")).status_code == 403

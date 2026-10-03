"""Tier agente (RF 2.3) sin artefactos de modelo: Redis en memoria
(SCORING_FAKE_REDIS) y la app creada SIN lifespan (no entrar con `with
TestClient`, que es lo que carga los modelos). Mismo patron que
test_deploy_flags.py.
"""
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
from app.scoring.redis_state import AGENT_KEY_PREFIX, get_redis_client  # noqa: E402

ADMIN = "admin-key-test"
AGENT = "agent-key-test"


def _borrar_agent_keys():
    redis = get_redis_client()
    for key in list(redis.scan_iter(match=f"scoring:{AGENT_KEY_PREFIX}*")):
        redis.delete(key)


def _provisionar(raw_key: str, enabled: bool = True) -> None:
    key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    get_redis_client().set(
        f"scoring:{AGENT_KEY_PREFIX}{key_hash}",
        json.dumps({"agent_id": "host-test", "enabled": enabled,
                    "created_at": "2026-10-02T00:00:00Z", "label": None}),
    )


@pytest.fixture(autouse=True)
def _entorno(monkeypatch):
    for var in ("SCORING_API_KEY", "SCORING_ADMIN_KEY", "SCORING_STRICT_AUTH"):
        monkeypatch.delenv(var, raising=False)
    _borrar_agent_keys()
    yield
    _borrar_agent_keys()


# --- POST /usuarios/{uid}/confirmar-accion (RF-10) ----------------------

def _confirmar(client, key, estado="ejecutado"):
    headers = {"X-API-Key": key} if key else {}
    body = {"accion_id": "terminar_y_denegar", "estado": estado, "detalle": [],
            "timestamp": "2026-10-02T10:00:00Z"}
    return client.post("/usuarios/u-test/confirmar-accion", json=body, headers=headers)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SCORING_ADMIN_KEY", ADMIN)
    _provisionar(AGENT)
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

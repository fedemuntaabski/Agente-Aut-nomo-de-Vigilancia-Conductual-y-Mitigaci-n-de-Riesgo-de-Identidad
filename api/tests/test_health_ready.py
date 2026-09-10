"""Test de GET /health/ready (readiness probe para orquestador).

Ademas del status code de /health/ready, cada caso degradado verifica que
/health siga devolviendo 200 con status="degraded": ese es el contrato que
justifica tener un endpoint separado (ver
docs/general/fix_dockerfile_api_health_ready_20260910.md).
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import redis  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import routes  # noqa: E402
from app.scoring.main import app  # noqa: E402


class _RedisCaido:
    def ping(self):
        raise redis.exceptions.ConnectionError("redis caido simulado")


def _artefactos_no_cargados():
    raise RuntimeError("Artefactos no cargados todavia")


def test_sano_devuelve_200_ready():
    with TestClient(app) as client:
        resp = client.get("/health/ready")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ready", "artefactos_cargados": True, "redis_ok": True}


def test_redis_caido_devuelve_503_y_health_sigue_200(monkeypatch):
    monkeypatch.setattr(routes, "get_redis_client", lambda: _RedisCaido())
    with TestClient(app) as client:
        ready = client.get("/health/ready")
        health = client.get("/health")
    assert ready.status_code == 503
    assert ready.json() == {"status": "not_ready", "artefactos_cargados": True, "redis_ok": False}
    assert health.status_code == 200
    assert health.json()["status"] == "degraded"


def test_artefactos_no_cargados_devuelve_503_y_health_sigue_200(monkeypatch):
    monkeypatch.setattr(routes, "get_artifacts", _artefactos_no_cargados)
    with TestClient(app) as client:
        ready = client.get("/health/ready")
        health = client.get("/health")
    assert ready.status_code == 503
    assert ready.json()["artefactos_cargados"] is False
    assert health.status_code == 200
    assert health.json()["status"] == "degraded"

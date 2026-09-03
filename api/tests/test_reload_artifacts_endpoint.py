"""Test de POST /admin/reload-artifacts (AWS migration prep, Parte 1).

Unico archivo de tests que necesita SCORING_ADMIN_KEY con un valor real
(los demas la dejan vacia para ejercitar el fail-open, ver
test_hybrid_service_backdated.py) -- por eso NO se setea a nivel de modulo
(un os.environ[...] en import time sobrevive a la fase de collection de
pytest y contamina la ejecucion de otros archivos de test que corren
despues, ya vivido: rompio 2 tests de otros archivos por dejar la API en
modo no-fail-open durante toda la sesion de pytest). Se setea con
monkeypatch.setenv() dentro de cada test, scoped y revertido automaticamente
al terminar ese test. Confirmado en auth.py: os.getenv se lee en cada
request (no cacheado en import), asi que alcanza con setearla antes de la
request, sin importlib.reload.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import routes  # noqa: E402
from app.scoring.main import app  # noqa: E402

ADMIN_KEY = "test-admin-key-reload"


def test_sin_key_devuelve_403(monkeypatch):
    monkeypatch.setenv("SCORING_ADMIN_KEY", ADMIN_KEY)
    with TestClient(app) as client:
        resp = client.post("/admin/reload-artifacts")
    assert resp.status_code == 403


def test_key_incorrecta_devuelve_403(monkeypatch):
    monkeypatch.setenv("SCORING_ADMIN_KEY", ADMIN_KEY)
    with TestClient(app) as client:
        resp = client.post("/admin/reload-artifacts", headers={"X-API-Key": "key-equivocada"})
    assert resp.status_code == 403


def test_key_correcta_y_artefactos_sanos_devuelve_200(monkeypatch):
    monkeypatch.setenv("SCORING_ADMIN_KEY", ADMIN_KEY)
    monkeypatch.setattr(routes, "reload_artifacts", lambda: None)
    with TestClient(app) as client:
        resp = client.post("/admin/reload-artifacts", headers={"X-API-Key": ADMIN_KEY})
    assert resp.status_code == 200
    body = resp.json()
    assert body["reloaded"] is True


def test_key_correcta_y_reload_fallido_devuelve_500_sin_crashear(monkeypatch):
    monkeypatch.setenv("SCORING_ADMIN_KEY", ADMIN_KEY)

    def _boom():
        raise RuntimeError("artefacto corrupto simulado")

    monkeypatch.setattr(routes, "reload_artifacts", _boom)
    with TestClient(app) as client:
        resp = client.post("/admin/reload-artifacts", headers={"X-API-Key": ADMIN_KEY})
    assert resp.status_code == 500
    assert "artefacto corrupto simulado" in resp.json()["detail"]

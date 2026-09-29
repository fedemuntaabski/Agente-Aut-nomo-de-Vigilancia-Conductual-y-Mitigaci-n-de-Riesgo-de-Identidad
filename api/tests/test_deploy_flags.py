"""SCORING_DISABLE_DOCS y SCORING_DISABLE_SCHEDULER (despliegue en la EC2).

Ambas flags tienen default apagado (comportamiento de siempre). No cargan
artefactos ni tocan Redis real: el lifespan se ejercita con load_artifacts,
bootstrap_metricas_vigentes y el loop del scheduler reemplazados por espias.
Mismo patron de sys.path/env que test_config_umbrales_put.py.
"""
import asyncio
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import main as scoring_main  # noqa: E402


@pytest.fixture(autouse=True)
def _entorno_limpio(monkeypatch):
    monkeypatch.delenv("SCORING_DISABLE_DOCS", raising=False)
    monkeypatch.delenv("SCORING_DISABLE_SCHEDULER", raising=False)


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_docs_disponibles_por_default(path):
    client = TestClient(scoring_main.create_scoring_app())
    assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_docs_apagadas_con_flag(monkeypatch, path):
    monkeypatch.setenv("SCORING_DISABLE_DOCS", "1")
    client = TestClient(scoring_main.create_scoring_app())
    assert client.get(path).status_code == 404
    # el resto de la API no se ve afectado
    assert client.get("/health").status_code == 200


@pytest.fixture
def lifespan_espiado(monkeypatch):
    """Reemplaza lo pesado del lifespan y cuenta cuantas veces arranca el loop."""
    arranques = []

    async def loop_falso():
        arranques.append(1)
        await asyncio.sleep(3600)

    monkeypatch.setattr(scoring_main, "load_artifacts", lambda: None)
    monkeypatch.setattr(scoring_main, "bootstrap_metricas_vigentes", lambda: None)
    monkeypatch.setattr(scoring_main, "loop_reentrenamiento_periodico", loop_falso)
    return arranques


def test_scheduler_arranca_por_default(lifespan_espiado):
    with TestClient(scoring_main.create_scoring_app()):
        pass
    assert lifespan_espiado == [1]


def test_scheduler_apagado_con_flag(monkeypatch, caplog, lifespan_espiado):
    monkeypatch.setenv("SCORING_DISABLE_SCHEDULER", "1")
    with caplog.at_level(logging.WARNING):
        with TestClient(scoring_main.create_scoring_app()):
            pass
    assert lifespan_espiado == []
    assert "SCORING_DISABLE_SCHEDULER=1" in caplog.text

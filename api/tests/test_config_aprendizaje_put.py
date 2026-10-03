"""RF-24 / HU-12: PUT /config/aprendizaje valida el rango 1-1000 en la API y
un rechazo no cambia el valor vigente. No necesita artefactos de modelo (sin
`with TestClient`, el lifespan no corre). test_auditoria_api.py ya cubre la
auditoria de este PUT; aca se cubre solo la validacion.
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

from app.scoring.config_store import UMBRAL_APRENDIZAJE_REDIS_KEY  # noqa: E402
from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import get_redis_client  # noqa: E402

VIGENTE = 50


@pytest.fixture(autouse=True)
def _config_limpia():
    redis = get_redis_client()
    redis.delete(UMBRAL_APRENDIZAJE_REDIS_KEY)
    yield
    redis.delete(UMBRAL_APRENDIZAJE_REDIS_KEY)


@pytest.fixture
def client():
    return TestClient(app)


def _put(client, valor):
    return client.put("/config/aprendizaje", json={"umbral_usuario_nuevo_total_events": valor})


def _vigente(client):
    return client.get("/config/aprendizaje").json()["umbral_usuario_nuevo_total_events"]


@pytest.mark.parametrize("valor", [1, 1000])
def test_limites_validos_se_guardan(client, valor):
    assert _put(client, valor).status_code == 200
    assert _vigente(client) == valor


@pytest.mark.parametrize("valor,status", [
    (0, 400), (1001, 400),   # fuera de rango: lo rechaza config_store
    (20.5, 422), ("abc", 422),  # tipo invalido: lo rechaza pydantic
], ids=["cero", "1001", "decimal", "texto"])
def test_valor_invalido_se_rechaza_y_el_vigente_no_cambia(client, valor, status):
    assert _put(client, VIGENTE).status_code == 200
    assert _put(client, valor).status_code == status
    assert _vigente(client) == VIGENTE


def test_default_es_20_si_nunca_se_configuro(client):
    assert _vigente(client) == 20

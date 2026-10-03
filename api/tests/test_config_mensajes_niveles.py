"""HU-06: el rechazo de acciones/notif_niveles con niveles que no existen
nombra los niveles sobrantes y los faltantes, no solo los validos."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring.config_store import ACCIONES_REDIS_KEY, NOTIF_NIVELES_REDIS_KEY, UMBRALES_REDIS_KEY  # noqa: E402
from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import get_redis_client  # noqa: E402

pytestmark = pytest.mark.usefixtures("artefactos_stub")

KEYS = (UMBRALES_REDIS_KEY, ACCIONES_REDIS_KEY, NOTIF_NIVELES_REDIS_KEY)


@pytest.fixture(autouse=True)
def _config_limpia():
    redis = get_redis_client()
    for key in KEYS:
        redis.delete(key)
    yield
    for key in KEYS:
        redis.delete(key)


def test_acciones_con_nivel_inexistente_nombra_sobrante_y_faltante():
    acciones = {"bajo": "alertar", "medio": "alertar", "alto": "alertar", "extremo": "alertar"}
    with TestClient(app) as client:
        resp = client.put("/config/acciones", json=acciones)
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail.startswith("acciones debe tener exactamente los mismos niveles que umbrales:")
    assert "sobrantes: ['extremo']" in detail
    assert "faltantes: ['critico']" in detail


def test_notif_niveles_con_nivel_inexistente_nombra_sobrante_y_faltante():
    niveles = {"bajo": False, "medio": True, "alto": False, "extremo": True}
    with TestClient(app) as client:
        resp = client.put("/config/notificaciones", json={"emails_admin": [], "notif_niveles": niveles})
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail.startswith("notif_niveles debe tener exactamente los mismos niveles que umbrales:")
    assert "sobrantes: ['extremo']" in detail
    assert "faltantes: ['critico']" in detail


def test_acciones_con_nivel_de_menos_nombra_el_faltante_y_ningun_sobrante():
    acciones = {"bajo": "alertar", "medio": "alertar", "alto": "alertar"}
    with TestClient(app) as client:
        resp = client.put("/config/acciones", json=acciones)
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert "sobrantes: []" in detail
    assert "faltantes: ['critico']" in detail

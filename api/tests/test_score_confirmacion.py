"""RF-10: GET /usuarios/{uid}/score expone la ultima confirmacion de accion
(detalle acotado a 200 chars por linea). Necesita los artefactos de modelo no
versionados (GET /score da 404 sin eventos); se saltea sin ellos, como
test_cu04_aprendizaje.py.
"""
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring.main import app  # noqa: E402
from app.scoring.paths import REPO_ROOT  # noqa: E402
from app.scoring.redis_state import reset_state  # noqa: E402

UID = "test-score-confirmacion"
_ARTEFACTOS = [
    REPO_ROOT / "scripts" / "models" / nombre
    for nombre in ("isolation_forest.joblib", "lstm_autoencoder.keras", "lstm_threshold.pkl", "lstm_split_users.pkl")
]
pytestmark = pytest.mark.skipif(
    not all(p.exists() for p in _ARTEFACTOS),
    reason="faltan artefactos de modelo no versionados (scripts/models)",
)


@pytest.fixture(autouse=True)
def _limpio():
    reset_state(UID)
    yield
    reset_state(UID)


@pytest.fixture
def client():
    with TestClient(app) as c:
        evento = {
            "id": 1,
            "time": datetime.now(timezone.utc).isoformat(),
            "uid": UID,
            "uidType": "username",
            "type": "file_created",
            "params": {"file": "doc.txt"},
        }
        assert c.post("/eventos", json=evento).status_code == 200
        yield c


def test_score_sin_confirmacion_devuelve_none(client):
    score = client.get(f"/usuarios/{UID}/score").json()
    assert score["last_confirmacion_accion_id"] is None
    assert score["last_confirmacion_estado"] is None
    assert score["last_confirmacion_timestamp"] is None
    assert score["last_confirmacion_detalle"] is None


def test_score_expone_la_ultima_confirmacion_con_detalle_truncado(client):
    body = {
        "accion_id": "terminar_y_denegar",
        "estado": "ejecutado",
        "detalle": ["C:\\" + "x" * 300, "corta"],
        "timestamp": "2026-10-03T10:00:00Z",
    }
    assert client.post(f"/usuarios/{UID}/confirmar-accion", json=body).status_code == 200

    score = client.get(f"/usuarios/{UID}/score").json()
    assert score["last_confirmacion_accion_id"] == "terminar_y_denegar"
    assert score["last_confirmacion_estado"] == "ejecutado"
    assert score["last_confirmacion_timestamp"] == "2026-10-03T10:00:00Z"
    assert score["last_confirmacion_detalle"] == [body["detalle"][0][:200], "corta"]
    assert len(score["last_confirmacion_detalle"][0]) == 200

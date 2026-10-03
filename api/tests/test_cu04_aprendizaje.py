"""CU-04 (RF-23..RF-27, HU-11..HU-13): `en_aprendizaje` es un estado (total_events
< umbral) y la excepcion de recurso sensible solo afecta a la atenuacion de
`accion_id`. Ver docs/verificacion/03_cu04_iam.md.

Ejercita el scoring real (POST /eventos), asi que necesita los artefactos de
modelo no versionados: sin ellos el modulo se saltea (el lifespan de la API
hace SystemExit si faltan). Mismo patron de sys.path/env que
test_config_umbrales_put.py.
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

from app.scoring.config_store import ACCIONES_REDIS_KEY, UMBRAL_APRENDIZAJE_REDIS_KEY  # noqa: E402
from app.scoring.main import app  # noqa: E402
from app.scoring.paths import REPO_ROOT  # noqa: E402
from app.scoring.redis_state import get_redis_client, reset_state  # noqa: E402

_ARTEFACTOS = [
    REPO_ROOT / "scripts" / "models" / nombre
    for nombre in ("isolation_forest.joblib", "lstm_autoencoder.keras", "lstm_threshold.pkl", "lstm_split_users.pkl")
]
pytestmark = pytest.mark.skipif(
    not all(p.exists() for p in _ARTEFACTOS),
    reason="faltan artefactos de modelo no versionados (scripts/models)",
)

UIDS = ("test-cu04-archivo", "test-cu04-umbral")
KEYS = (ACCIONES_REDIS_KEY, UMBRAL_APRENDIZAJE_REDIS_KEY)
# Con todos los niveles mapeados a esta accion, "mapeo normal" y "atenuado"
# (alertar) quedan distinguibles sin depender del nivel que saque el scoring.
ACCION_NORMAL = "terminar_y_denegar"
ACCIONES_TODAS = {nivel: ACCION_NORMAL for nivel in ("bajo", "medio", "alto", "critico")}


@pytest.fixture(autouse=True)
def _limpio():
    redis = get_redis_client()
    for key in KEYS:
        redis.delete(key)
    for uid in UIDS:
        reset_state(uid)
    yield
    for key in KEYS:
        redis.delete(key)
    for uid in UIDS:
        reset_state(uid)


@pytest.fixture
def client():
    with TestClient(app) as c:
        assert c.put("/config/acciones", json=ACCIONES_TODAS).status_code == 200
        yield c


def _evento(uid: str, tipo: str, n: int) -> dict:
    return {
        "id": n,
        "time": datetime.now(timezone.utc).isoformat(),
        "uid": uid,
        "uidType": "username",
        "type": tipo,
        "params": {"file": f"confidencial/doc{n}.txt", "process": f"proc{n}.exe"},
    }


def _en_lista(client, uid: str) -> dict:
    items = client.get("/usuarios?limit=200").json()["items"]
    return next(i for i in items if i["uid"] == uid)


def test_evento_de_archivo_no_apaga_en_aprendizaje_pero_si_la_atenuacion(client):
    uid = "test-cu04-archivo"
    resp = client.post("/eventos", json=_evento(uid, "file_created", 1))
    assert resp.status_code == 200
    evento = resp.json()
    assert evento["en_aprendizaje"] is True
    assert evento["accion_id"] == ACCION_NORMAL  # recurso sensible: politica normal
    assert "ablandada" not in evento["motivo"]

    score = client.get(f"/usuarios/{uid}/score").json()
    assert score["en_aprendizaje"] is True
    assert score["accion_id"] == ACCION_NORMAL
    assert "ablandada" not in score["motivo"]
    assert _en_lista(client, uid)["en_aprendizaje"] is True


def test_al_alcanzar_el_umbral_el_evento_de_archivo_sale_de_aprendizaje(client):
    uid = "test-cu04-archivo"
    assert client.put("/config/aprendizaje", json={"umbral_usuario_nuevo_total_events": 2}).status_code == 200

    primero = client.post("/eventos", json=_evento(uid, "file_created", 1)).json()
    assert primero["en_aprendizaje"] is True
    assert _en_lista(client, uid)["en_aprendizaje"] is True

    segundo = client.post("/eventos", json=_evento(uid, "file_created", 2)).json()
    assert segundo["en_aprendizaje"] is False
    assert client.get(f"/usuarios/{uid}/score").json()["en_aprendizaje"] is False
    assert _en_lista(client, uid)["en_aprendizaje"] is False

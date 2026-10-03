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

UIDS = ("test-cu04-archivo", "test-cu04-umbral", "test-cu04-nuevo", "test-cu04-maduro")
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


def _evento(uid: str, tipo: str, n: int, hora: str | None = None) -> dict:
    return {
        "id": n,
        "time": hora or datetime.now(timezone.utc).isoformat(),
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


def _accion(client, uid: str, n: int) -> dict:
    return client.post("/eventos", json=_evento(uid, "app_enabled", n)).json()


def test_uid_nuevo_con_evento_de_proceso_atenua_la_accion_pero_no_el_nivel(client):
    nuevo, maduro = "test-cu04-nuevo", "test-cu04-maduro"
    hora = datetime.now(timezone.utc).isoformat()  # mismo instante: mismas features
    en_aprendizaje = client.post("/eventos", json=_evento(nuevo, "app_enabled", 1, hora)).json()
    assert en_aprendizaje["en_aprendizaje"] is True
    assert en_aprendizaje["accion_id"] == "alertar"

    # umbral 1: el primer evento de este uid ya no cuenta como aprendizaje
    assert client.put("/config/aprendizaje", json={"umbral_usuario_nuevo_total_events": 1}).status_code == 200
    fuera = client.post("/eventos", json=_evento(maduro, "app_enabled", 1, hora)).json()
    assert fuera["en_aprendizaje"] is False
    assert fuera["accion_id"] == ACCION_NORMAL

    # RF-25: se atenua la accion, no el nivel informado
    assert en_aprendizaje["nivel_sugerido"] == fuera["nivel_sugerido"]
    assert en_aprendizaje["risk_score_hibrido"] == fuera["risk_score_hibrido"]


def test_umbral_n_atenua_los_eventos_1_a_n_menos_1_y_el_n_es_normal(client):
    uid = "test-cu04-umbral"
    assert client.put("/config/aprendizaje", json={"umbral_usuario_nuevo_total_events": 3}).status_code == 200

    primero, segundo, tercero = (_accion(client, uid, n) for n in (1, 2, 3))
    assert [primero["accion_id"], segundo["accion_id"]] == ["alertar", "alertar"]
    assert [primero["en_aprendizaje"], segundo["en_aprendizaje"]] == [True, True]
    assert tercero["accion_id"] == ACCION_NORMAL
    assert tercero["en_aprendizaje"] is False


def test_cambio_de_umbral_entre_dos_eventos_subir_reingresa_y_bajar_sale(client):
    uid = "test-cu04-umbral"
    assert client.put("/config/aprendizaje", json={"umbral_usuario_nuevo_total_events": 3}).status_code == 200
    _accion(client, uid, 1)
    _accion(client, uid, 2)

    # con umbral 3 el evento siguiente ya seria normal; al subir a 10 se atenua
    assert client.put("/config/aprendizaje", json={"umbral_usuario_nuevo_total_events": 10}).status_code == 200
    reingresa = _accion(client, uid, 3)
    assert reingresa["en_aprendizaje"] is True
    assert reingresa["accion_id"] == "alertar"
    assert reingresa["umbral_aprendizaje"] == 10

    # al bajar el umbral por debajo de total_events, el evento siguiente es normal
    assert client.put("/config/aprendizaje", json={"umbral_usuario_nuevo_total_events": 1}).status_code == 200
    sale = _accion(client, uid, 4)
    assert sale["en_aprendizaje"] is False
    assert sale["accion_id"] == ACCION_NORMAL
    assert _en_lista(client, uid)["en_aprendizaje"] is False

"""HU-16 / RF-28..RF-30 a traves de la API: un IAM caido o mal configurado no
rompe POST /eventos ni cambia el score, y el rol/departamento resueltos se
consultan en GET /usuarios/{uid}/score. Ver docs/verificacion/03_cu04_iam.md.

Ejercita el scoring real (POST /eventos): necesita los artefactos de modelo no
versionados y se saltea si faltan. El provider se simula (nunca se llama a un
IAM real).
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
import requests  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import iam_providers, iam_service  # noqa: E402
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

UIDS = ("test-iam-eventos-caido", "test-iam-eventos-sin-iam", "test-iam-eventos-invalido", "test-iam-eventos-ok")


@pytest.fixture(autouse=True)
def _limpio():
    def limpiar():
        for uid in UIDS:
            reset_state(uid)
            get_redis_client().delete(iam_service._cache_key(uid))

    limpiar()
    yield
    limpiar()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


class _Provider:
    def __init__(self, result=None, exc=None):
        self.result = result
        self.exc = exc

    def resolve(self, uid):
        if self.exc is not None:
            raise self.exc
        return self.result


def _evento(uid: str, hora: str) -> dict:
    return {
        "id": 1,
        "time": hora,
        "uid": uid,
        "uidType": "username",
        "type": "app_enabled",
        "params": {"process": "proc.exe"},
    }


def test_iam_caido_el_evento_se_evalua_igual_sin_rol_y_con_el_mismo_nivel(client, monkeypatch):
    hora = datetime.now(timezone.utc).isoformat()  # mismo instante: mismas features
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "mock")
    monkeypatch.setattr(iam_service, "get_iam_provider", lambda: _Provider(exc=requests.Timeout("iam caido")))
    caido = client.post("/eventos", json=_evento("test-iam-eventos-caido", hora))

    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "none")
    sin_iam = client.post("/eventos", json=_evento("test-iam-eventos-sin-iam", hora))

    assert caido.status_code == 200
    assert caido.json()["role"] is None
    assert caido.json()["department"] is None
    assert sin_iam.status_code == 200
    assert caido.json()["nivel_sugerido"] == sin_iam.json()["nivel_sugerido"]
    assert caido.json()["risk_score_hibrido"] == sin_iam.json()["risk_score_hibrido"]


def test_iam_provider_invalido_no_rompe_el_evento(client, monkeypatch):
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "azure_ad")  # ya no existe ese provider
    monkeypatch.setattr(iam_providers, "_iam_provider", None)
    resp = client.post("/eventos", json=_evento("test-iam-eventos-invalido", datetime.now(timezone.utc).isoformat()))
    assert resp.status_code == 200
    assert resp.json()["role"] is None
    assert resp.json()["department"] is None


def test_rol_y_departamento_se_consultan_en_get_score(client, monkeypatch):
    uid = "test-iam-eventos-ok"
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "mock")
    monkeypatch.setattr(iam_service, "get_iam_provider", lambda: _Provider(result=("Analista", "Seguridad")))

    evento = client.post("/eventos", json=_evento(uid, datetime.now(timezone.utc).isoformat())).json()
    assert (evento["role"], evento["department"]) == ("Analista", "Seguridad")

    score = client.get(f"/usuarios/{uid}/score").json()
    assert (score["role"], score["department"]) == ("Analista", "Seguridad")

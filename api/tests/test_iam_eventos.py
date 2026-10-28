"""HU-16 / RF-28..RF-30 a traves de la API: un IAM caido o mal configurado no
rompe POST /eventos ni cambia el score, y el rol/departamento resueltos se
consultan en GET /usuarios/{uid}/score. Ver docs/verificacion/03_cu04_iam.md.

Ejercita el scoring real (POST /eventos): necesita los artefactos de modelo no
versionados y se saltea si faltan. El provider se simula (nunca se llama a un
IAM real).
"""
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402
import requests  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from conftest import _artefactos_reales  # noqa: E402 (mismo criterio que la fixture)
from app.scoring import iam_providers, iam_service  # noqa: E402
from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import get_redis_client, reset_state  # noqa: E402

pytestmark = pytest.mark.skipif(
    not _artefactos_reales(),
    reason="faltan artefactos de modelo no versionados (ARTIFACT_PATHS)",
)

UIDS = ("test-iam-eventos-caido", "test-iam-eventos-sin-iam", "test-iam-eventos-invalido", "test-iam-eventos-ok")


@pytest.fixture(autouse=True)
def _limpio():
    def limpiar():
        for uid in UIDS:
            reset_state(uid)
            get_redis_client().delete(iam_service._cache_key(uid))
            get_redis_client().delete(iam_service._sync_fail_key(uid))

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


def test_riesgo_se_sincroniza_con_iam_solo_en_transicion_y_reintenta_si_falla(client, monkeypatch):
    uid = "test-iam-eventos-ok"
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "mock")
    llamadas = []
    falla = [True]

    class _Aplicador(_Provider):
        def aplicar_riesgo(self, uid, nivel, revocar_sesiones):
            llamadas.append(nivel)
            if falla[0]:
                raise requests.Timeout("iam caido")
            return True

    monkeypatch.setattr(iam_service, "get_iam_provider", lambda: _Aplicador(result=("Analista", "Seguridad")))

    # Reloj fijo (10:00 UTC de hace 2 dias): con la hora actual, avg_hour/off_hours_ratio cambiaban el nivel entre
    # el primer y el tercer evento segun a que hora corria la suite (test intermitente, 16_markov_api.md §5).
    base = datetime.now(timezone.utc).replace(hour=10, minute=0, second=0, microsecond=0) - timedelta(days=2)
    hora = lambda s: (base + timedelta(seconds=s)).isoformat()  # distintas: el dedup no los descarta
    primero = client.post("/eventos", json=_evento(uid, hora(0)))
    assert primero.status_code == 200  # IAM caido no rompe el evento
    falla[0] = False
    client.post("/eventos", json=_evento(uid, hora(1)))  # falla cacheada (IAM_FAIL_CACHE_TTL): no llama
    assert len(llamadas) == 1
    get_redis_client().delete(iam_service._sync_fail_key(uid))  # vence el TTL de falla
    client.post("/eventos", json=_evento(uid, hora(2)))  # reintenta: el nivel no quedo sincronizado
    client.post("/eventos", json=_evento(uid, hora(3)))  # mismo nivel ya sincronizado: no llama

    nivel = primero.json()["nivel_sugerido"]
    assert llamadas[:2] == [nivel, nivel]
    assert len(llamadas) == 2 or llamadas[2] != llamadas[1]

    score = client.get(f"/usuarios/{uid}/score").json()
    assert score["iam_nivel"] == llamadas[-1]
    assert score["iam_sesiones_revocadas"] == (llamadas[-1] in iam_service.NIVELES_REVOCAN_SESION)

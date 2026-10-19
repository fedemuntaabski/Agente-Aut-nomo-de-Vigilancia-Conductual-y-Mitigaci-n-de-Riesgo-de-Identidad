"""Rutas de la API que no ejecutan scoring real: lecturas de estado, limpieza de
uid, config de eventos recientes, recarga de artefactos, readiness y metricas.

Corren con Redis simulado y la fixture `artefactos_stub` (sin modelos), tambien
en CI sin artefactos. Los eventos de `POST /eventos` que llegan al scoring real
quedan en test_e2e_pdp_pep.py.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402
import redis  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import routes  # noqa: E402
from app.scoring.config_store import EVENTOS_RECIENTES_REDIS_KEY  # noqa: E402
from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import UserScoringState, get_redis_client, reset_state, save_state  # noqa: E402

pytestmark = pytest.mark.usefixtures("artefactos_stub")

UID = "rss-uid"


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
    reset_state(UID)
    get_redis_client().delete(EVENTOS_RECIENTES_REDIS_KEY)


# --- lecturas por uid ---------------------------------------------------------

def test_score_de_uid_sin_eventos_da_404(client):
    resp = client.get(f"/usuarios/{UID}/score")
    assert resp.status_code == 404
    assert UID in resp.json()["detail"]


def test_score_sin_score_no_calcula_explicacion_ni_motivo(client):
    save_state(UID, UserScoringState(last_cobertura="sin_score", total_events=3, last_accion_sugerida="alertar", last_accion_id="alertar"))
    body = client.get(f"/usuarios/{UID}/score").json()
    assert body["uid"] == UID and body["cobertura"] == "sin_score"
    assert body["explicacion"] is None
    assert body["risk_score_hibrido"] is None and body["nivel_sugerido"] is None


def test_score_con_nivel_calcula_peso_efectivo_y_motivo(client):
    save_state(UID, UserScoringState(
        last_cobertura="sin_score", total_events=60, last_risk_score_hibrido=95.0, last_nivel_sugerido="critico",
        last_accion_sugerida="alertar", last_accion_id="alertar"))
    body = client.get(f"/usuarios/{UID}/score").json()
    assert body["risk_score_hibrido"] == 95.0 and body["nivel_sugerido"] == "critico"
    assert body["en_aprendizaje"] is False  # 60 eventos >= umbral por defecto (20)
    assert body["motivo"]  # construir_motivo siempre devuelve texto cuando hay nivel


def test_eventos_recientes_de_uid_desconocido_es_lista_vacia(client):
    resp = client.get(f"/usuarios/{UID}/eventos-recientes")
    assert resp.status_code == 200
    assert resp.json() == {"uid": UID, "items": []}


# --- DELETE /usuarios/{uid} -----------------------------------------------------

def test_delete_de_uid_sin_estado_ni_historial_da_404(client):
    assert client.delete(f"/usuarios/{UID}").status_code == 404


def test_delete_borra_el_estado_y_la_segunda_vez_da_404(client):
    save_state(UID, UserScoringState(last_cobertura="sin_score", total_events=2))
    assert client.delete(f"/usuarios/{UID}").status_code == 204
    assert client.get(f"/usuarios/{UID}/score").status_code == 404
    assert client.delete(f"/usuarios/{UID}").status_code == 404


# --- /config/eventos ------------------------------------------------------------

def test_config_eventos_default_put_valido_y_get(client):
    default = client.get("/config/eventos").json()["limite"]
    assert default == 30
    assert client.put("/config/eventos", json={"limite": 12}).json() == {"limite": 12}
    assert client.get("/config/eventos").json() == {"limite": 12}


def test_config_eventos_fuera_de_rango_se_rechaza_y_no_cambia(client):
    assert client.put("/config/eventos", json={"limite": 12}).status_code == 200
    resp = client.put("/config/eventos", json={"limite": 10**9})
    assert resp.status_code == 400 and "limite debe estar entre" in resp.json()["detail"]
    assert client.get("/config/eventos").json() == {"limite": 12}


# --- POST /eventos antes del scoring ---------------------------------------------

def test_post_evento_invalido_se_rechaza_con_422(client):
    assert client.post("/eventos", json={"uid": UID}).status_code == 422


def test_post_evento_con_error_de_datos_del_scoring_da_400(client, monkeypatch):
    def _falla(*_a, **_k):
        raise ValueError("tipo desconocido")

    monkeypatch.setattr(routes, "process_event", _falla)
    ev = {"id": 1, "time": "2999-01-01T00:00:00Z", "uid": UID, "uidType": "u", "type": "login_successful"}
    monkeypatch.setenv("SCORING_DISABLE_TIME_WINDOW", "1")
    resp = client.post("/eventos", json=ev)
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Evento invalido: tipo desconocido"


# --- recarga de artefactos ---------------------------------------------------------

def test_reload_artifacts_ok(client, monkeypatch):
    llamadas = []
    monkeypatch.setattr(routes, "reload_artifacts", lambda: llamadas.append(1))
    resp = client.post("/admin/reload-artifacts")
    assert resp.status_code == 200
    assert resp.json() == {"reloaded": True, "detalle": "artefactos recargados"}
    assert llamadas == [1]


def test_reload_artifacts_fallido_da_500_con_el_motivo(client, monkeypatch):
    def _falla():
        raise FileNotFoundError("falta scaler_lstm.pkl")

    monkeypatch.setattr(routes, "reload_artifacts", _falla)
    resp = client.post("/admin/reload-artifacts")
    assert resp.status_code == 500
    assert "falta scaler_lstm.pkl" in resp.json()["detail"]


# --- readiness y metricas ------------------------------------------------------------

class _RedisCaido:
    def ping(self):
        raise redis.exceptions.ConnectionError("redis caido simulado")


def test_ready_sin_artefactos_da_503(client, monkeypatch):
    def _no_cargados():
        raise RuntimeError("Artefactos no cargados todavia")

    monkeypatch.setattr(routes, "get_artifacts", _no_cargados)
    resp = client.get("/health/ready")
    assert resp.status_code == 503
    assert resp.json() == {"status": "not_ready", "artefactos_cargados": False, "redis_ok": True}


def test_ready_con_redis_caido_da_503(client, monkeypatch):
    monkeypatch.setattr(routes, "get_redis_client", lambda: _RedisCaido())
    resp = client.get("/health/ready")
    assert resp.status_code == 503
    assert resp.json()["redis_ok"] is False and resp.json()["artefactos_cargados"] is True


def test_health_metrics_responde_200(client):
    assert client.get("/health/metrics").status_code == 200

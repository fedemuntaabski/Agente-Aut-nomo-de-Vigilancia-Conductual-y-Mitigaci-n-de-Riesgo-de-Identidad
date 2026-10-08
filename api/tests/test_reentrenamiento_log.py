"""RF-22: contenido del log de reentrenamientos por la API (POST que registra y
GET que lista), no solo la autorizacion (esa esta en
test_config_auth_y_validacion.py). Store en memoria en lugar de Postgres."""
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402

from app.scoring import routes  # noqa: E402
from app.scoring.main import app  # noqa: E402

pytestmark = pytest.mark.usefixtures("artefactos_stub")

ADMIN = "admin-key-test"
DASHBOARD = "dashboard-key-test"


@pytest.fixture(scope="module")
def client(artefactos_stub):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def store(monkeypatch):
    """Tabla historial_reentrenamientos en memoria, mas reciente primero."""
    monkeypatch.setenv("SCORING_ADMIN_KEY", ADMIN)
    monkeypatch.setenv("SCORING_API_KEY", DASHBOARD)
    filas = []

    def _write(fecha, cantidad_eventos, variacion_metrica, actor):
        filas.insert(0, {
            "fecha": date.fromisoformat(fecha), "cantidad_eventos": cantidad_eventos,
            "variacion_metrica": variacion_metrica, "actor": actor,
            "created_at": datetime(2026, 10, 8, 12, len(filas), tzinfo=timezone.utc),
        })
        return len(filas)

    monkeypatch.setattr(routes, "write_reentrenamiento_log", _write)
    monkeypatch.setattr(routes, "list_reentrenamiento_log", lambda limit: filas[:limit])
    return filas


def _post(client, body):
    return client.post("/config/reentrenamiento-log", json=body, headers={"X-API-Key": ADMIN})


def _get(client, **params):
    return client.get("/config/reentrenamiento-log", params=params, headers={"X-API-Key": DASHBOARD})


def test_post_registra_y_get_devuelve_lo_registrado(client, store):
    body = {"fecha": "2026-10-01", "cantidad_eventos": 50522, "variacion_metrica": "AUC 0.78 -> 0.79", "actor": "manual"}
    r = _post(client, body)
    assert r.status_code == 200
    assert r.json() == body
    assert store[0]["cantidad_eventos"] == 50522

    r = _get(client)
    assert r.status_code == 200
    data = r.json()
    assert data["postgres_ok"] is True
    item, = data["items"]
    assert item == {"fecha": "2026-10-01", "cantidad_eventos": 50522, "variacion_metrica": "AUC 0.78 -> 0.79",
                    "actor": "manual", "timestamp": "2026-10-08T12:00:00+00:00"}


def test_get_ordena_mas_reciente_primero_y_respeta_limit(client, store):
    for i, fecha in enumerate(["2026-08-22", "2026-08-23", "2026-08-25"]):
        assert _post(client, {"fecha": fecha, "cantidad_eventos": i, "variacion_metrica": f"v{i}"}).status_code == 200
    fechas = [it["fecha"] for it in _get(client).json()["items"]]
    assert fechas == ["2026-08-25", "2026-08-23", "2026-08-22"]
    assert [it["fecha"] for it in _get(client, limit=2).json()["items"]] == ["2026-08-25", "2026-08-23"]
    assert len(_get(client, limit=0).json()["items"]) == 1  # limit se acota a [1, 200]
    assert _get(client).json()["items"][0]["actor"] is None  # actor opcional


def test_post_valida_tipos(client, store):
    assert _post(client, {"fecha": "2026-10-01", "cantidad_eventos": "muchos", "variacion_metrica": "x"}).status_code == 422
    assert _post(client, {"fecha": "2026-10-01", "variacion_metrica": "x"}).status_code == 422
    assert store == []


def test_get_con_postgres_caido_responde_vacio_y_lo_dice(client, store, monkeypatch):
    def _caido(limit):
        raise OperationalError("SELECT", {}, Exception("connection refused"))
    monkeypatch.setattr(routes, "list_reentrenamiento_log", _caido)
    r = _get(client)
    assert r.status_code == 200
    assert r.json() == {"items": [], "postgres_ok": False}

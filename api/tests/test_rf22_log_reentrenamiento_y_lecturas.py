"""RF-22 de punta a punta por HTTP: alta (POST) y listado (GET) del log manual
de reentrenamientos, con history_store reemplazado por un almacen en memoria.
Ademas, los otros endpoints de lectura de Postgres que comparten el mismo
fallback (`postgres_ok=False` si Postgres no responde): drift alerts,
auditoria de politicas e historial de scores por usuario.

Mismo patron de sys.path/env/artefactos_stub que test_auditoria_api.py."""
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402

from app.scoring import routes  # noqa: E402
from app.scoring.main import app  # noqa: E402

pytestmark = pytest.mark.usefixtures("artefactos_stub")

CREADO = datetime(2026, 10, 9, 14, 30, tzinfo=timezone.utc)


def _postgres_caido(*_a, **_k):
    raise OperationalError("SELECT 1", {}, Exception("connection refused"))


@pytest.fixture
def log_en_memoria(monkeypatch):
    """write/list del log con la misma forma de fila que devuelve Postgres."""
    filas = []

    def write(fecha, cantidad_eventos, variacion_metrica, actor):
        filas.insert(0, {"fecha": date.fromisoformat(fecha), "cantidad_eventos": cantidad_eventos,
                         "variacion_metrica": variacion_metrica, "actor": actor, "created_at": CREADO})
        return len(filas)

    monkeypatch.setattr(routes, "write_reentrenamiento_log", write)
    monkeypatch.setattr(routes, "list_reentrenamiento_log", lambda limit: filas[:limit])
    return filas


def test_rf22_alta_y_listado_del_log_de_reentrenamiento(log_en_memoria):
    with TestClient(app) as client:
        r1 = client.post("/config/reentrenamiento-log", json={
            "fecha": "2026-10-01", "cantidad_eventos": 1000, "variacion_metrica": "AUC 0.90 -> 0.91",
            "actor": "admin"})
        r2 = client.post("/config/reentrenamiento-log", json={
            "fecha": "2026-10-08", "cantidad_eventos": 1500, "variacion_metrica": "sin cambios"})
        listado = client.get("/config/reentrenamiento-log")
        limitado = client.get("/config/reentrenamiento-log", params={"limit": 1})

    assert r1.status_code == 200 and r1.json()["actor"] == "admin"
    assert r2.status_code == 200 and r2.json()["actor"] is None
    cuerpo = listado.json()
    assert cuerpo["postgres_ok"] is True
    assert [(i["fecha"], i["cantidad_eventos"], i["variacion_metrica"], i["actor"]) for i in cuerpo["items"]] == [
        ("2026-10-08", 1500, "sin cambios", None),
        ("2026-10-01", 1000, "AUC 0.90 -> 0.91", "admin"),
    ]
    assert cuerpo["items"][0]["timestamp"] == CREADO.isoformat()
    assert [i["fecha"] for i in limitado.json()["items"]] == ["2026-10-08"]


def test_rf22_alta_rechaza_cuerpo_incompleto(log_en_memoria):
    with TestClient(app) as client:
        resp = client.post("/config/reentrenamiento-log", json={"fecha": "2026-10-01"})
    assert resp.status_code == 422
    assert log_en_memoria == []


@pytest.mark.parametrize("ruta, funcion", [
    ("/config/reentrenamiento-log", "list_reentrenamiento_log"),
    ("/config/drift-alerts", "list_drift_alerts"),
    ("/config/auditoria", "list_audit_entries"),
    ("/usuarios/historial", "list_historial_uids"),
])
def test_lecturas_con_postgres_caido_responden_vacio_con_postgres_ok_false(monkeypatch, ruta, funcion):
    monkeypatch.setattr(routes, funcion, _postgres_caido)
    with TestClient(app) as client:
        resp = client.get(ruta)
    assert resp.status_code == 200
    assert resp.json()["items"] == [] and resp.json()["postgres_ok"] is False


def test_drift_alerts_lista_las_filas_y_acota_el_limite(monkeypatch):
    limites = []

    def listar(limit):
        limites.append(limit)
        return [{"uid": "u1", "fecha": date(2026, 10, 9), "lado": "iso",
                 "features": [{"feature": "n_events", "corrimiento_std": 2.5}],
                 "corrimiento_max": 2.5, "created_at": CREADO}]

    monkeypatch.setattr(routes, "list_drift_alerts", listar)
    with TestClient(app) as client:
        resp = client.get("/config/drift-alerts", params={"limit": 9999})
    item = resp.json()["items"][0]
    assert limites == [200]
    assert (item["uid"], item["fecha"], item["lado"], item["corrimiento_max"]) == ("u1", "2026-10-09", "iso", 2.5)
    assert item["features"] == [{"feature": "n_events", "corrimiento_std": 2.5}]


def test_auditoria_lista_before_y_after(monkeypatch):
    monkeypatch.setattr(routes, "list_audit_entries", lambda limit: [
        {"form": "umbrales", "actor": "07678870", "before_json": {"bajo": [0, 40]},
         "after_json": {"bajo": [0, 30]}, "created_at": CREADO}])
    with TestClient(app) as client:
        item = client.get("/config/auditoria").json()["items"][0]
    assert item == {"form": "umbrales", "actor": "07678870", "before": {"bajo": [0, 40]},
                    "after": {"bajo": [0, 30]}, "timestamp": CREADO.isoformat()}


def test_historial_de_usuario_pasa_filtros_y_mapea_filas(monkeypatch):
    llamadas = []

    def get_historial(uid, desde=None, hasta=None, limit=90):
        llamadas.append((uid, desde, hasta, limit))
        return [{"fecha": date(2026, 10, 8), "risk_score_hibrido": 72.5, "nivel_sugerido": "alto",
                 "cobertura": "completa", "accion_sugerida": "alertar",
                 "explicacion": [{"feature": "n_events", "z_score": 2.1, "direccion": "por_encima"}], "motivo": None}]

    monkeypatch.setattr(routes, "get_historial", get_historial)
    with TestClient(app) as client:
        cuerpo = client.get("/usuarios/u1/historial",
                            params={"desde": "2026-10-01", "hasta": "2026-10-08", "limit": 5000}).json()
    assert llamadas == [("u1", "2026-10-01", "2026-10-08", 365)]
    assert cuerpo["uid"] == "u1"
    assert cuerpo["items"][0]["fecha"] == "2026-10-08"
    assert cuerpo["items"][0]["nivel_sugerido"] == "alto"
    assert cuerpo["items"][0]["explicacion"] == [{"feature": "n_events", "z_score": 2.1, "direccion": "por_encima"}]


def test_usuarios_con_historial(monkeypatch):
    monkeypatch.setattr(routes, "list_historial_uids", lambda limit: ["a", "b"])
    with TestClient(app) as client:
        cuerpo = client.get("/usuarios/historial").json()
    assert cuerpo == {"items": [{"uid": "a"}, {"uid": "b"}], "total": 2, "postgres_ok": True}

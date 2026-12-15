"""CU-02: tier admin de las rutas de escritura de config (HU-14, RNF-03),
casos borde de PUT /config/umbrales y /config/acciones (RF-12/13/14, 4a), y
politica nueva aplicada al evento siguiente (paso 6, RNF-07).

Las escrituras a Postgres se reemplazan por no-ops: estos tests no deben
tocar la base real aunque el .env de la raiz la configure.
"""
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import hybrid_service, routes  # noqa: E402
from app.scoring.config_store import ACCIONES_REDIS_KEY, NOTIF_NIVELES_REDIS_KEY, UMBRALES_REDIS_KEY  # noqa: E402
from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import get_redis_client, reset_state  # noqa: E402

pytestmark = pytest.mark.usefixtures("artefactos_stub")

ADMIN = "admin-key-test"
DASHBOARD = "dashboard-key-test"

UMBRALES_4 = {"bajo": [0, 40], "medio": [40, 70], "alto": [70, 90], "critico": [90, 100.0001]}
ACCIONES_4 = {"bajo": "alertar", "medio": "alertar", "alto": "alertar", "critico": "alertar"}
NOTIF_4 = {"bajo": False, "medio": True, "alto": False, "critico": False}

# (metodo, ruta, body) de las 10 rutas de escritura que exigen la key de admin.
RUTAS_ADMIN = [
    ("PUT", "/config/umbrales", UMBRALES_4),
    ("PUT", "/config/acciones", ACCIONES_4),
    ("PUT", "/config/reentrenamiento", {"periodo_dias": 30}),
    ("PUT", "/config/eventos", {"limite": 30}),
    ("PUT", "/config/aprendizaje", {"umbral_usuario_nuevo_total_events": 20}),
    ("PUT", "/config/notificaciones", {"emails_admin": [], "notif_niveles": NOTIF_4}),
    ("POST", "/config/reentrenamiento-log", {"fecha": "2026-01-01", "cantidad_eventos": 1, "variacion_metrica": "x"}),
    ("POST", "/usuarios/uid-test-auth/reset", None),
    ("DELETE", "/usuarios/uid-test-auth", None),
    ("POST", "/admin/reload-artifacts", None),
]


@pytest.fixture(scope="module")
def client(artefactos_stub):
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _entorno(monkeypatch):
    for var in ("SCORING_API_KEY", "SCORING_ADMIN_KEY", "SCORING_STRICT_AUTH"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(routes, "write_reentrenamiento_log", lambda *args, **kwargs: None)
    monkeypatch.setattr(routes, "delete_historial", lambda uid: 0)
    monkeypatch.setattr(routes, "reload_artifacts", lambda: None)
    monkeypatch.setattr(hybrid_service, "registrar_evento_crudo", lambda *args, **kwargs: None)
    monkeypatch.setattr(hybrid_service, "write_closed_day", lambda **kwargs: None)
    monkeypatch.setattr(hybrid_service, "write_drift_alerts", lambda *args, **kwargs: None)
    _borrar_config()
    yield
    _borrar_config()


def _borrar_config():
    redis = get_redis_client()
    for key in list(redis.scan_iter(match="scoring:config:*")):
        redis.delete(key)


def _con_admin(monkeypatch):
    monkeypatch.setenv("SCORING_ADMIN_KEY", ADMIN)
    monkeypatch.setenv("SCORING_API_KEY", DASHBOARD)


# --- HU-14 / RNF-03: tier admin -------------------------------------------

@pytest.mark.parametrize("metodo,ruta,body", RUTAS_ADMIN)
def test_ruta_admin_rechaza_sin_key_y_con_key_de_dashboard(client, monkeypatch, metodo, ruta, body):
    _con_admin(monkeypatch)
    assert client.request(metodo, ruta, json=body).status_code == 403
    assert client.request(metodo, ruta, json=body, headers={"X-API-Key": DASHBOARD}).status_code == 403
    assert client.request(metodo, ruta, json=body, headers={"X-API-Key": "otra"}).status_code == 403


@pytest.mark.parametrize("metodo,ruta,body", RUTAS_ADMIN)
def test_ruta_admin_acepta_la_key_de_admin(client, monkeypatch, metodo, ruta, body):
    _con_admin(monkeypatch)
    resp = client.request(metodo, ruta, json=body, headers={"X-API-Key": ADMIN})
    assert resp.status_code not in (401, 403, 503), resp.text


@pytest.mark.parametrize("metodo,ruta,body", RUTAS_ADMIN)
def test_ruta_admin_sin_keys_configuradas_queda_abierta(client, metodo, ruta, body):
    """Fail-open documentado: sin SCORING_ADMIN_KEY nada se exige."""
    resp = client.request(metodo, ruta, json=body)
    assert resp.status_code not in (401, 403, 503), resp.text


@pytest.mark.parametrize("metodo,ruta,body", RUTAS_ADMIN)
def test_ruta_admin_con_strict_auth_y_sin_keys_da_503(client, monkeypatch, metodo, ruta, body):
    monkeypatch.setenv("SCORING_STRICT_AUTH", "1")
    assert client.request(metodo, ruta, json=body).status_code == 503


# --- RF-12 / RF-13 / 4a: casos borde de PUT /config/umbrales --------------

def _con(**cambios):
    return {**UMBRALES_4, **cambios}


CASOS_UMBRALES = [
    ("hueco", _con(medio=[45, 70]), 400),
    ("solape", _con(medio=[35, 70]), 400),
    ("no_arranca_en_0", _con(bajo=[5, 40]), 400),
    ("techo_100_exacto", _con(critico=[90, 100]), 400),
    ("techo_menor_a_100", _con(critico=[90, 95]), 400),
    ("low_igual_high", _con(medio=[40, 40]), 400),
    ("nan", _con(medio=[40, "NaN"]), 400),
    ("rango_duplicado", _con(medio=[0, 40]), 400),
    ("sin_nivel_alto_de_la_regla_de_piso", {"bajo": [0, 40], "medio": [40, 70], "critico": [70, 100.0001]}, 400),
    ("2_niveles", {"bajo": [0, 50], "alto": [50, 100.0001]}, 422),
    ("7_niveles", {f"n{i}": [i * 14, (i + 1) * 14] for i in range(6)} | {"n6": [84, 100.0001]}, 422),
    ("tupla_de_3", _con(medio=[40, 70, 80]), 422),
]


@pytest.mark.parametrize("nombre,body,status", CASOS_UMBRALES, ids=[c[0] for c in CASOS_UMBRALES])
def test_put_umbrales_invalido_se_rechaza_y_el_store_no_cambia(client, nombre, body, status):
    redis = get_redis_client()
    claves = (UMBRALES_REDIS_KEY, ACCIONES_REDIS_KEY, NOTIF_NIVELES_REDIS_KEY)
    antes = {k: redis.get(k) for k in claves}
    assert client.put("/config/umbrales", json=body).status_code == status
    assert {k: redis.get(k) for k in claves} == antes


# --- RF-14: PUT /config/acciones ------------------------------------------

@pytest.mark.parametrize("acciones", [
    {"bajo": "alertar", "medio": "alertar", "alto": "alertar", "extremo": "alertar"},
    {"bajo": "alertar", "medio": "alertar", "alto": "alertar", "critico": "inventada"},
], ids=["nivel_inexistente", "accion_id_invalida"])
def test_put_acciones_invalido_da_400_y_el_store_no_cambia(client, acciones):
    redis = get_redis_client()
    assert client.put("/config/acciones", json=ACCIONES_4).status_code == 200
    antes = redis.get(ACCIONES_REDIS_KEY)
    assert client.put("/config/acciones", json=acciones).status_code == 400
    assert redis.get(ACCIONES_REDIS_KEY) == antes


# --- Paso 6 / RNF-07: la politica nueva aplica al evento siguiente --------

def _evento(uid, archivo):
    return {
        "id": 1,
        "time": datetime.now(timezone.utc).isoformat(),
        "uid": uid,
        "uidType": "username",
        "type": "file_created",  # recurso sensible: usa el mapeo nivel->accion aun en aprendizaje
        "params": {"file": archivo},
    }


def test_politica_de_acciones_nueva_aplica_al_evento_siguiente_sin_reiniciar(client, requiere_artefactos_reales):
    uid = "test-config-politica-evento-siguiente"
    reset_state(uid)
    try:
        todas = lambda accion: {nivel: accion for nivel in UMBRALES_4}  # noqa: E731
        assert client.put("/config/acciones", json=todas("alertar")).status_code == 200
        primero = client.post("/eventos", json=_evento(uid, "confidencial/uno.txt"))
        assert primero.status_code == 200
        assert primero.json()["accion_id"] == "alertar"

        assert client.put("/config/acciones", json=todas("terminar_procesos")).status_code == 200
        segundo = client.post("/eventos", json=_evento(uid, "confidencial/dos.txt"))
        assert segundo.status_code == 200
        assert segundo.json()["accion_id"] == "terminar_procesos"
    finally:
        reset_state(uid)


def test_post_config_auditoria_ya_no_existe(client):
    """Permitia fabricar entradas de auditoria; la auditoria la escribe cada PUT."""
    assert client.post("/config/auditoria", json={"form": "umbrales", "after": {}}).status_code == 405

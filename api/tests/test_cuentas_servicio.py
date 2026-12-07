"""3b: cuentas de servicio declaradas (config_store, GET/PUT /config/cuentas_servicio con auditoria) y su efecto en
el servicio; 3d por POST /eventos."""
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402

from app.scoring import config_store as cs  # noqa: E402


@pytest.fixture
def limpio():
    from app.scoring.redis_state import get_redis_client
    get_redis_client().delete(cs.CUENTAS_SERVICIO_REDIS_KEY)
    cs._cache.clear()
    yield
    get_redis_client().delete(cs.CUENTAS_SERVICIO_REDIS_KEY)


def test_validacion_normaliza_y_rechaza():
    ok = cs._validate_cuentas_servicio([{"uid": " svc ", "tipos": ["login_attempt", "login_attempt", "file_accessed"]}])
    assert ok == [{"uid": "svc", "tipos": ["file_accessed", "login_attempt"]}]
    for malo, msg in (([{"uid": "", "tipos": ["a"]}], "uid obligatorio"), ([{"uid": "a", "tipos": []}], "tipos"),
                      ([{"uid": "a", "tipos": ["A b"]}], "invalidos"),
                      ([{"uid": "a", "tipos": ["x"]}, {"uid": "a", "tipos": ["y"]}], "repetido"),
                      ([{"uid": f"u{i}", "tipos": ["x"]} for i in range(cs.CUENTAS_SERVICIO_MAX + 1)], "maximo")):
        with pytest.raises(ValueError, match=msg):
            cs._validate_cuentas_servicio(malo)


def test_set_get_y_tipos_declarados(limpio, monkeypatch):
    monkeypatch.setenv("SCORING_CONFIG_CACHE_SEG", "0")
    assert cs.get_cuentas_servicio() == [] and cs.tipos_declarados("svc") == frozenset()
    cs.set_cuentas_servicio([{"uid": "svc", "tipos": ["login_attempt"]}])
    assert cs.tipos_declarados("svc") == frozenset({"login_attempt"}) and cs.tipos_declarados("otro") == frozenset()


@pytest.mark.usefixtures("artefactos_stub")
def test_ruta_put_get_y_auditoria(limpio, monkeypatch):
    from fastapi.testclient import TestClient

    from app.scoring import routes
    from app.scoring.main import app

    monkeypatch.setenv("SCORING_CONFIG_CACHE_SEG", "0")
    auditado = []
    monkeypatch.setattr(routes, "_auditar", lambda form, before, key: auditado.append((form, before)))
    with TestClient(app) as c:
        r = c.put("/config/cuentas_servicio", json={"cuentas": [{"uid": "svc", "tipos": ["login_attempt"]}]})
        assert r.status_code == 200 and r.json() == {"cuentas": [{"uid": "svc", "tipos": ["login_attempt"]}]}
        assert c.get("/config/cuentas_servicio").json()["cuentas"][0]["uid"] == "svc"
        assert c.put("/config/cuentas_servicio", json={"cuentas": [{"uid": "", "tipos": ["x"]}]}).status_code == 400
    assert auditado == [("cuentas_servicio", {"cuentas": []})]
    assert routes._snapshot_politica("cuentas_servicio") == {"cuentas": [{"uid": "svc", "tipos": ["login_attempt"]}]}


# --- por POST /eventos (artefactos reales) ---------------------------------------------------------------------------

UID = "test-cuentas-servicio-uid"


@pytest.fixture
def cliente(requiere_artefactos_reales, limpio, monkeypatch):
    from fastapi.testclient import TestClient

    from app.scoring.main import app
    from app.scoring.redis_state import reset_state

    monkeypatch.setenv("SCORING_DISABLE_TIME_WINDOW", "1")
    monkeypatch.setenv("SCORING_CONFIG_CACHE_SEG", "0")
    reset_state(UID)
    with TestClient(app) as c:
        yield c
    reset_state(UID)


def _post(c, i, t, tipo, **params):
    r = c.post("/eventos", json={"id": i, "time": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "uid": UID, "uidType": "username",
                                 "type": tipo, "params": params})
    assert r.status_code == 200
    return r.json()


def test_eventos_declarados_fuera_del_agregado(cliente):
    from app.scoring.redis_state import load_state
    cs.set_cuentas_servicio([{"uid": UID, "tipos": ["login_attempt"]}])
    ayer = datetime.now(timezone.utc).replace(hour=10, minute=0, second=0, microsecond=0) - timedelta(days=1)
    hoy = ayer + timedelta(days=1)
    _post(cliente, 1, ayer, "file_accessed")
    r = _post(cliente, 2, hoy, "login_attempt")  # solo declarados hoy: provisional, no cierra ayer
    assert "cuenta de servicio declarada" in r["motivo"]
    s = load_state(UID)
    assert s.iso_day.date == ayer.date().isoformat() and s.iso_day.n_events == 1 and len(s.iso_dias) == 1
    _post(cliente, 3, hoy + timedelta(minutes=1), "file_accessed")  # primer no declarado: cierra ayer
    _post(cliente, 4, hoy + timedelta(minutes=2), "login_attempt")
    s = load_state(UID)
    assert s.iso_day.date == hoy.date().isoformat() and s.iso_day.n_events == 1  # el declarado no suma
    assert s.linea_base["hoy"]["n_events"] == 3  # la linea base de D1 si cuenta todo


def test_exposicion_por_post_eventos(cliente, monkeypatch):
    monkeypatch.delenv("SCORING_DETECTOR_EXPOSICION", raising=False)
    hoy = datetime.now(timezone.utc).replace(hour=10, minute=0, second=0, microsecond=0)
    r = _post(cliente, 1, hoy, "public_share_accessed", ip_remota="1.1.1.1", puerto_remoto="443",
              archivos_abiertos=[{"file": "sueldos.xlsx", "dias": 4}])
    assert r["nivel_sugerido"] in ("alto", "critico") and "exposicion de contenido existente" in r["motivo"]
    assert any(e["feature"].startswith("exposición:") for e in r["explicacion"])
    monkeypatch.setenv("SCORING_DETECTOR_EXPOSICION", "0")
    r = _post(cliente, 2, hoy + timedelta(minutes=1), "public_share_accessed", ip_remota="8.8.8.8",
              archivos_abiertos=[{"file": "a.txt", "dias": 4}])
    assert "exposicion" not in r["motivo"]

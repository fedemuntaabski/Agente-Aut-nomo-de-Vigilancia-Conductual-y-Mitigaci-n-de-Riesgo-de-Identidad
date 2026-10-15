"""PUT/GET /config/iam y /config/iam/probar: cadena de IAM administrable desde
el dashboard (secretos por referencia a env var, hot-reload)."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""
os.environ["SUPABASE_DB_URL"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import config_store, iam_providers  # noqa: E402
from app.scoring.main import app  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    c = TestClient(app)
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "none")
    config_store.get_redis_client().delete(config_store.IAM_REDIS_KEY)
    iam_providers.reset_provider()
    yield c
    config_store.get_redis_client().delete(config_store.IAM_REDIS_KEY)
    iam_providers.reset_provider()


def _kc(nombre="socio", **kw):
    return {"nombre": nombre, "tipo": "keycloak", "base_url": "https://kc.example.com/auth/",
            "realm": "r", "client_id": "scoring-api", "secret_env": "KEYCLOAK_SOCIO_CLIENT_SECRET", **kw}


def test_get_sin_config_es_entorno(client):
    r = client.get("/config/iam").json()
    assert r["origen"] == "entorno" and r["proveedores"] == [] and r["iam_provider_env"] == "none"


def test_put_guarda_normaliza_y_hot_reload(client, monkeypatch):
    monkeypatch.setenv("KEYCLOAK_SOCIO_CLIENT_SECRET", "s3cr3t-sentinela")
    assert not iam_providers.iam_habilitado()
    r = client.put("/config/iam", json={"proveedores": [_kc(), {"nombre": "m", "tipo": "mock"}]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["origen"] == "redis"
    assert body["proveedores"][0]["base_url"] == "https://kc.example.com/auth"  # sin "/" final
    assert body["proveedores"][0]["secret_definido"] is True
    assert iam_providers.iam_habilitado()
    cadena = iam_providers.get_iam_provider()
    assert isinstance(cadena, iam_providers.ChainIAMProvider) and len(cadena.providers) == 2
    assert cadena.providers[0].cfg.client_secret == "s3cr3t-sentinela"  # resuelto de la env var, no guardado
    assert "s3cr3t-sentinela" not in str(config_store.get_iam_config())


def test_put_lista_vacia_vuelve_al_entorno(client):
    client.put("/config/iam", json={"proveedores": [_kc()]})
    r = client.put("/config/iam", json={"proveedores": []}).json()
    assert r["origen"] == "entorno" and not iam_providers.iam_habilitado()


@pytest.mark.parametrize("item", [
    _kc(secret_env="SMTP_PASSWORD"),            # no se puede apuntar a otros secretos
    _kc(secret_env="supersecreto-en-claro"),
    _kc(base_url="ftp://x"),
    _kc(realm=""),
    _kc(nombre="Con Espacios"),
    _kc(tipo="azure"),
])
def test_put_rechaza_invalidos(client, item):
    assert client.put("/config/iam", json={"proveedores": [item]}).status_code == 400


def test_put_rechaza_nombres_repetidos_y_exceso(client):
    assert client.put("/config/iam", json={"proveedores": [_kc(), _kc()]}).status_code == 400
    muchos = [_kc(nombre=f"p{i}") for i in range(config_store.IAM_MAX_PROVEEDORES + 1)]
    assert client.put("/config/iam", json={"proveedores": muchos}).status_code == 400


def test_probar_sin_iam_da_400(client):
    assert client.post("/config/iam/probar").status_code == 400


def test_probar_informa_ok_y_error(client, monkeypatch):
    client.put("/config/iam", json={"proveedores": [_kc("a"), _kc("b")]})
    llamadas = []

    def fake_token(cfg=None):
        llamadas.append(cfg)
        if len(llamadas) == 2:
            raise RuntimeError("timeout")
        return "tok", 300.0

    monkeypatch.setattr(iam_providers, "_fetch_service_token", fake_token)
    res = client.post("/config/iam/probar").json()["resultados"]
    assert [r["ok"] for r in res] == [True, False]
    assert res[1]["error"] == "timeout" and "keycloak:r" in res[0]["proveedor"]


def test_put_entra_valido_e_invalido(client):
    ok = {"nombre": "acme", "tipo": "entra", "tenant": "acme.onmicrosoft.com",
          "client_id": "app-id", "secret_env": "ENTRA_ACME_CLIENT_SECRET"}
    r = client.put("/config/iam", json={"proveedores": [ok]})
    assert r.status_code == 200, r.text
    assert r.json()["proveedores"][0]["tenant"] == "acme.onmicrosoft.com"
    assert isinstance(iam_providers.get_iam_provider(), iam_providers.EntraIAMProvider)
    assert client.put("/config/iam", json={"proveedores": [{**ok, "tenant": ""}]}).status_code == 400
    assert client.put("/config/iam", json={"proveedores": [{**ok, "secret_env": "SMTP_PASSWORD"}]}).status_code == 400


def test_get_muestra_proveedor_del_entorno(client, monkeypatch):
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "keycloak")
    r = client.get("/config/iam").json()
    assert r["origen"] == "entorno" and r["proveedores"][0]["tipo"] == "keycloak"

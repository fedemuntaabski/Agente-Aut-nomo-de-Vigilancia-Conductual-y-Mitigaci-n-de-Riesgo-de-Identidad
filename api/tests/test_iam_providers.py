"""Test de los IAMProvider concretos y del singleton get_iam_provider()
(HU-16, patron adaptador). Sin dependencia nueva -- mismo criterio que el
resto de api/tests/: pytest + monkeypatch, sin responses/requests-mock."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402
import requests  # noqa: E402

from app.scoring import iam_providers  # noqa: E402


class _FakeResponse:
    def __init__(self, status_code: int, payload=None):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"status={self.status_code}")


def test_mock_provider_resolve_found(monkeypatch):
    monkeypatch.setattr(
        iam_providers.requests,
        "get",
        lambda *a, **k: _FakeResponse(200, {"id": "test-uid", "role": "Analista", "department": "Seguridad"}),
    )
    assert iam_providers.MockIAMProvider().resolve("test-uid") == ("Analista", "Seguridad")


def test_mock_provider_resolve_not_found(monkeypatch):
    monkeypatch.setattr(iam_providers.requests, "get", lambda *a, **k: _FakeResponse(404))
    assert iam_providers.MockIAMProvider().resolve("uid-inexistente") == (None, None)


def test_mock_provider_resolve_network_error_propaga(monkeypatch):
    def _raise(*a, **k):
        raise requests.RequestException("mock caido")

    monkeypatch.setattr(iam_providers.requests, "get", _raise)

    with pytest.raises(requests.RequestException):
        iam_providers.MockIAMProvider().resolve("cualquier-uid")


def test_get_iam_provider_dispatch_mock(monkeypatch):
    monkeypatch.setattr(iam_providers, "_iam_provider", None)
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "mock")
    assert isinstance(iam_providers.get_iam_provider(), iam_providers.MockIAMProvider)


def test_get_iam_provider_singleton_devuelve_misma_instancia(monkeypatch):
    monkeypatch.setattr(iam_providers, "_iam_provider", None)
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "mock")
    primera = iam_providers.get_iam_provider()
    segunda = iam_providers.get_iam_provider()
    assert primera is segunda


def test_get_iam_provider_valor_desconocido_levanta_value_error(monkeypatch):
    monkeypatch.setattr(iam_providers, "_iam_provider", None)
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "algo_no_soportado")
    with pytest.raises(ValueError):
        iam_providers.get_iam_provider()


def test_get_iam_provider_dispatch_keycloak(monkeypatch):
    monkeypatch.setattr(iam_providers, "_iam_provider", None)
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "keycloak")
    assert isinstance(iam_providers.get_iam_provider(), iam_providers.KeycloakIAMProvider)


# --- KeycloakIAMProvider ---

def _clear_keycloak_token_cache():
    iam_providers.get_redis_client().delete(iam_providers._keycloak_token_cache_key())


def _fake_token_post(*a, **k):
    return _FakeResponse(200, {"access_token": "tok-123", "expires_in": 300})


def test_keycloak_provider_resolve_found_unwraps_attribute_lists(monkeypatch):
    _clear_keycloak_token_cache()
    monkeypatch.setattr(iam_providers.requests, "post", _fake_token_post)
    monkeypatch.setattr(
        iam_providers.requests,
        "get",
        lambda *a, **k: _FakeResponse(
            200, [{"username": "test-uid", "attributes": {"role": ["Analista"], "department": ["Seguridad"]}}]
        ),
    )
    assert iam_providers.KeycloakIAMProvider().resolve("test-uid") == ("Analista", "Seguridad")


def test_keycloak_provider_resolve_user_not_found(monkeypatch):
    _clear_keycloak_token_cache()
    monkeypatch.setattr(iam_providers.requests, "post", _fake_token_post)
    monkeypatch.setattr(iam_providers.requests, "get", lambda *a, **k: _FakeResponse(200, []))
    assert iam_providers.KeycloakIAMProvider().resolve("uid-inexistente") == (None, None)


def test_keycloak_provider_resolve_missing_attribute_devuelve_parcial(monkeypatch):
    _clear_keycloak_token_cache()
    monkeypatch.setattr(iam_providers.requests, "post", _fake_token_post)
    monkeypatch.setattr(
        iam_providers.requests,
        "get",
        lambda *a, **k: _FakeResponse(200, [{"username": "test-uid", "attributes": {"role": ["Analista"]}}]),
    )
    assert iam_providers.KeycloakIAMProvider().resolve("test-uid") == ("Analista", None)


def test_keycloak_provider_admin_api_caida_propaga(monkeypatch):
    _clear_keycloak_token_cache()
    monkeypatch.setattr(iam_providers.requests, "post", _fake_token_post)

    def _raise(*a, **k):
        raise requests.RequestException("keycloak caido")

    monkeypatch.setattr(iam_providers.requests, "get", _raise)

    with pytest.raises(requests.RequestException):
        iam_providers.KeycloakIAMProvider().resolve("cualquier-uid")


def test_keycloak_service_token_cacheado_y_reusado(monkeypatch):
    _clear_keycloak_token_cache()
    calls = {"n": 0}

    def _post(*a, **k):
        calls["n"] += 1
        return _fake_token_post()

    monkeypatch.setattr(iam_providers.requests, "post", _post)

    token1 = iam_providers._get_service_token()
    token2 = iam_providers._get_service_token()

    assert token1 == token2 == "tok-123"
    assert calls["n"] == 1


def test_keycloak_service_token_refetch_tras_expirar(monkeypatch):
    import json
    import time

    _clear_keycloak_token_cache()
    # epoch bien en el pasado -- inequivoco, sin depender de timing fino
    payload = json.dumps({"expires_at": time.time() - 3600, "access_token": "tok-viejo"})
    iam_providers.get_redis_client().set(iam_providers._keycloak_token_cache_key(), payload)

    monkeypatch.setattr(iam_providers.requests, "post", _fake_token_post)

    assert iam_providers._get_service_token() == "tok-123"



def _fake_keycloak_aplicar(monkeypatch, users):
    """Token + GET de usuarios fijos; registra PUT y POST /logout."""
    llamadas = {"put": [], "logout": []}

    def _post(url, *a, **k):
        if url.endswith("/logout"):
            llamadas["logout"].append(url)
            return _FakeResponse(204)
        return _fake_token_post()

    def _put(url, *a, json=None, **k):
        llamadas["put"].append((url, json))
        return _FakeResponse(204)

    _clear_keycloak_token_cache()
    monkeypatch.setattr(iam_providers.requests, "post", _post)
    monkeypatch.setattr(iam_providers.requests, "put", _put)
    monkeypatch.setattr(iam_providers.requests, "get", lambda *a, **k: _FakeResponse(200, users))
    return llamadas


def test_keycloak_aplicar_riesgo_mergea_atributos_y_no_revoca(monkeypatch):
    user = {"id": "u-1", "username": "demo-pfi", "email": "d@x", "attributes": {"role": ["Analista"]}}
    llamadas = _fake_keycloak_aplicar(monkeypatch, [user])

    assert iam_providers.KeycloakIAMProvider().aplicar_riesgo("demo-pfi", "alto", revocar_sesiones=False) is True

    (url, body), = llamadas["put"]
    assert url.endswith("/users/u-1")
    assert body["email"] == "d@x"
    assert body["attributes"] == {"role": ["Analista"], "ueba_risk_level": ["alto"]}
    assert llamadas["logout"] == []


def test_keycloak_aplicar_riesgo_revoca_sesiones(monkeypatch):
    llamadas = _fake_keycloak_aplicar(monkeypatch, [{"id": "u-1", "username": "demo-pfi"}])
    iam_providers.KeycloakIAMProvider().aplicar_riesgo("demo-pfi", "critico", revocar_sesiones=True)
    assert llamadas["logout"] == [f"{iam_providers.KEYCLOAK_BASE_URL}/admin/realms/{iam_providers.KEYCLOAK_REALM}/users/u-1/logout"]


def test_keycloak_aplicar_riesgo_usuario_inexistente_no_escribe(monkeypatch):
    llamadas = _fake_keycloak_aplicar(monkeypatch, [])
    assert iam_providers.KeycloakIAMProvider().aplicar_riesgo("nadie", "critico", revocar_sesiones=True) is False
    assert llamadas == {"put": [], "logout": []}

@pytest.mark.parametrize("valor", [None, ""])
def test_default_sin_env_var_es_none(valor):
    # Subproceso: IAM_PROVIDER se lee al importar el modulo, y un reload aca
    # reemplazaria clases/singleton para el resto de la sesion de pytest.
    import subprocess

    env = {k: v for k, v in os.environ.items() if k != "IAM_PROVIDER"}
    if valor is not None:
        env["IAM_PROVIDER"] = valor
    out = subprocess.run(
        [sys.executable, "-c", "from app.scoring import iam_providers; print(iam_providers.IAM_PROVIDER)"],
        cwd=str(Path(__file__).resolve().parents[1]), env=env, capture_output=True, text=True, check=True,
    )
    assert out.stdout.strip() == "none"

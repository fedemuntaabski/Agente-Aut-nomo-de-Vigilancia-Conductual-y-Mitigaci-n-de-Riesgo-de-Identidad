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


# --- Cadena de providers y key de cache por entorno ---

class _P:
    def __init__(self, res=(None, None), aplica=False, exc=None):
        self.res, self.aplica, self.exc = res, aplica, exc

    def resolve(self, uid):
        if self.exc:
            raise self.exc
        return self.res

    def aplicar_riesgo(self, uid, nivel, revocar_sesiones):
        if self.exc:
            raise self.exc
        return self.aplica


def test_token_cache_key_distingue_servidor_y_realm():
    a = iam_providers._KcCfg("http://a", "r", "scoring-api", "s")
    assert iam_providers._keycloak_token_cache_key(a) != iam_providers._keycloak_token_cache_key(a._replace(base_url="http://b"))
    assert iam_providers._keycloak_token_cache_key(a) != iam_providers._keycloak_token_cache_key(a._replace(realm="otro"))


def test_chain_resolve_primero_que_conoce_al_uid():
    c = iam_providers.ChainIAMProvider([_P(), _P(("Dev", "TI")), _P(("X", "Y"))])
    assert c.resolve("u") == ("Dev", "TI")


def test_chain_resolve_pasa_al_siguiente_si_uno_falla():
    c = iam_providers.ChainIAMProvider([_P(exc=requests.Timeout("caido")), _P(("Dev", "TI"))])
    assert c.resolve("u") == ("Dev", "TI")


def test_chain_resolve_sin_resultado_y_con_falla_levanta():
    # Si no se pudo consultar a uno, "no existe" no es una respuesta confiable.
    c = iam_providers.ChainIAMProvider([_P(exc=requests.Timeout("caido")), _P()])
    with pytest.raises(requests.Timeout):
        c.resolve("u")
    assert iam_providers.ChainIAMProvider([_P(), _P()]).resolve("u") == (None, None)


def test_chain_aplicar_riesgo_se_detiene_en_el_primero_que_lo_escribe():
    segundo = _P(aplica=True)
    c = iam_providers.ChainIAMProvider([_P(aplica=False), segundo, _P(aplica=True)])
    assert c.aplicar_riesgo("u", "alto", False) is True
    assert iam_providers.ChainIAMProvider([_P(), _P()]).aplicar_riesgo("u", "alto", False) is False


def test_get_iam_provider_lista_arma_cadena_con_keycloak_nombrado(monkeypatch):
    monkeypatch.setattr(iam_providers, "_iam_provider", None)
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "keycloak, keycloak:socio")
    monkeypatch.setenv("KEYCLOAK_SOCIO_REALM", "socio")
    monkeypatch.setenv("KEYCLOAK_SOCIO_CLIENT_ID", "api-socio")
    cadena = iam_providers.get_iam_provider()
    assert isinstance(cadena, iam_providers.ChainIAMProvider)
    assert [p.cfg.realm for p in cadena.providers][1] == "socio"
    assert cadena.providers[1].cfg.client_id == "api-socio"


# --- EntraIAMProvider (Graph mockeado; NO validado en vivo) ---

_ENTRA = iam_providers._EntraCfg("tenant-x", "app-id", "s3cr3t")


def _entra_limpiar():
    iam_providers.get_redis_client().delete(iam_providers._entra_token_cache_key(_ENTRA))


def test_entra_resolve_usa_campos_nativos(monkeypatch):
    _entra_limpiar()
    urls = []
    monkeypatch.setattr(iam_providers.requests, "post", lambda url, **k: urls.append(url) or _fake_token_post())
    monkeypatch.setattr(
        iam_providers.requests, "get",
        lambda *a, **k: _FakeResponse(200, {"id": "g-1", "jobTitle": "Analista", "department": "Seguridad"}),
    )
    assert iam_providers.EntraIAMProvider(_ENTRA).resolve("ana@corp.com") == ("Analista", "Seguridad")
    assert urls == ["https://login.microsoftonline.com/tenant-x/oauth2/v2.0/token"]


def test_entra_usuario_inexistente(monkeypatch):
    _entra_limpiar()
    monkeypatch.setattr(iam_providers.requests, "post", _fake_token_post)
    monkeypatch.setattr(iam_providers.requests, "get", lambda *a, **k: _FakeResponse(404))
    p = iam_providers.EntraIAMProvider(_ENTRA)
    assert p.resolve("nadie") == (None, None)
    assert p.aplicar_riesgo("nadie", "critico", True) is False


def test_entra_aplicar_riesgo_escribe_atributo_y_revoca(monkeypatch):
    _entra_limpiar()
    llamadas = {}
    monkeypatch.setattr(iam_providers.requests, "post", lambda url, **k: (
        _fake_token_post() if "oauth2" in url else llamadas.setdefault("revoke", url) and _FakeResponse(200, {})
    ))
    monkeypatch.setattr(iam_providers.requests, "get", lambda *a, **k: _FakeResponse(200, {"id": "g-1"}))
    monkeypatch.setattr(
        iam_providers.requests, "patch", lambda url, json, **k: llamadas.update(patch=(url, json)) or _FakeResponse(204)
    )
    assert iam_providers.EntraIAMProvider(_ENTRA).aplicar_riesgo("ana@corp.com", "critico", True) is True
    assert llamadas["patch"] == (
        f"{iam_providers.GRAPH_BASE_URL}/users/g-1",
        {"onPremisesExtensionAttributes": {"extensionAttribute1": "critico"}},
    )
    assert llamadas["revoke"].endswith("/users/g-1/revokeSignInSessions")


def test_registro_cubre_los_tipos_de_config():
    from app.scoring import config_store
    assert set(config_store.IAM_TIPOS) == set(iam_providers.PROVEEDORES)


def test_proveedores_entorno(monkeypatch):
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "keycloak,entra:acme")
    monkeypatch.setenv("ENTRA_ACME_TENANT", "acme.onmicrosoft.com")
    kc, entra = iam_providers.proveedores_entorno()
    assert kc["tipo"] == "keycloak" and kc["secret_env"] == "KEYCLOAK_CLIENT_SECRET"
    assert entra["nombre"] == "acme" and entra["tenant"] == "acme.onmicrosoft.com"
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "none")
    assert iam_providers.proveedores_entorno() == []

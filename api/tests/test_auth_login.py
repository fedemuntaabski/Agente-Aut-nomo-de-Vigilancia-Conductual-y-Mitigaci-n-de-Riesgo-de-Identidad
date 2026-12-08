"""POST /auth/login (RNF-03/M6): sin ADMIN_PASSWORD/OPERADOR_PASSWORD, o con el
valor de ejemplo, el usuario se rechaza siempre, con o sin SCORING_STRICT_AUTH.
Redis en memoria y app creada SIN lifespan (no carga modelos). Mismo patron que
test_auth_agente.py.
"""
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import main as scoring_main  # noqa: E402
from app.scoring.auth import LOGIN_MAX_FALLOS, PASSWORDS_PLACEHOLDER, limpiar_fallos_login  # noqa: E402

USUARIOS = [
    ("admin", "ADMIN_PASSWORD", "admin", "SCORING_ADMIN_KEY"),
    ("operador", "OPERADOR_PASSWORD", "operador", "SCORING_API_KEY"),
]


@pytest.fixture(autouse=True)
def _entorno(monkeypatch):
    for var in ("ADMIN_PASSWORD", "OPERADOR_PASSWORD", "SCORING_STRICT_AUTH"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("SCORING_ADMIN_KEY", "admin-key-test")
    monkeypatch.setenv("SCORING_API_KEY", "dashboard-key-test")
    for usuario in ("admin", "operador"):  # el Redis en memoria es del proceso: los fallos se acumulan entre tests
        limpiar_fallos_login(usuario)


@pytest.fixture
def client():
    return TestClient(scoring_main.create_scoring_app())


def _login(client, username, password):
    return client.post("/auth/login", json={"username": username, "password": password})


@pytest.mark.parametrize("strict", [None, "1"])
@pytest.mark.parametrize("usuario,var,default,_key", USUARIOS)
def test_sin_env_var_se_rechaza_aun_con_el_password_por_defecto(
    client, monkeypatch, caplog, strict, usuario, var, default, _key
):
    if strict:
        monkeypatch.setenv("SCORING_STRICT_AUTH", strict)
    with caplog.at_level(logging.WARNING, logger="app.scoring.auth"):
        resp = _login(client, usuario, default)
    assert resp.status_code == 401
    assert var in caplog.text
    assert var not in resp.text  # el motivo queda en el log, no en la respuesta


@pytest.mark.parametrize("strict", [None, "1"])
@pytest.mark.parametrize("usuario,var,default,_key", USUARIOS)
def test_env_var_igual_al_default_se_rechaza(client, monkeypatch, strict, usuario, var, default, _key):
    monkeypatch.setenv(var, default)
    if strict:
        monkeypatch.setenv("SCORING_STRICT_AUTH", strict)
    assert _login(client, usuario, default).status_code == 401


@pytest.mark.parametrize("strict", [None, "1"])
@pytest.mark.parametrize("placeholder", PASSWORDS_PLACEHOLDER)
@pytest.mark.parametrize("usuario,var,default,_key", USUARIOS)
def test_env_var_placeholder_se_rechaza(
    client, monkeypatch, caplog, strict, placeholder, usuario, var, default, _key
):
    monkeypatch.setenv(var, placeholder)
    if strict:
        monkeypatch.setenv("SCORING_STRICT_AUTH", strict)
    with caplog.at_level(logging.WARNING, logger="app.scoring.auth"):
        resp = _login(client, usuario, placeholder)
    assert resp.status_code == 401
    assert var in caplog.text
    assert var not in resp.text


@pytest.mark.parametrize("strict", [None, "1"])
@pytest.mark.parametrize("usuario,var,default,key_var", USUARIOS)
def test_con_env_var_propia_el_login_funciona(client, monkeypatch, strict, usuario, var, default, key_var):
    monkeypatch.setenv(var, "password-propia-123")
    if strict:
        monkeypatch.setenv("SCORING_STRICT_AUTH", strict)
    ok = _login(client, usuario, "password-propia-123")
    assert ok.status_code == 200
    body = ok.json()
    assert body["role"] == usuario
    # Token de sesion opaco, nunca la key fija del tier (C2 seccion 3).
    assert body["api_key"] != os.environ[key_var]
    assert len(body["api_key"]) >= 43
    assert _login(client, usuario, default).status_code == 401
    assert _login(client, usuario, "otra").status_code == 401


def test_usuario_inexistente_da_401(client):
    assert _login(client, "root", "x").status_code == 401


def test_credenciales_no_ascii_dan_401_no_500(client, monkeypatch):
    """compare_digest(str, str) levantaba TypeError con no-ASCII."""
    monkeypatch.setenv("ADMIN_PASSWORD", "una-clave-valida-123")
    assert _login(client, "admin", "ñandú").status_code == 401
    for ruta in ("/usuarios", "/config/umbrales"):
        r = client.get(ruta, headers={"X-API-Key": "ñandú".encode("latin-1")})
        assert r.status_code == 401, ruta
    r = client.delete("/usuarios/x", headers={"X-API-Key": "ñandú".encode("latin-1")})
    assert r.status_code == 403  # tier admin rechaza con 403, no 500


def test_bloqueo_tras_fallos_seguidos(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "password-propia-123")
    for _ in range(LOGIN_MAX_FALLOS):
        assert _login(client, "admin", "mal").status_code == 401
    # bloqueado: ni la password correcta entra; el otro usuario no se ve afectado
    assert _login(client, "admin", "password-propia-123").status_code == 429
    monkeypatch.setenv("OPERADOR_PASSWORD", "otra-password-456")
    assert _login(client, "operador", "otra-password-456").status_code == 200
    limpiar_fallos_login("admin")
    assert _login(client, "admin", "password-propia-123").status_code == 200


def test_login_exitoso_reinicia_el_contador(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "password-propia-123")
    for _ in range(LOGIN_MAX_FALLOS - 1):
        _login(client, "admin", "mal")
    assert _login(client, "admin", "password-propia-123").status_code == 200
    assert _login(client, "admin", "mal").status_code == 401
    assert _login(client, "admin", "password-propia-123").status_code == 200

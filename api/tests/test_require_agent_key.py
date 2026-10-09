"""require_agent_key llamado directo: admin, agent valida, revocada,
desconocida, fail-open y SCORING_STRICT_AUTH. Redis en memoria, sin artefactos.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"

import pytest  # noqa: E402
from fastapi import HTTPException  # noqa: E402

from app.scoring.auth import autorizar_agente, require_agent_key  # noqa: E402
from app.scoring.redis_state import AGENT_KEY_PREFIX, get_redis_client  # noqa: E402

ENTRADA = {"agent_id": "h", "uids": ["u1", "u2"], "enabled": True}


def _borrar():
    redis = get_redis_client()
    for key in list(redis.scan_iter(match=f"scoring:{AGENT_KEY_PREFIX}*")):
        redis.delete(key)


def _provisionar(raw: str, enabled: bool = True) -> None:
    h = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    get_redis_client().set(f"scoring:{AGENT_KEY_PREFIX}{h}",
                           json.dumps({"agent_id": "h", "uids": ["u1"], "enabled": enabled,
                                       "created_at": "2026-10-02T00:00:00Z", "label": None}))


@pytest.fixture(autouse=True)
def _limpio(monkeypatch):
    for var in ("SCORING_ADMIN_KEY", "SCORING_STRICT_AUTH"):
        monkeypatch.delenv(var, raising=False)
    _borrar()
    yield
    _borrar()


def _status(key):
    try:
        require_agent_key(x_api_key=key)
    except HTTPException as exc:
        return exc.status_code
    return 200


def test_admin_key_pasa(monkeypatch):
    monkeypatch.setenv("SCORING_ADMIN_KEY", "adm")
    assert _status("adm") == 200


def test_agent_key_valida_pasa(monkeypatch):
    monkeypatch.setenv("SCORING_ADMIN_KEY", "adm")
    _provisionar("agente-1")
    assert _status("agente-1") == 200


def test_agent_key_revocada_da_401(monkeypatch):
    monkeypatch.setenv("SCORING_ADMIN_KEY", "adm")
    _provisionar("agente-1", enabled=False)
    assert _status("agente-1") == 401


@pytest.mark.parametrize("key", ["desconocida", None])
def test_key_desconocida_o_ausente_da_401(monkeypatch, key):
    monkeypatch.setenv("SCORING_ADMIN_KEY", "adm")
    _provisionar("agente-1")
    assert _status(key) == 401


def test_revocar_todas_no_reabre_la_api():
    _provisionar("agente-1", enabled=False)  # entrada revocada cuenta como "hay keys"
    assert _status("cualquiera") == 401


def test_fail_open_sin_admin_ni_agent_keys():
    assert _status(None) == 200


def test_strict_auth_sin_keys_da_503(monkeypatch):
    monkeypatch.setenv("SCORING_STRICT_AUTH", "1")
    assert _status(None) == 503


# --- Valor de retorno y validacion cruzada (C2 §2) -----------------------

def test_devuelve_la_entrada_de_la_key(monkeypatch):
    monkeypatch.setenv("SCORING_ADMIN_KEY", "adm")
    _provisionar("agente-1")
    assert require_agent_key(x_api_key="agente-1")["agent_id"] == "h"


def test_admin_y_fail_open_devuelven_none(monkeypatch):
    assert require_agent_key(x_api_key=None) is None  # fail-open
    monkeypatch.setenv("SCORING_ADMIN_KEY", "adm")
    assert require_agent_key(x_api_key="adm") is None


def _autorizar(entrada, uid, *agent_id):
    try:
        autorizar_agente(entrada, uid, *agent_id)
    except HTTPException as exc:
        return exc.status_code, exc.detail
    return 200, None


def test_autorizar_sin_entrada_no_restringe():
    assert _autorizar(None, "cualquiera", "otro")[0] == 200


def test_autorizar_agent_id_y_uid_propios():
    assert _autorizar(ENTRADA, "u2", "h")[0] == 200
    assert _autorizar(ENTRADA, "u1")[0] == 200  # confirmar-accion: sin agent_id


@pytest.mark.parametrize("agent_id", ["otro", None])
def test_autorizar_agent_id_ajeno_o_ausente_da_403(agent_id):
    assert _autorizar(ENTRADA, "u1", agent_id)[0] == 403


def test_autorizar_uid_ajeno_da_403():
    assert _autorizar(ENTRADA, "u3", "h")[0] == 403
    assert _autorizar(ENTRADA, "u3")[0] == 403


def test_autorizar_key_vieja_sin_uids_da_403_explicito():
    status, detail = _autorizar({"agent_id": "h", "enabled": True}, "u1", "h")
    assert status == 403
    assert "--uid" in detail

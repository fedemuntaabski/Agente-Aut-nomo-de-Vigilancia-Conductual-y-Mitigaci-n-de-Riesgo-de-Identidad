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

from app.scoring.auth import require_agent_key  # noqa: E402
from app.scoring.redis_state import AGENT_KEY_PREFIX, get_redis_client  # noqa: E402


def _borrar():
    redis = get_redis_client()
    for key in list(redis.scan_iter(match=f"scoring:{AGENT_KEY_PREFIX}*")):
        redis.delete(key)


def _provisionar(raw: str, enabled: bool = True) -> None:
    h = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    get_redis_client().set(f"scoring:{AGENT_KEY_PREFIX}{h}",
                           json.dumps({"agent_id": "h", "enabled": enabled,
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

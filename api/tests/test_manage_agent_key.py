"""scripts/manage_agent_key.py contra el Redis en memoria de la API
(SCORING_FAKE_REDIS) y sin Postgres: `get_redis` y `_log_historial` se
reemplazan, asi que nada toca Upstash ni Supabase. Verifica que lo que da de
alta el script es lo que resuelve `require_agent_key`.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "api"))
sys.path.insert(0, str(REPO / "scripts"))

os.environ["SCORING_FAKE_REDIS"] = "1"

from unittest import mock  # noqa: E402

import pytest  # noqa: E402

# El script hace load_dotenv(.env) al importarse: fuera del entorno aislado
# cargaria REDIS_URL/SUPABASE_DB_URL/keys reales en os.environ del proceso.
with mock.patch("dotenv.load_dotenv"):
    import manage_agent_key as mak  # noqa: E402
from app.scoring.auth import require_agent_key  # noqa: E402
from app.scoring.redis_state import AGENT_KEY_PREFIX, get_redis_client  # noqa: E402


def _borrar():
    redis = get_redis_client()
    for key in list(redis.scan_iter(match=f"scoring:{AGENT_KEY_PREFIX}*")):
        redis.delete(key)


@pytest.fixture
def historial(monkeypatch):
    for var in ("SCORING_ADMIN_KEY", "SCORING_STRICT_AUTH"):
        monkeypatch.delenv(var, raising=False)
    _borrar()
    registro = []
    monkeypatch.setattr(mak, "get_redis", get_redis_client)
    monkeypatch.setattr(mak, "_log_historial",
                        lambda agent_id, key_hash, accion, actor: registro.append((agent_id, key_hash, accion)))
    yield registro
    _borrar()


def _key_impresa(salida: str) -> str:
    lineas = salida.splitlines()
    return lineas[lineas.index("KEY EN CLARO (se muestra una sola vez, no se puede recuperar despues):") + 1].strip()


def test_alta_guarda_hash_y_uids_y_la_api_la_resuelve(historial, capsys):
    mak.main(["alta", "host-a", "--uid", "demo-pfi", "--uid", "otro", "--actor", "test"])
    raw = _key_impresa(capsys.readouterr().out)
    key_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()

    entrada = json.loads(get_redis_client().get(f"scoring:{AGENT_KEY_PREFIX}{key_hash}"))
    assert entrada["agent_id"] == "host-a"
    assert entrada["uids"] == ["demo-pfi", "otro"]
    assert raw not in json.dumps(entrada)  # nunca la key en claro
    assert historial == [("host-a", key_hash, "alta")]
    assert require_agent_key(x_api_key=raw)["uids"] == ["demo-pfi", "otro"]


def test_revocar_deshabilita_y_loguea(historial, capsys):
    mak.main(["alta", "host-a", "--uid", "demo-pfi"])
    raw = _key_impresa(capsys.readouterr().out)
    mak.main(["revocar", "host-a"])
    key_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()

    entrada = json.loads(get_redis_client().get(f"scoring:{AGENT_KEY_PREFIX}{key_hash}"))
    assert entrada["enabled"] is False
    assert [h[2] for h in historial] == ["alta", "revocacion"]
    with pytest.raises(Exception) as exc:
        require_agent_key(x_api_key=raw)
    assert exc.value.status_code == 401


def test_alta_sin_uid_falla(historial):
    with pytest.raises(SystemExit):
        mak.main(["alta", "host-a"])
    assert historial == []

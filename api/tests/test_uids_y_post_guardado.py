"""GET /usuarios lee el SET de uids (sin SCAN) y una falla de Redis despues de guardar el estado no da 500."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["SCORING_FAKE_REDIS"] = "1"

from app.scoring import redis_state as rs  # noqa: E402


def test_set_de_uids_sigue_update_y_reset():
    rs.update_state("uid-set-a", lambda s: s)
    rs.save_state("uid-set-b", rs.UserScoringState())
    assert {"uid-set-a", "uid-set-b"} <= set(rs.list_uids())
    rs.reset_state("uid-set-a")
    assert "uid-set-a" not in rs.list_uids()


def test_registrar_uids_existentes_toma_estados_viejos():
    cliente = rs.get_redis_client()
    cliente.set("scoring:uid-viejo", rs.json.dumps(rs.asdict(rs.UserScoringState())))
    cliente.set("scoring:dedup:abc", "{}")  # no es un uid
    assert "uid-viejo" not in rs.list_uids()
    rs.registrar_uids_existentes()
    uids = rs.list_uids()
    assert "uid-viejo" in uids and "dedup:abc" not in uids


def test_falla_despues_de_guardar_no_tira(monkeypatch):
    import pytest

    from conftest import _artefactos_reales
    if not _artefactos_reales():
        pytest.skip("faltan artefactos de modelo")
    from datetime import datetime, timezone

    from app.scoring import artifacts as art, hybrid_service as hs

    def _redis_caido(*a, **k):
        raise ConnectionError("redis caido (simulado)")

    monkeypatch.setattr(hs, "get_notif_niveles", _redis_caido)
    llamadas = []
    original = hs.update_state

    def _iam_falla(uid, fn):  # el primer update_state (estado) pasa; el de IAM falla
        llamadas.append(uid)
        if len(llamadas) > 1:
            raise ConnectionError("redis caido (simulado)")
        return original(uid, fn)

    monkeypatch.setattr(hs, "update_state", _iam_falla)
    ev = {"id": 1, "uid": "uid-post-guardado", "uidType": "name", "type": "file_written", "params": {},
          "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "location": None, "role": None,
          "isLocalIP": None}
    res = hs.process_event(ev["uid"], ev, art.load_artifacts())
    assert res["nivel_sugerido"] is not None and len(llamadas) == 2
    assert rs.load_state("uid-post-guardado").total_events == 1

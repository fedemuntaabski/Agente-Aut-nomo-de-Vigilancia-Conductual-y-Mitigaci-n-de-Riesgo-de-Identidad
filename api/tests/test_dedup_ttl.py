"""Las claves de dedup deben expirar en Redis real (antes: sin TTL, nunca se borraban)."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["SCORING_FAKE_REDIS"] = "1"

from app.scoring import dedup_service  # noqa: E402


class _RedisEspia:
    def __init__(self):
        self.llamadas = []
        self.store = {}

    def set(self, key, value, ex=None):
        self.llamadas.append((key, ex))
        self.store[key] = value

    def get(self, key):
        return self.store.get(key)


def test_store_response_pasa_ttl_nativo_y_sigue_deduplicando(monkeypatch):
    redis = _RedisEspia()
    monkeypatch.setattr(dedup_service, "get_redis_client", lambda: redis)
    dedup_service.store_response("abc", {"ok": 1})
    (key, ex), = redis.llamadas
    assert ex is not None and ex >= dedup_service.DEDUP_TTL_SECONDS
    assert dedup_service.get_cached_response("abc") == {"ok": 1}


def test_stand_in_en_memoria_acepta_ex():
    from app.scoring.redis_state import _InMemoryRedis

    r = _InMemoryRedis()
    r.set("k", "v", ex=10)
    assert r.get("k") == "v"

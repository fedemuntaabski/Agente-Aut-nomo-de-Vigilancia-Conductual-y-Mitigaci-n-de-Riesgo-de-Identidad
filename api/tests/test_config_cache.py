"""H7: cache en proceso de la config (SCORING_CONFIG_CACHE_SEG). Apagado = un GET a Redis por lectura, como antes."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from app.scoring import config_store as cs  # noqa: E402


class Contador:
    def __init__(self):
        self.d, self.gets = {}, 0

    def get(self, k):
        self.gets += 1
        return self.d.get(k)

    def set(self, k, v):
        self.d[k] = v

    def mset(self, m):
        self.d.update(m)


@pytest.fixture
def redis(monkeypatch):
    r = Contador()
    monkeypatch.setattr(cs, "get_redis_client", lambda: r)
    cs._cache.clear()
    yield r
    cs._cache.clear()


def test_apagado_lee_redis_siempre(redis, monkeypatch):
    monkeypatch.delenv("SCORING_CONFIG_CACHE_SEG", raising=False)
    for _ in range(3):
        assert cs.get_umbral_aprendizaje() == cs.UMBRAL_APRENDIZAJE_DEFAULT
    assert redis.gets == 3 and cs._cache == {}


def test_prendido_cachea_y_un_put_invalida(redis, monkeypatch):
    monkeypatch.setenv("SCORING_CONFIG_CACHE_SEG", "60")
    cs.get_umbral_aprendizaje()
    cs.get_umbral_aprendizaje()
    assert redis.gets == 1
    cs.set_umbral_aprendizaje(35)
    assert cs.get_umbral_aprendizaje() == 35 and redis.gets == 2


def test_prendido_vence_por_ttl(redis, monkeypatch):
    monkeypatch.setenv("SCORING_CONFIG_CACHE_SEG", "60")
    reloj = [1000.0]
    monkeypatch.setattr(cs.time, "monotonic", lambda: reloj[0])
    cs.get_umbral_aprendizaje()
    redis.d[cs.UMBRAL_APRENDIZAJE_REDIS_KEY] = '{"umbral": 50}'  # otra API escribio en el Redis compartido
    assert cs.get_umbral_aprendizaje() == cs.UMBRAL_APRENDIZAJE_DEFAULT
    reloj[0] += 61
    assert cs.get_umbral_aprendizaje() == 50 and redis.gets == 2

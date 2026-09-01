"""Test del wrapper cache+fail-safe de iam_service.py (HU-16, refactor a
patron adaptador). No hay nada previo en api/tests/ para IAM -- ver
test_hybrid_service_backdated.py para el mismo patron de sys.path/env.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

from app.scoring import iam_service  # noqa: E402
from app.scoring.redis_state import get_redis_client  # noqa: E402


class _FakeProvider:
    def __init__(self, result=None, exc=None):
        self.result = result
        self.exc = exc
        self.calls = 0

    def resolve(self, uid):
        self.calls += 1
        if self.exc is not None:
            raise self.exc
        return self.result


def _clear_cache(uid: str) -> None:
    get_redis_client().delete(iam_service._cache_key(uid))


def test_cache_hit_no_llama_al_provider(monkeypatch):
    uid = "test-iam-service-cache-hit"
    _clear_cache(uid)
    iam_service._store_cached(uid, "Analista", "Seguridad")

    def _boom():
        raise AssertionError("no deberia llamar al provider en un cache hit")

    monkeypatch.setattr(iam_service, "get_iam_provider", _boom)

    assert iam_service.resolver_rol_departamento(uid) == ("Analista", "Seguridad")


def test_cache_miss_llama_al_provider_y_cachea(monkeypatch):
    uid = "test-iam-service-cache-miss"
    _clear_cache(uid)
    fake = _FakeProvider(result=("Operador SOC", "Seguridad"))
    monkeypatch.setattr(iam_service, "get_iam_provider", lambda: fake)

    assert iam_service.resolver_rol_departamento(uid) == ("Operador SOC", "Seguridad")
    assert fake.calls == 1

    # segunda llamada: ya cacheado, no vuelve a pegarle al provider
    assert iam_service.resolver_rol_departamento(uid) == ("Operador SOC", "Seguridad")
    assert fake.calls == 1


def test_provider_levanta_excepcion_devuelve_none_none_sin_propagar(monkeypatch, caplog):
    uid = "test-iam-service-provider-fail"
    _clear_cache(uid)
    fake = _FakeProvider(exc=RuntimeError("boom"))
    monkeypatch.setattr(iam_service, "get_iam_provider", lambda: fake)
    caplog.set_level("WARNING", logger="app.scoring.iam_service")

    assert iam_service.resolver_rol_departamento(uid) == (None, None)

    warnings = [r for r in caplog.records if r.levelname == "WARNING"]
    assert any("iam_service" in r.getMessage() for r in warnings)

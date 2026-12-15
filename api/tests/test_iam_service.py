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

import pytest  # noqa: E402

from app.scoring import iam_providers, iam_service  # noqa: E402
from app.scoring.redis_state import get_redis_client  # noqa: E402


@pytest.fixture(autouse=True)
def _provider_activo(monkeypatch):
    # Desde la auditoria v7 el default es IAM_PROVIDER=none (short-circuit
    # sin cache ni provider); estos tests ejercitan el camino con provider.
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "keycloak")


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


def test_provider_none_no_llama_al_provider(monkeypatch):
    uid = "test-iam-service-none"
    _clear_cache(uid)
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "none")

    def _boom():
        raise AssertionError("con IAM_PROVIDER=none no deberia llamar al provider")

    monkeypatch.setattr(iam_service, "get_iam_provider", _boom)

    assert iam_service.resolver_rol_departamento(uid) == (None, None)
    assert get_redis_client().get(iam_service._cache_key(uid)) is None


def test_falla_se_cachea_con_ttl_corto_y_reintenta_al_vencer(monkeypatch):
    uid = "test-iam-service-fail-cache"
    _clear_cache(uid)
    fake = _FakeProvider(exc=RuntimeError("IAM caido"))
    monkeypatch.setattr(iam_service, "get_iam_provider", lambda: fake)
    ahora = [1_000_000.0]
    monkeypatch.setattr(iam_service.time, "time", lambda: ahora[0])

    assert iam_service.resolver_rol_departamento(uid) == (None, None)
    assert fake.calls == 1

    # dentro del TTL de falla: no vuelve a pegarle al provider
    ahora[0] += iam_service.IAM_FAIL_CACHE_TTL_SECONDS - 1
    assert iam_service.resolver_rol_departamento(uid) == (None, None)
    assert fake.calls == 1

    # vencido el TTL de falla: reintenta, y si el provider volvio, cachea el exito
    ahora[0] += 2
    fake.exc = None
    fake.result = ("Analista", "Seguridad")
    assert iam_service.resolver_rol_departamento(uid) == ("Analista", "Seguridad")
    assert fake.calls == 2
    _clear_cache(uid)


def test_exito_se_cachea_hasta_el_ttl_y_reconsulta_al_vencer(monkeypatch):
    uid = "test-iam-service-ttl-exito"
    _clear_cache(uid)
    fake = _FakeProvider(result=("Analista", "Seguridad"))
    monkeypatch.setattr(iam_service, "get_iam_provider", lambda: fake)
    ahora = [1_000_000.0]
    monkeypatch.setattr(iam_service.time, "time", lambda: ahora[0])

    assert iam_service.resolver_rol_departamento(uid) == ("Analista", "Seguridad")
    assert fake.calls == 1

    # 1799 s despues (TTL 30 min = 1800 s): sigue cacheado, no consulta
    ahora[0] += iam_service.IAM_CACHE_TTL_SECONDS - 1
    assert iam_service.resolver_rol_departamento(uid) == ("Analista", "Seguridad")
    assert fake.calls == 1

    # 1801 s despues: vencio, reconsulta
    ahora[0] += 2
    fake.result = ("Gerente", "Finanzas")
    assert iam_service.resolver_rol_departamento(uid) == ("Gerente", "Finanzas")
    assert fake.calls == 2
    _clear_cache(uid)



# --- UEBA -> IAM (sincronizar_riesgo_iam) ---

class _FakeAplicador:
    def __init__(self, exc=None):
        self.exc = exc
        self.calls = []

    def aplicar_riesgo(self, uid, nivel, revocar_sesiones):
        self.calls.append((uid, nivel, revocar_sesiones))
        if self.exc is not None:
            raise self.exc
        return True


def test_sincronizar_riesgo_revoca_solo_en_critico(monkeypatch):
    fake = _FakeAplicador()
    monkeypatch.setattr(iam_service, "get_iam_provider", lambda: fake)
    assert iam_service.sincronizar_riesgo_iam("u", "alto") is True
    assert iam_service.sincronizar_riesgo_iam("u", "critico") is True
    assert fake.calls == [("u", "alto", False), ("u", "critico", True)]


def test_sincronizar_riesgo_falla_devuelve_false_sin_levantar(monkeypatch):
    uid = "test-iam-sync-falla"
    get_redis_client().delete(iam_service._sync_fail_key(uid))
    monkeypatch.setattr(iam_service, "get_iam_provider", lambda: _FakeAplicador(exc=RuntimeError("caido")))
    assert iam_service.sincronizar_riesgo_iam(uid, "critico") is False
    get_redis_client().delete(iam_service._sync_fail_key(uid))


def test_sincronizar_riesgo_falla_se_cachea_y_reintenta_al_vencer(monkeypatch):
    """Con el IAM caido, cada evento pagaba el timeout de aplicar_riesgo
    (~1 s medido, 2026-10-17): la falla se recuerda IAM_FAIL_CACHE_TTL."""
    uid = "test-iam-sync-fail-cache"
    get_redis_client().delete(iam_service._sync_fail_key(uid))
    fake = _FakeAplicador(exc=RuntimeError("IAM caido"))
    monkeypatch.setattr(iam_service, "get_iam_provider", lambda: fake)
    ahora = [1_000_000.0]
    monkeypatch.setattr(iam_service.time, "time", lambda: ahora[0])

    assert iam_service.sincronizar_riesgo_iam(uid, "alto") is False
    assert len(fake.calls) == 1

    ahora[0] += iam_service.IAM_FAIL_CACHE_TTL_SECONDS - 1
    assert iam_service.sincronizar_riesgo_iam(uid, "critico") is False
    assert len(fake.calls) == 1  # dentro del TTL de falla: no le pega al IAM

    ahora[0] += 2
    fake.exc = None
    assert iam_service.sincronizar_riesgo_iam(uid, "critico") is True
    assert fake.calls[-1] == (uid, "critico", True)
    get_redis_client().delete(iam_service._sync_fail_key(uid))


def test_sincronizar_riesgo_con_iam_none_no_llama(monkeypatch):
    monkeypatch.setattr(iam_providers, "IAM_PROVIDER", "none")
    monkeypatch.setattr(iam_service, "get_iam_provider", lambda: pytest.fail("no debe llamar al provider"))
    assert iam_service.sincronizar_riesgo_iam("u", "critico") is False


def test_sincronizar_riesgo_uid_desconocido_para_el_iam_no_cuenta_como_sincronizado(monkeypatch):
    class _SinUsuario:
        def aplicar_riesgo(self, uid, nivel, revocar_sesiones):
            return False

    monkeypatch.setattr(iam_service, "get_iam_provider", lambda: _SinUsuario())
    assert iam_service.sincronizar_riesgo_iam("u", "alto") is False

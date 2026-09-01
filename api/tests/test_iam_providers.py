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
    def __init__(self, status_code: int, payload: dict | None = None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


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


def test_get_iam_provider_default_es_mock(monkeypatch):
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

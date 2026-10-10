"""RF 2.3, iteracion 2, prerequisito 2 (docs/general/diagnostico_auth_por_agente_parte2_20260828.md,
seccion 2): circuit breaker de ScoringClient para distinguir 401/403 (key
revocada, permanente) de 5xx/timeout (servidor caido, transitorio).

Mismo patron de sys.path que el resto de agent/tests/.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest  # noqa: E402
import requests  # noqa: E402

from agent.api_client import ScoringClient, es_error_auth  # noqa: E402


class _FakeResponse:
    def __init__(self, status_code: int):
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)

    def json(self) -> dict:
        return {}


def _client(threshold: int = 3) -> ScoringClient:
    return ScoringClient("http://127.0.0.1", api_key="k", breaker_threshold=threshold,
                          connect_retry_attempts=0)


def _queue_responses(monkeypatch, client: ScoringClient, statuses: list[int]) -> None:
    responses = iter(_FakeResponse(s) for s in statuses)
    monkeypatch.setattr(client._session, "request", lambda *a, **kw: next(responses))


def test_tres_401_consecutivos_abre_el_breaker(monkeypatch):
    client = _client(threshold=3)
    _queue_responses(monkeypatch, client, [401, 401, 401])
    for _ in range(3):
        with pytest.raises(requests.HTTPError):
            client.post_event({})
    assert client.breaker_open is True


def test_menos_del_umbral_seguido_de_200_no_abre_y_resetea(monkeypatch):
    client = _client(threshold=3)
    _queue_responses(monkeypatch, client, [401, 401, 200])
    with pytest.raises(requests.HTTPError):
        client.post_event({})
    with pytest.raises(requests.HTTPError):
        client.post_event({})
    client.post_event({})
    assert client.breaker_open is False
    assert client._consecutive_auth_failures == 0


def test_breaker_abierto_cierra_en_el_primer_2xx(monkeypatch):
    client = _client(threshold=3)
    _queue_responses(monkeypatch, client, [401, 401, 401, 200])
    for _ in range(3):
        with pytest.raises(requests.HTTPError):
            client.post_event({})
    assert client.breaker_open is True

    client.post_event({})
    assert client.breaker_open is False
    assert client._consecutive_auth_failures == 0


def test_401_puede_venir_de_cualquiera_de_los_3_metodos_estado_compartido(monkeypatch):
    client = _client(threshold=3)
    _queue_responses(monkeypatch, client, [401, 401, 401])
    with pytest.raises(requests.HTTPError):
        client.post_event({})
    with pytest.raises(requests.HTTPError):
        client.confirmar_accion("uid", "alertar", "ejecutado", [], "2026-01-01T00:00:00Z")
    with pytest.raises(requests.HTTPError):
        client.reset_uid("uid")
    assert client.breaker_open is True


def test_500_no_mueve_el_contador_de_auth(monkeypatch):
    client = _client(threshold=3)
    _queue_responses(monkeypatch, client, [500])
    with pytest.raises(requests.HTTPError):
        client.post_event({})
    assert client.breaker_open is False
    assert client._consecutive_auth_failures == 0


def test_es_error_auth_distingue_401_403_de_5xx_y_timeout():
    resp_401 = _FakeResponse(401)
    resp_403 = _FakeResponse(403)
    resp_500 = _FakeResponse(500)

    assert es_error_auth(requests.HTTPError(response=resp_401)) is True
    assert es_error_auth(requests.HTTPError(response=resp_403)) is True
    assert es_error_auth(requests.HTTPError(response=resp_500)) is False
    assert es_error_auth(requests.ConnectionError("no route")) is False
    assert es_error_auth(requests.Timeout("timed out")) is False

"""Cliente HTTP contra la API de scoring (POST /eventos).

Compartido por el agente PEP y por `scripts/simulator.py`: ambos son clientes
externos del mismo endpoint y no deben duplicar el manejo de sesión y auth.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import logging
import random
import time
from urllib.parse import urlsplit

import requests


logger = logging.getLogger("agent.api_client")

# RF 2.3, iteracion 2, prerequisito 2: 401/403 (key revocada) es una senal
# permanente, no transitoria como un 5xx/timeout. Distinguirla es lo que le
# permite al circuit breaker de ScoringClient abrir sin confundirla con una
# caida de servidor.
AUTH_STATUS_CODES = frozenset({401, 403})


def es_error_auth(exc: requests.RequestException) -> bool:
    """True si `exc` vino de un 401/403 (requests.HTTPError con `.response`
    seteado), no de un 5xx/timeout/connection error."""
    status = getattr(getattr(exc, "response", None), "status_code", None)
    return status in AUTH_STATUS_CODES


# 408 (timeout de request) y 429 (rate limit) son 4xx transitorios: reenviar
# el mismo evento mas tarde puede funcionar, igual que un 5xx.
TRANSIENT_4XX_STATUS_CODES = frozenset({408, 429})


def es_rechazo_definitivo(exc: requests.RequestException) -> bool:
    """True si la API rechazo el evento con un 4xx que reenviarlo no cambia
    (400/413/422...). 401/403 quedan afuera a proposito: alimentan el circuit
    breaker y se bufferizan (ver es_error_auth)."""
    status = getattr(getattr(exc, "response", None), "status_code", None)
    return (
        status is not None
        and 400 <= status < 500
        and status not in AUTH_STATUS_CODES
        and status not in TRANSIENT_4XX_STATUS_CODES
    )


LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})


def es_url_loopback(url: str) -> bool:
    return urlsplit(url).hostname in LOOPBACK_HOSTS


def exigir_https_fuera_de_loopback(url: str) -> None:
    """Fuera de loopback solo https: con http la X-API-Key y el evento viajan
    en claro (el 308 de Caddy a https llega tarde, ver
    informes_codigo_e75/02_seguridad.md, seccion 1)."""
    if urlsplit(url).scheme != "https" and not es_url_loopback(url):
        raise ValueError(
            f"api_url {url!r}: fuera de loopback (127.0.0.1, ::1, localhost) "
            "solo se acepta https://"
        )


@dataclass
class ScoringClient:
    """Sesión HTTP reutilizable. Usar como context manager para cerrarla."""

    api_url: str
    api_key: str | None = None
    timeout_sec: float = 30.0
    connect_retry_attempts: int = 2
    connect_retry_backoff_sec: float = 0.25
    # RF 2.3 iteracion 2, prerequisito 2: circuit breaker compartido entre
    # post_event/confirmar_accion/reset_uid (una sola key por proceso, un
    # 401/403 en cualquiera de los 3 es la misma senal de credencial muerta).
    breaker_threshold: int = 3
    _consecutive_auth_failures: int = field(default=0, init=False, repr=False)
    breaker_open: bool = field(default=False, init=False)
    _session: requests.Session = field(default_factory=requests.Session, init=False, repr=False)

    def __post_init__(self) -> None:
        exigir_https_fuera_de_loopback(self.api_url)
        self.api_url = self.api_url.rstrip("/")
        if self.api_key:
            self._session.headers["X-API-Key"] = self.api_key

    def __enter__(self) -> "ScoringClient":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        self._session.close()

    def _request(self, method: str, path: str, **kwargs) -> requests.Response:
        """Reintenta ConnectionError/Timeout (fallas de transporte) y 5xx
        (falla transitoria del servidor) con el mismo backoff. 4xx nunca
        reintenta: es un error de cliente, reintentar no cambia el resultado."""
        url = f"{self.api_url}{path}"
        attempts = max(1, self.connect_retry_attempts + 1)
        for attempt in range(1, attempts + 1):
            try:
                resp = self._session.request(method, url, timeout=self.timeout_sec, **kwargs)
            except (requests.ConnectionError, requests.Timeout) as exc:
                if attempt >= attempts:
                    raise
                self._esperar_reintento(method, path, attempt, attempts, exc)
                continue
            if resp.status_code >= 500 and attempt < attempts:
                self._esperar_reintento(method, path, attempt, attempts, f"HTTP {resp.status_code}")
                continue
            self._actualizar_breaker(method, path, resp.status_code)
            return resp

    def _esperar_reintento(self, method: str, path: str, attempt: int, attempts: int, motivo) -> None:
        backoff = self.connect_retry_backoff_sec * (2 ** (attempt - 1))
        jitter = random.uniform(0.0, 0.05)
        sleep_sec = backoff + jitter
        logger.warning(
            "Fallo transitorio (%s %s), reintento %d/%d en %.2fs: %s",
            method,
            path,
            attempt,
            attempts - 1,
            sleep_sec,
            motivo,
        )
        time.sleep(sleep_sec)

    def _actualizar_breaker(self, method: str, path: str, status_code: int) -> None:
        """Unico punto de paso de las 3 llamadas publicas (post_event,
        confirmar_accion, reset_uid pasan todas por _request antes de su
        propio raise_for_status). Cierra al primer 2xx; abre a los
        `breaker_threshold` 401/403 consecutivos."""
        if 200 <= status_code < 300:
            if self.breaker_open or self._consecutive_auth_failures:
                logger.info(
                    "Circuit breaker cerrado (%s %s respondio 2xx): credencial valida de nuevo",
                    method, path,
                )
            self._consecutive_auth_failures = 0
            self.breaker_open = False
        elif status_code in AUTH_STATUS_CODES:
            self._consecutive_auth_failures += 1
            if not self.breaker_open and self._consecutive_auth_failures >= self.breaker_threshold:
                self.breaker_open = True
                logger.error(
                    "Circuit breaker ABIERTO: %d respuestas %d consecutivas (%s %s) - "
                    "credencial revocada o invalida, no una caida transitoria de servidor",
                    self._consecutive_auth_failures, status_code, method, path,
                )

    def post_event(self, event: dict) -> dict:
        """Envía un evento y devuelve el veredicto del PDP (EventoScoreOut)."""
        resp = self._request("POST", "/eventos", json=event)
        resp.raise_for_status()
        return resp.json()

    def reset_uid(self, uid: str) -> dict:
        """Limpia el estado acumulado del uid en Redis (no toca el historial)."""
        resp = self._request("POST", f"/usuarios/{uid}/reset")
        resp.raise_for_status()
        return resp.json()

    def confirmar_accion(self, uid: str, accion_id: str, estado: str,
                          detalle: list[str], timestamp: str) -> dict:
        """RF-11: confirma a la API que la mitigación `accion_id` se ejecutó
        (o falló) realmente en el host. Solo se llama en modo real, nunca en
        dry-run (ver agent/main.py)."""
        payload = {"accion_id": accion_id, "estado": estado, "detalle": detalle, "timestamp": timestamp}
        resp = self._request("POST", f"/usuarios/{uid}/confirmar-accion", json=payload)
        resp.raise_for_status()
        return resp.json()

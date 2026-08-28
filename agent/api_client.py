"""Cliente HTTP contra la API de scoring (POST /eventos).

Compartido por el agente PEP y por `scripts/simulator.py`: ambos son clientes
externos del mismo endpoint y no deben duplicar el manejo de sesión y auth.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import logging
import random
import time

import requests


logger = logging.getLogger("agent.api_client")


@dataclass
class ScoringClient:
    """Sesión HTTP reutilizable. Usar como context manager para cerrarla."""

    api_url: str
    api_key: str | None = None
    timeout_sec: float = 30.0
    connect_retry_attempts: int = 2
    connect_retry_backoff_sec: float = 0.25
    _session: requests.Session = field(default_factory=requests.Session, init=False, repr=False)

    def __post_init__(self) -> None:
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

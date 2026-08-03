"""Cliente HTTP contra la API de scoring (POST /eventos).

Compartido por el agente PEP y por `scripts/simulator.py`: ambos son clientes
externos del mismo endpoint y no deben duplicar el manejo de sesión y auth.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import requests


@dataclass
class ScoringClient:
    """Sesión HTTP reutilizable. Usar como context manager para cerrarla."""

    api_url: str
    api_key: str | None = None
    timeout_sec: float = 30.0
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

    def post_event(self, event: dict) -> dict:
        """Envía un evento y devuelve el veredicto del PDP (EventoScoreOut)."""
        resp = self._session.post(f"{self.api_url}/eventos", json=event, timeout=self.timeout_sec)
        resp.raise_for_status()
        return resp.json()

    def reset_uid(self, uid: str) -> dict:
        """Limpia el estado acumulado del uid en Redis (no toca el historial)."""
        resp = self._session.post(f"{self.api_url}/usuarios/{uid}/reset", timeout=self.timeout_sec)
        resp.raise_for_status()
        return resp.json()

    def confirmar_accion(self, uid: str, accion_id: str, estado: str,
                          detalle: list[str], timestamp: str) -> dict:
        """RF-11: confirma a la API que la mitigación `accion_id` se ejecutó
        (o falló) realmente en el host. Solo se llama en modo real, nunca en
        dry-run (ver agent/main.py)."""
        payload = {"accion_id": accion_id, "estado": estado, "detalle": detalle, "timestamp": timestamp}
        resp = self._session.post(f"{self.api_url}/usuarios/{uid}/confirmar-accion",
                                   json=payload, timeout=self.timeout_sec)
        resp.raise_for_status()
        return resp.json()

"""Patron adaptador para IAM (HU-16, ver CLAUDE.md secc. "Mock IAM" / "Extender
IAMProvider"). Cada `IAMProvider` hace SOLO la llamada cruda al sistema externo
y devuelve `(role, department)` o levanta -- nunca cachea, nunca se traga una
excepcion. Cache Redis + fail-safe (nunca levanta, nunca bloquea POST /eventos)
viven en `iam_service.py`, que envuelve a cualquier provider de este modulo.

Seleccion de provider via `IAM_PROVIDER` (default "mock"), instanciado una
sola vez con un singleton liviano (mismo criterio que
`redis_state.get_redis_client()`: global lazy, sin lifespan wiring -- no la
complejidad de `artifacts.py`). Cambiar `IAM_PROVIDER` en caliente requiere
reiniciar el proceso, mismo limite que `SCORING_FAKE_REDIS`/`get_redis_client`.
"""
from __future__ import annotations

import logging
import os
from typing import Protocol

import requests

logger = logging.getLogger("app.scoring.iam_providers")


class IAMProvider(Protocol):
    def resolve(self, uid: str) -> tuple[str | None, str | None]:
        """Devuelve (role, department) o levanta. El fail-safe (nunca
        propagar, devolver (None, None) ante cualquier falla) vive en el
        wrapper de iam_service.py, no aca."""
        ...


# --- Mock provider: mismo contrato HTTP de iam_mock/ desde el diagnostico
# original (Eje 3 (b)), sin cambios de comportamiento tras el refactor a
# adaptador.

IAM_MOCK_URL = os.getenv("IAM_MOCK_URL", "http://localhost:8002")
# Corto porque vive en el camino de scoring en caliente (no en notificaciones,
# donde SMTP_TIMEOUT_SEC/GEMINI_TIMEOUT_SEC pueden ser mas generosos) -- pero
# sigue siendo un mock local, no un tercero real.
IAM_TIMEOUT_SEC = 1.5


class MockIAMProvider:
    """Wrapea iam_mock/ (proceso propio, sin Docker, puerto 8002) -- no se
    toca su contrato HTTP (`GET /Users/{uid}`)."""

    def resolve(self, uid: str) -> tuple[str | None, str | None]:
        resp = requests.get(f"{IAM_MOCK_URL}/Users/{uid}", timeout=IAM_TIMEOUT_SEC)
        if resp.status_code != 200:
            logger.info("iam_providers: uid=%r no resuelto por el mock IAM (status=%s)", uid, resp.status_code)
            return None, None
        data = resp.json()
        return data.get("role"), data.get("department")


# --- Seleccion de provider ---

IAM_PROVIDER = os.getenv("IAM_PROVIDER", "mock")

_iam_provider: IAMProvider | None = None


def get_iam_provider() -> IAMProvider:
    global _iam_provider
    if _iam_provider is None:
        if IAM_PROVIDER == "mock":
            _iam_provider = MockIAMProvider()
        else:
            raise ValueError(f"IAM_PROVIDER desconocido: {IAM_PROVIDER!r}")
    return _iam_provider

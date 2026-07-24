"""Autenticación por API key de la API de scoring (Fase 7).

Dos tiers vía header `X-API-Key`, sin acoplar a Supabase ni a `app.config`:

- `SCORING_API_KEY`  -> tier dashboard: lecturas + PUT /config/umbrales.
- `SCORING_ADMIN_KEY` -> tier admin/ops: POST /eventos, POST /reset.

La auth se "enciende" sola cuando las env vars están seteadas. Si NINGUNA key
está configurada, `require_api_key` y `require_admin_key` pasan sin validar
(dev local y `run_regression_test.py` in-process quedan sin fricción).
"""
from __future__ import annotations

import hmac
import os

from fastapi import Header, HTTPException


def _configured(name: str) -> str | None:
    value = os.getenv(name)
    return value or None


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Tier dashboard: acepta la key de dashboard o la de admin (superset)."""
    valid = [key for key in (_configured("SCORING_API_KEY"), _configured("SCORING_ADMIN_KEY")) if key]
    if not valid:
        return
    if x_api_key and any(hmac.compare_digest(x_api_key, key) for key in valid):
        return
    raise HTTPException(status_code=401, detail="API key inválida o ausente")


def require_admin_key(x_api_key: str | None = Header(default=None)) -> None:
    """Tier admin/ops: exige exactamente la key de administrador."""
    admin = _configured("SCORING_ADMIN_KEY")
    if admin is None:
        return
    if x_api_key and hmac.compare_digest(x_api_key, admin):
        return
    raise HTTPException(status_code=403, detail="Se requiere key de administrador")

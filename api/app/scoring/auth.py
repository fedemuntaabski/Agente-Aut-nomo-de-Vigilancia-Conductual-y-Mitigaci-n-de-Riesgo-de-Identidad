"""Autenticación por API key de la API de scoring (Fase 7, tier agente RF 2.3).

Tres tiers vía header `X-API-Key`, sin acoplar a Supabase ni a `app.config`:

- `SCORING_API_KEY`  -> tier dashboard: lecturas + PUT /config/umbrales.
- `SCORING_AGENT_KEY` -> tier agente: POST /eventos (RF 2.3, iteración 1). Key
  global todavía, no por-agente — eso queda para una iteración 2 aparte.
- `SCORING_ADMIN_KEY` -> tier admin/ops: POST /reset, DELETE /usuarios, resto
  de `PUT /config/*`. Superset de los otros dos tiers.

La auth se "enciende" sola cuando las env vars están seteadas. Si NINGUNA key
del tier correspondiente está configurada, `require_api_key`, `require_agent_key`
y `require_admin_key` pasan sin validar (dev local y `run_regression_test.py`
in-process quedan sin fricción). Ese fail-open es deliberado pero no silencioso:
`app.scoring.main` lo anuncia con un WARNING al arrancar.

`authenticate()` respalda `POST /auth/login`: tabla de usuarios hardcodeada
en memoria para que el dashboard obtenga una de estas dos keys sin que el
operador tenga que pegarla a mano.
"""
from __future__ import annotations

import hmac
import os

from fastapi import Header, HTTPException


def _configured(name: str) -> str | None:
    value = os.getenv(name)
    return value or None


def strict_auth_enabled() -> bool:
    return os.getenv("SCORING_STRICT_AUTH") == "1"


def keys_configuradas() -> list[str]:
    """Keys que habilitan el tier dashboard. Vacía = auth apagada por completo.
    Expuesta para que el arranque de la API pueda anunciar el fail-open sin
    duplicar la condición."""
    return [key for key in (_configured("SCORING_API_KEY"), _configured("SCORING_ADMIN_KEY")) if key]


def admin_key_configurada() -> bool:
    return _configured("SCORING_ADMIN_KEY") is not None


def agent_key_configurada() -> bool:
    return _configured("SCORING_AGENT_KEY") is not None


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Tier dashboard: acepta la key de dashboard o la de admin (superset)."""
    valid = keys_configuradas()
    if not valid:
        if strict_auth_enabled():
            raise HTTPException(
                status_code=503,
                detail=(
                    "Autenticacion estricta activa: definir SCORING_API_KEY "
                    "o SCORING_ADMIN_KEY"
                ),
            )
        return
    if x_api_key and any(hmac.compare_digest(x_api_key, key) for key in valid):
        return
    raise HTTPException(status_code=401, detail="API key inválida o ausente")


def require_agent_key(x_api_key: str | None = Header(default=None)) -> None:
    """Tier agente: acepta la key de agente o la de admin (superset), mismo
    criterio que `require_api_key` ya usa con la key de dashboard."""
    valid = [key for key in (_configured("SCORING_AGENT_KEY"), _configured("SCORING_ADMIN_KEY")) if key]
    if not valid:
        if strict_auth_enabled():
            raise HTTPException(
                status_code=503,
                detail=(
                    "Autenticacion estricta activa: definir SCORING_AGENT_KEY "
                    "o SCORING_ADMIN_KEY"
                ),
            )
        return
    if x_api_key and any(hmac.compare_digest(x_api_key, key) for key in valid):
        return
    raise HTTPException(status_code=401, detail="API key de agente inválida o ausente")


def require_admin_key(x_api_key: str | None = Header(default=None)) -> None:
    """Tier admin/ops: exige exactamente la key de administrador."""
    admin = _configured("SCORING_ADMIN_KEY")
    if admin is None:
        if strict_auth_enabled():
            raise HTTPException(
                status_code=503,
                detail="Autenticacion estricta activa: falta SCORING_ADMIN_KEY",
            )
        return
    if x_api_key and hmac.compare_digest(x_api_key, admin):
        return
    raise HTTPException(status_code=403, detail="Se requiere key de administrador")


def authenticate(username: str, password: str) -> tuple[str, str | None] | None:
    """Tabla de usuarios hardcodeada en memoria (2 filas) para POST /auth/login.
    Solo dev/demo del PFI: sin base de datos, sin hashing fuerte, sin alta/baja
    de usuarios. Producción necesitaría reemplazar esto por un store real.
    Devuelve (role, api_key) en éxito, o None si el usuario no existe o la
    password no matchea (mismo 401 para ambos casos, sin distinguir cuál)."""
    if username == "admin":
        if strict_auth_enabled() and (
            _configured("SCORING_ADMIN_KEY") is None
            or os.getenv("ADMIN_PASSWORD") in (None, "admin")
        ):
            return None
        if hmac.compare_digest(password, os.getenv("ADMIN_PASSWORD", "admin")):
            # api_key puede ser None si SCORING_ADMIN_KEY no está seteada: mismo
            # fail-open que require_admin_key arriba — el login "funciona" pero
            # deja a ese tier en el mismo modo degradado/abierto ya anunciado
            # por _avisar_modos_degradados() en main.py. No es un descuido.
            return "admin", _configured("SCORING_ADMIN_KEY")
        return None
    if username == "operador":
        if strict_auth_enabled() and (
            _configured("SCORING_API_KEY") is None
            or os.getenv("OPERADOR_PASSWORD") in (None, "operador")
        ):
            return None
        if hmac.compare_digest(password, os.getenv("OPERADOR_PASSWORD", "operador")):
            return "operador", _configured("SCORING_API_KEY")
        return None
    return None

"""Autenticación por API key de la API de scoring (Fase 7, tier agente RF 2.3).

Tres tiers vía header `X-API-Key`, sin acoplar a Supabase ni a `app.config`:

- `SCORING_API_KEY`  -> tier dashboard: lecturas + PUT /config/umbrales.
- Tier agente -> POST /eventos. Desde RF 2.3 Iteración 2 Prerequisito 3, ya
  no es una key global fija: cada agente tiene su propia key, provisionada
  vía `scripts/manage_agent_key.py` y resuelta en caliente contra Redis
  (`scoring:agent_key:{sha256_hex(key)}` -> JSON `{agent_id, enabled,
  created_at, label}`, nunca la key en claro). Revocación es explícita
  (`enabled=false`), sin TTL. Ver `require_agent_key` más abajo.
- `SCORING_ADMIN_KEY` -> tier admin/ops: POST /reset, DELETE /usuarios, resto
  de `PUT /config/*`. Superset de los otros dos tiers, y para el tier agente
  sigue siendo un bypass directo por env var — decisión explícita, no
  migrado a Redis junto con las agent keys individuales.

La auth se "enciende" sola cuando hay algo configurado. Si NINGUNA key del
tier correspondiente está configurada (dashboard: env vars vacías; agente:
sin `SCORING_ADMIN_KEY` y sin ninguna agent key provisionada en Redis),
`require_api_key`, `require_agent_key` y `require_admin_key` pasan sin
validar (dev local y `run_regression_test.py` in-process quedan sin
fricción). Ese fail-open es deliberado pero no silencioso: `app.scoring.main`
lo anuncia con un WARNING al arrancar.

`authenticate()` respalda `POST /auth/login`: tabla de usuarios hardcodeada
en memoria para que el dashboard obtenga una de estas dos keys sin que el
operador tenga que pegarla a mano. Sus passwords (`ADMIN_PASSWORD`,
`OPERADOR_PASSWORD`) son obligatorias: sin ellas, o con el valor de ejemplo
`admin`/`operador` o un placeholder conocido (`PASSWORDS_PLACEHOLDER`), ese
usuario no puede loguearse (con o sin STRICT_AUTH).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os

from fastapi import Header, HTTPException

from app.scoring.redis_state import AGENT_KEY_PREFIX, get_redis_client

logger = logging.getLogger(__name__)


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
    """¿Hay al menos una agent key provisionada en Redis? (RF 2.3 Iteracion 2
    Prerequisito 3 -- ya no lee SCORING_AGENT_KEY, esa env var no participa
    mas de la resolucion del lado API). SCAN con early-exit en el primer hit:
    volumen real de 2 hosts, costo despreciable. Expuesta para que el
    arranque de la API (`_avisar_modos_degradados`) anuncie el fail-open sin
    duplicar la condicion que usa `require_agent_key` mas abajo."""
    for _ in get_redis_client().scan_iter(match=f"scoring:{AGENT_KEY_PREFIX}*", count=10):
        return True
    return False


def _agent_key_lookup(raw_key: str) -> dict | None:
    """Resuelve una key de agente contra Redis: scoring:agent_key:{hash} ->
    {"agent_id", "enabled", "created_at", "label"}. La key en claro nunca se
    guarda, solo su hash -- ver scripts/manage_agent_key.py."""
    key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    raw = get_redis_client().get(f"scoring:{AGENT_KEY_PREFIX}{key_hash}")
    return json.loads(raw) if raw else None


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
    """Tier agente (RF 2.3 Iteracion 2 Prerequisito 3): ya no compara contra
    una key global fija -- resuelve hash(x_api_key) contra las entradas
    provisionadas en Redis (scoring:agent_key:{hash}). SCORING_ADMIN_KEY se
    conserva como bypass directo por env var (superset, sin pasar por Redis),
    igual que antes. Sin fallback a SCORING_AGENT_KEY: esa env var no se lee
    aca (volumen real de 2 hosts de prueba no justifica dos caminos de auth
    conviviendo -- decision explicita, no un descuido)."""
    admin = _configured("SCORING_ADMIN_KEY")
    if admin and x_api_key and hmac.compare_digest(x_api_key, admin):
        return
    if x_api_key:
        entry = _agent_key_lookup(x_api_key)
        if entry and entry.get("enabled"):
            return
    if admin is None and not agent_key_configurada():
        if strict_auth_enabled():
            raise HTTPException(
                status_code=503,
                detail=(
                    "Autenticacion estricta activa: aprovisionar al menos una "
                    "agent key (scripts/manage_agent_key.py) o definir "
                    "SCORING_ADMIN_KEY"
                ),
            )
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


# Placeholders conocidos: el de `.env.example` y el valor inicial de los
# parámetros SSM (`infra/secrets.tf`). Nunca son una password válida.
PASSWORDS_PLACEHOLDER = ("TU_PASSWORD_ACA", "PLACEHOLDER_CARGAR_MANUALMENTE")


def _password_configurada(var: str, valor_ejemplo: str) -> str | None:
    """Password del usuario desde la env var, o None (con log en el servidor, no
    en la respuesta HTTP) si falta, está vacía, es el valor de ejemplo o un
    placeholder conocido."""
    value = _configured(var)
    if value is None or value == valor_ejemplo or value in PASSWORDS_PLACEHOLDER:
        logger.warning(
            "Login rechazado: %s no está definida o es el valor de ejemplo. "
            "Definirla en .env con una password propia.", var,
        )
        return None
    return value


def authenticate(username: str, password: str) -> tuple[str, str | None] | None:
    """Tabla de usuarios hardcodeada en memoria (2 filas) para POST /auth/login.
    Solo dev/demo del PFI: sin base de datos, sin hashing fuerte, sin alta/baja
    de usuarios. Producción necesitaría reemplazar esto por un store real.
    Sin `ADMIN_PASSWORD`/`OPERADOR_PASSWORD` definidas (o con el valor de ejemplo)
    el usuario se rechaza siempre, también sin STRICT_AUTH (RNF-03/M6).
    Devuelve (role, api_key) en éxito, o None si el usuario no existe o la
    password no matchea (mismo 401 para ambos casos, sin distinguir cuál)."""
    if username == "admin":
        esperada = _password_configurada("ADMIN_PASSWORD", "admin")
        if esperada is None:
            return None
        if strict_auth_enabled() and _configured("SCORING_ADMIN_KEY") is None:
            return None
        if hmac.compare_digest(password, esperada):
            # api_key puede ser None si SCORING_ADMIN_KEY no está seteada: mismo
            # fail-open que require_admin_key arriba — el login "funciona" pero
            # deja a ese tier en el mismo modo degradado/abierto ya anunciado
            # por _avisar_modos_degradados() en main.py. No es un descuido.
            return "admin", _configured("SCORING_ADMIN_KEY")
        return None
    if username == "operador":
        esperada = _password_configurada("OPERADOR_PASSWORD", "operador")
        if esperada is None:
            return None
        if strict_auth_enabled() and _configured("SCORING_API_KEY") is None:
            return None
        if hmac.compare_digest(password, esperada):
            return "operador", _configured("SCORING_API_KEY")
        return None
    return None

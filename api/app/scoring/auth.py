"""Autenticación por API key de la API de scoring (Fase 7, tier agente RF 2.3).

Tres tiers vía header `X-API-Key`, sin acoplar a Supabase ni a `app.config`:

- `SCORING_API_KEY`  -> tier dashboard: lecturas + PUT /config/umbrales.
- Tier agente -> POST /eventos. Desde RF 2.3 Iteración 2 Prerequisito 3, ya
  no es una key global fija: cada agente tiene su propia key, provisionada
  vía `scripts/manage_agent_key.py` y resuelta en caliente contra Redis
  (`scoring:agent_key:{sha256_hex(key)}` -> JSON `{agent_id, uids, enabled,
  created_at, label}`, nunca la key en claro). Revocación es explícita
  (`enabled=false`), sin TTL. Ver `require_agent_key` más abajo. La key queda
  atada a su `agent_id` y a sus `uids`: `autorizar_agente` rechaza con 403 un
  evento o una confirmación a nombre de otro (C2 §2).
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
en memoria. Sus passwords (`ADMIN_PASSWORD`, `OPERADOR_PASSWORD`) son
obligatorias: sin ellas, o con el valor de ejemplo `admin`/`operador` o un
placeholder conocido (`PASSWORDS_PLACEHOLDER`), ese usuario no puede
loguearse (con o sin STRICT_AUTH).

Sesion del dashboard: el login ya NO devuelve `SCORING_ADMIN_KEY`/`SCORING_API_KEY`, sino un
token opaco (`crear_sesion`) que vive en Redis como
`scoring:session:{sha256_hex(token)}` -> `{role, expira_epoch}`, vence a las
`SESION_TTL_SECONDS` y se borra con `POST /auth/logout`. `require_api_key`
acepta la key fija o un token de cualquier rol; `require_admin_key`, la key
fija o un token de rol `admin` (operador -> 403). Las keys fijas siguen
sirviendo para los scripts; ningun navegador las vuelve a ver.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import time

from fastapi import Header, HTTPException

from app.scoring.redis_state import AGENT_KEY_PREFIX, LOGIN_FAIL_KEY_PREFIX, SESSION_KEY_PREFIX, get_redis_client

logger = logging.getLogger(__name__)


def _eq(a: str, b: str) -> bool:
    """Comparación en tiempo constante. `compare_digest` sobre `str` levanta TypeError
    con no-ASCII (header o password) y devolvía 500; en bytes compara cualquier texto."""
    return hmac.compare_digest(a.encode(), b.encode())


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
    for _ in get_redis_client().scan_iter(match=f"scoring:{AGENT_KEY_PREFIX}*", count=1000):
        return True
    return False


def _agent_key_lookup(raw_key: str) -> dict | None:
    """Resuelve una key de agente contra Redis: scoring:agent_key:{hash} ->
    {"agent_id", "uids", "enabled", "created_at", "label"}. La key en claro
    nunca se guarda, solo su hash -- ver scripts/manage_agent_key.py."""
    key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
    raw = get_redis_client().get(f"scoring:{AGENT_KEY_PREFIX}{key_hash}")
    return json.loads(raw) if raw else None


SESION_TTL_SECONDS = 8 * 3600


def _session_key(token: str) -> str:
    return f"scoring:{SESSION_KEY_PREFIX}{hashlib.sha256(token.encode('utf-8')).hexdigest()}"


def crear_sesion(role: str) -> str:
    """Token opaco de sesion del dashboard. En Redis solo queda su hash.
    Epoch-en-valor (mismo patron que dedup_service): `_InMemoryRedis` no
    soporta expire."""
    # limitacion conocida: sin TTL nativo, un token que nunca se vuelve a usar ni se
    # cierra queda en Redis (unos bytes por login); pasar a SET ex= si molesta.
    token = secrets.token_urlsafe(32)
    get_redis_client().set(
        _session_key(token),
        json.dumps({"role": role, "expira_epoch": time.time() + SESION_TTL_SECONDS}),
    )
    return token


def _rol_de_sesion(token: str) -> str | None:
    """Rol de un token vigente, o None (inexistente o vencido; el vencido se
    borra al leerlo)."""
    key = _session_key(token)
    raw = get_redis_client().get(key)
    if not raw:
        return None
    data = json.loads(raw)
    if time.time() >= data["expira_epoch"]:
        get_redis_client().delete(key)
        return None
    return data["role"]


def cerrar_sesion(token: str) -> None:
    get_redis_client().delete(_session_key(token))


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Tier dashboard: acepta la key de dashboard, la de admin (superset) o un
    token de sesion vigente de cualquier rol."""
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
    if x_api_key and any(_eq(x_api_key, key) for key in valid):
        return
    if x_api_key and _rol_de_sesion(x_api_key) in ("admin", "operador"):
        return
    raise HTTPException(status_code=401, detail="API key inválida o ausente")


def require_agent_key(x_api_key: str | None = Header(default=None)) -> dict | None:
    """Tier agente (RF 2.3 Iteracion 2 Prerequisito 3): ya no compara contra
    una key global fija -- resuelve hash(x_api_key) contra las entradas
    provisionadas en Redis (scoring:agent_key:{hash}). SCORING_ADMIN_KEY se
    conserva como bypass directo por env var (superset, sin pasar por Redis),
    igual que antes. Sin fallback a SCORING_AGENT_KEY: esa env var no se lee
    aca (volumen real de 2 hosts de prueba no justifica dos caminos de auth
    conviviendo -- decision explicita, no un descuido).

    Devuelve la entrada de la key, para que el endpoint la contraste con el
    evento (`autorizar_agente`), o None si paso por la admin key o por el
    fail-open (sin restriccion de agent_id/uid)."""
    admin = _configured("SCORING_ADMIN_KEY")
    if admin and x_api_key and _eq(x_api_key, admin):
        # E75 C2: en modo estricto (EC2) la admin key saltearia autorizar_agente
        # y permitiria actuar por cualquier uid; local la siguen usando los scripts.
        if strict_auth_enabled():
            raise HTTPException(
                status_code=403,
                detail="Modo estricto: los endpoints del agente no aceptan la clave de administración",
            )
        return None
    if x_api_key:
        entry = _agent_key_lookup(x_api_key)
        if entry and entry.get("enabled"):
            return entry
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
        return None
    raise HTTPException(status_code=401, detail="API key de agente inválida o ausente")


_NO_APLICA = object()


def autorizar_agente(entrada: dict | None, uid: str, agent_id=_NO_APLICA) -> None:
    """Validacion cruzada key <-> agent_id/uid (C2 §2). `entrada` es lo que
    devolvio `require_agent_key`: None (admin o fail-open) no se restringe.
    `agent_id` se compara solo si se pasa (POST /eventos lo trae en `params`;
    confirmar-accion no). 403 y no 401: la key es valida, pero no para este
    agente o usuario. Keys viejas sin `uids` se rechazan, no se aceptan en
    silencio."""
    if entrada is None:
        return
    key_agent_id = entrada.get("agent_id")
    uids = entrada.get("uids")
    if not isinstance(uids, list):
        logger.warning("Agent key sin uids rechazada: agent_id=%r uid=%r", key_agent_id, uid)
        raise HTTPException(
            status_code=403,
            detail=(
                "Agent key dada de alta sin uids: volver a dar de alta con "
                "manage_agent_key.py alta <agent_id> --uid <uid>"
            ),
        )
    if agent_id is not _NO_APLICA and agent_id != key_agent_id:
        logger.warning(
            "agent_id ajeno rechazado: key=%r evento=%r uid=%r", key_agent_id, agent_id, uid
        )
        raise HTTPException(status_code=403, detail="agent_id del evento no corresponde a la key")
    if uid not in uids:
        logger.warning("uid ajeno rechazado: agent_id=%r uid=%r", key_agent_id, uid)
        raise HTTPException(status_code=403, detail="uid no autorizado para esta key de agente")


def require_admin_key(x_api_key: str | None = Header(default=None)) -> None:
    """Tier admin/ops: la key de administrador o un token de sesion de rol
    `admin` (el de operador da 403, igual que cualquier otra key)."""
    admin = _configured("SCORING_ADMIN_KEY")
    if admin is None:
        if strict_auth_enabled():
            raise HTTPException(
                status_code=503,
                detail="Autenticacion estricta activa: falta SCORING_ADMIN_KEY",
            )
        return
    if x_api_key and _eq(x_api_key, admin):
        return
    if x_api_key and _rol_de_sesion(x_api_key) == "admin":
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


# Limite de intentos de login (fuerza bruta contra la API publica): tras LOGIN_MAX_FALLOS fallos seguidos de un
# usuario existente, se rechaza sin comparar la password hasta LOGIN_BLOQUEO_SEG despues del primer fallo.
LOGIN_MAX_FALLOS = 10
LOGIN_BLOQUEO_SEG = 900
USUARIOS_LOGIN = ("admin", "operador")


def _login_fail_key(username: str) -> str:
    return f"scoring:{LOGIN_FAIL_KEY_PREFIX}{username}"


def login_bloqueado(username: str) -> bool:
    raw = get_redis_client().get(_login_fail_key(username)) if username in USUARIOS_LOGIN else None
    if not raw:
        return False
    data = json.loads(raw)
    return data["n"] >= LOGIN_MAX_FALLOS and time.time() < data["hasta"]


def registrar_fallo_login(username: str) -> None:
    """Epoch-en-valor (mismo patron que las sesiones): el Redis falso no expira. Solo usuarios existentes, para
    que nombres inventados no llenen Redis."""
    if username not in USUARIOS_LOGIN:
        return
    raw = get_redis_client().get(_login_fail_key(username))
    data = json.loads(raw) if raw else None
    if data is None or time.time() >= data["hasta"]:
        data = {"n": 0, "hasta": time.time() + LOGIN_BLOQUEO_SEG}
    data["n"] += 1
    get_redis_client().set(_login_fail_key(username), json.dumps(data), ex=LOGIN_BLOQUEO_SEG)


def limpiar_fallos_login(username: str) -> None:
    get_redis_client().delete(_login_fail_key(username))


def authenticate(username: str, password: str) -> str | None:
    """Tabla de usuarios hardcodeada en memoria (2 filas) para POST /auth/login.
    Solo dev/demo del PFI: sin base de datos, sin hashing fuerte, sin alta/baja
    de usuarios. Producción necesitaría reemplazar esto por un store real.
    Sin `ADMIN_PASSWORD`/`OPERADOR_PASSWORD` definidas (o con el valor de ejemplo)
    el usuario se rechaza siempre, también sin STRICT_AUTH (RNF-03/M6).
    Devuelve el rol en éxito (el token lo genera `crear_sesion`), o None si el
    usuario no existe o la password no matchea (mismo 401 para ambos casos,
    sin distinguir cuál)."""
    if username == "admin":
        esperada = _password_configurada("ADMIN_PASSWORD", "admin")
        if esperada is None:
            return None
        if strict_auth_enabled() and _configured("SCORING_ADMIN_KEY") is None:
            return None
        if _eq(password, esperada):
            # Sin SCORING_ADMIN_KEY el tier admin queda en fail-open (ya
            # anunciado por _avisar_modos_degradados() en main.py): el token
            # se emite igual y no cambia nada. No es un descuido.
            return "admin"
        return None
    if username == "operador":
        esperada = _password_configurada("OPERADOR_PASSWORD", "operador")
        if esperada is None:
            return None
        if strict_auth_enabled() and _configured("SCORING_API_KEY") is None:
            return None
        if _eq(password, esperada):
            return "operador"
        return None
    return None

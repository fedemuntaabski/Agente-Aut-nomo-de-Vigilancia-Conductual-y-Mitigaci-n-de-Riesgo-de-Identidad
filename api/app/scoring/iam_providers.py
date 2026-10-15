"""Patron adaptador para IAM (HU-16, ver CLAUDE.md secc. "Mock IAM" / "Extender
IAMProvider"). Cada `IAMProvider` hace SOLO la llamada cruda al sistema externo
y devuelve `(role, department)` o levanta -- nunca cachea, nunca se traga una
excepcion. Cache Redis + fail-safe (nunca levanta, nunca bloquea POST /eventos)
viven en `iam_service.py`, que envuelve a cualquier provider de este modulo.

Seleccion de provider via `IAM_PROVIDER`: "mock" | "keycloak" |
"keycloak:NOMBRE" | "none", o una LISTA separada por comas (cadena, ej.
`keycloak,keycloak:socio`): ver `ChainIAMProvider`. "keycloak:NOMBRE" lee
`KEYCLOAK_<NOMBRE>_BASE_URL/REALM/CLIENT_ID/CLIENT_SECRET` (otro realm u otra
instancia). Default "none" (sin definir o vacia) desde la auditoria v7: el IAM
todavia no esta integrado, y con "mock" sin el servicio arriba cada evento
pagaba el timeout. Con "none" iam_service.py devuelve (None, None) sin llamar
a ningun provider (no hay clase para "none"). El provider se instancia una
sola vez con un singleton liviano (mismo criterio que
`redis_state.get_redis_client()`: global lazy, sin lifespan wiring -- no la
complejidad de `artifacts.py`). Cambiar `IAM_PROVIDER` en caliente requiere
reiniciar el proceso, mismo limite que `SCORING_FAKE_REDIS`/`get_redis_client`.

Entra ID (Azure AD) esta implementado como `EntraIAMProvider` (`entra` /
`entra:NOMBRE`, lee `ENTRA_<NOMBRE>_TENANT/CLIENT_ID/CLIENT_SECRET`): client-
credentials app-only contra login.microsoftonline.com y role/department como
campos nativos de Microsoft Graph (`jobTitle`, `department`). **NO validado en
vivo** (sin tenant): solo tests con `requests` mockeado.

Sumar un proveedor = una clase con `resolve`/`aplicar_riesgo` + una linea en
`PROVEEDORES` (tipo -> factory desde el item guardado) + el tipo en
`config_store.IAM_TIPOS` y su validacion en `_validate_iam`.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from typing import NamedTuple, Protocol
from urllib.parse import quote

import requests

from app.scoring.redis_state import IAM_KEYCLOAK_TOKEN_KEY_PREFIX, get_redis_client

logger = logging.getLogger("app.scoring.iam_providers")


class IAMProvider(Protocol):
    def resolve(self, uid: str) -> tuple[str | None, str | None]:
        """Devuelve (role, department) o levanta. El fail-safe (nunca
        propagar, devolver (None, None) ante cualquier falla) vive en el
        wrapper de iam_service.py, no aca."""
        ...

    def aplicar_riesgo(self, uid: str, nivel: str, revocar_sesiones: bool) -> bool:
        """Devuelve el nivel de riesgo al IAM (UEBA -> IAM). True si quedo
        escrito, False si el IAM no conoce al uid. Levanta ante falla; el
        fail-safe vive en iam_service.sincronizar_riesgo_iam."""
        ...


# --- Mock provider: mismo contrato HTTP de iam_mock/ desde el diagnostico
# original (Eje 3 (b)), sin cambios de comportamiento tras el refactor a
# adaptador.

# 127.0.0.1, no "localhost": en Windows, resolver "localhost" contra un
# proceso local cuesta ~1-2s (intenta IPv6 antes de caer a IPv4) -- ver
# docs/general/ensayo_latencia_componentes_pipeline_20260909.md y CLAUDE.md.
IAM_MOCK_URL = os.getenv("IAM_MOCK_URL", "http://127.0.0.1:8002")
# Corto porque vive en el camino de scoring en caliente (no en notificaciones,
# donde SMTP_TIMEOUT_SEC/GEMINI_TIMEOUT_SEC pueden ser mas generosos) -- pero
# sigue siendo un mock local, no un tercero real.
IAM_TIMEOUT_SEC = 1.0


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

    def aplicar_riesgo(self, uid: str, nivel: str, revocar_sesiones: bool) -> bool:
        # El mock es solo lectura: no hay usuario ni sesiones que tocar.
        logger.info("iam_providers: mock IAM ignora aplicar_riesgo uid=%r nivel=%r", uid, nivel)
        return False


# --- Keycloak provider: proveedor real, no mock. Auth via client-credentials
# grant contra un client confidencial, consulta a la Admin REST API. Ver
# docs/general/setup_keycloak_local_iam.md para levantar un Keycloak
# standalone local (sin Docker) desde cero.

# 127.0.0.1, no "localhost": mismo motivo que IAM_MOCK_URL arriba (Windows,
# ver docs/general/ensayo_latencia_componentes_pipeline_20260909.md).
KEYCLOAK_BASE_URL = os.getenv("KEYCLOAK_BASE_URL", "http://127.0.0.1:8080")
KEYCLOAK_REALM = os.getenv("KEYCLOAK_REALM", "")
KEYCLOAK_CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID", "")
KEYCLOAK_CLIENT_SECRET = os.getenv("KEYCLOAK_CLIENT_SECRET", "")
# Mismo criterio de transparencia que IAM_TIMEOUT_SEC -- sin evidencia
# empirica propia, punto de partida razonado.
KEYCLOAK_TIMEOUT_SEC = 1.0
# Margen para renovar el token ANTES de que venza realmente -- evita arrancar
# una llamada a la Admin API con un token que expira en el viaje de red.
# Sin evidencia empirica propia, mismo criterio de transparencia de arriba.
KEYCLOAK_TOKEN_REFRESH_MARGIN_SEC = 30
# Atributo del usuario donde la API deja el nivel de riesgo (UEBA -> IAM).
ATRIBUTO_RIESGO = "ueba_risk_level"


class _KcCfg(NamedTuple):
    base_url: str
    realm: str
    client_id: str
    client_secret: str


def _cfg_default() -> _KcCfg:
    return _KcCfg(KEYCLOAK_BASE_URL, KEYCLOAK_REALM, KEYCLOAK_CLIENT_ID, KEYCLOAK_CLIENT_SECRET)


def _keycloak_token_cache_key(cfg: _KcCfg | None = None) -> str:
    # La key incluye base_url+realm: la API local y la de AWS comparten Redis y
    # un token emitido por un Keycloak no sirve contra otro (401).
    cfg = cfg or _cfg_default()
    destino = hashlib.sha256(f"{cfg.base_url}|{cfg.realm}".encode()).hexdigest()[:8]
    return f"scoring:{IAM_KEYCLOAK_TOKEN_KEY_PREFIX}{cfg.client_id}:{destino}"


def _get_cached_token(cfg: _KcCfg | None = None) -> str | None:
    raw = get_redis_client().get(_keycloak_token_cache_key(cfg))
    if raw is None:
        return None
    data = json.loads(raw)
    if time.time() >= data["expires_at"]:
        return None
    return data["access_token"]


def _store_cached_token(access_token: str, expires_in: float, cfg: _KcCfg | None = None) -> None:
    expires_at = time.time() + max(expires_in - KEYCLOAK_TOKEN_REFRESH_MARGIN_SEC, 0)
    payload = json.dumps({"expires_at": expires_at, "access_token": access_token})
    get_redis_client().set(_keycloak_token_cache_key(cfg), payload)


def _fetch_service_token(cfg: _KcCfg | None = None) -> tuple[str, float]:
    cfg = cfg or _cfg_default()
    resp = requests.post(
        f"{cfg.base_url}/realms/{cfg.realm}/protocol/openid-connect/token",
        data={
            "grant_type": "client_credentials",
            "client_id": cfg.client_id,
            "client_secret": cfg.client_secret,
        },
        timeout=KEYCLOAK_TIMEOUT_SEC,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["access_token"], float(data["expires_in"])


def _get_service_token(cfg: _KcCfg | None = None) -> str:
    """Cache del token de servicio, SEPARADO del cache de rol/departamento
    de iam_service.py -- TTL derivado del expires_in real del token, no un
    TTL fijo arbitrario. Vive aca (no en iam_service.py) porque es
    especifico de auth de este provider."""
    cached = _get_cached_token(cfg)
    if cached is not None:
        return cached
    access_token, expires_in = _fetch_service_token(cfg)
    _store_cached_token(access_token, expires_in, cfg)
    return access_token


class KeycloakIAMProvider:
    """role/department vienen de ATRIBUTOS CUSTOM del usuario en Keycloak
    (`attributes.role` / `attributes.department`), NO del concepto nativo
    "roles" de Keycloak (realm roles / client roles) -- son conceptos de
    autorizacion distintos de cargo/puesto, no confundir. Ver
    docs/general/setup_keycloak_local_iam.md para como se cargan en un
    realm local de prueba. Una instancia por realm/servidor: sin argumentos
    usa las KEYCLOAK_* del entorno."""

    def __init__(self, cfg: _KcCfg | None = None):
        self.cfg = cfg or _cfg_default()

    def _buscar_usuario(self, uid: str, token: str) -> dict | None:
        resp = requests.get(
            f"{self.cfg.base_url}/admin/realms/{self.cfg.realm}/users",
            params={"username": uid, "exact": "true"},
            headers={"Authorization": f"Bearer {token}"},
            timeout=KEYCLOAK_TIMEOUT_SEC,
        )
        resp.raise_for_status()
        users = resp.json()
        return users[0] if users else None

    def resolve(self, uid: str) -> tuple[str | None, str | None]:
        user = self._buscar_usuario(uid, _get_service_token(self.cfg))
        if user is None:
            return None, None

        # Keycloak admin API devuelve cada atributo custom como LISTA
        # (multivalor), aunque el realm este configurado single-value --
        # desenvolver. role/department se leen independientemente: un
        # usuario con solo uno de los dos atributos devuelve ese valor y
        # None en el otro (a diferencia del mock, que es todo-o-nada).
        attributes = user.get("attributes") or {}
        role = (attributes.get("role") or [None])[0]
        department = (attributes.get("department") or [None])[0]
        return role, department

    def aplicar_riesgo(self, uid: str, nivel: str, revocar_sesiones: bool) -> bool:
        """UEBA -> IAM: escribe el nivel en el atributo `ueba_risk_level`
        (lo lee el flujo de login del realm para exigir OTP, ver
        iam_keycloak/README.md) y, si `revocar_sesiones`, cierra todas las
        sesiones del usuario. uid sin usuario en el realm: no-op, False."""
        token = _get_service_token(self.cfg)
        user = self._buscar_usuario(uid, token)
        if user is None:
            logger.info("iam_providers: uid=%r sin usuario en Keycloak, no se aplica riesgo", uid)
            return False
        base = f"{self.cfg.base_url}/admin/realms/{self.cfg.realm}/users/{user['id']}"
        headers = {"Authorization": f"Bearer {token}"}
        # El PUT reemplaza la representacion (atributos incluidos): mandar el
        # usuario completo con el atributo agregado, para no borrar
        # role/department ni email/nombre (user profile de Keycloak 24+).
        attributes = dict(user.get("attributes") or {})
        attributes[ATRIBUTO_RIESGO] = [nivel]
        resp = requests.put(
            base, json={**user, "attributes": attributes}, headers=headers, timeout=KEYCLOAK_TIMEOUT_SEC
        )
        resp.raise_for_status()
        if revocar_sesiones:
            resp = requests.post(f"{base}/logout", headers=headers, timeout=KEYCLOAK_TIMEOUT_SEC)
            resp.raise_for_status()
        return True


# --- Entra ID (Azure AD) via Microsoft Graph. NO validado en vivo (sin tenant):
# la escritura del riesgo en extensionAttribute1 y los permisos de aplicacion
# (User.Read.All, User.ReadWrite.All, User.RevokeSessions.All) hay que
# confirmarlos con un tenant real.

GRAPH_BASE_URL = "https://graph.microsoft.com/v1.0"
ENTRA_LOGIN_URL = "https://login.microsoftonline.com"
ENTRA_TIMEOUT_SEC = 1.0
# Atributo de Entra donde la API deja el nivel (equivalente a ueba_risk_level).
ENTRA_ATRIBUTO_RIESGO = "extensionAttribute1"


class _EntraCfg(NamedTuple):
    tenant: str
    client_id: str
    client_secret: str


def _entra_token_cache_key(cfg: _EntraCfg) -> str:
    # Prefijo ya excluido de list_uids() (redis_state), mismo que el token Keycloak.
    return f"scoring:{IAM_KEYCLOAK_TOKEN_KEY_PREFIX}entra:{cfg.tenant}:{cfg.client_id}"


def _fetch_entra_token(cfg: _EntraCfg) -> tuple[str, float]:
    resp = requests.post(
        f"{ENTRA_LOGIN_URL}/{cfg.tenant}/oauth2/v2.0/token",
        data={
            "grant_type": "client_credentials",
            "client_id": cfg.client_id,
            "client_secret": cfg.client_secret,
            "scope": "https://graph.microsoft.com/.default",
        },
        timeout=ENTRA_TIMEOUT_SEC,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["access_token"], float(data["expires_in"])


def _get_entra_token(cfg: _EntraCfg) -> str:
    key = _entra_token_cache_key(cfg)
    raw = get_redis_client().get(key)
    if raw is not None:
        data = json.loads(raw)
        if time.time() < data["expires_at"]:
            return data["access_token"]
    access_token, expires_in = _fetch_entra_token(cfg)
    expires_at = time.time() + max(expires_in - KEYCLOAK_TOKEN_REFRESH_MARGIN_SEC, 0)
    get_redis_client().set(key, json.dumps({"expires_at": expires_at, "access_token": access_token}))
    return access_token


class EntraIAMProvider:
    """`uid` se busca como userPrincipalName/id en Graph. role/department son
    campos nativos (`jobTitle`, `department`): sin listas que desenvolver."""

    def __init__(self, cfg: _EntraCfg):
        self.cfg = cfg

    def _usuario(self, uid: str, token: str) -> dict | None:
        resp = requests.get(
            f"{GRAPH_BASE_URL}/users/{quote(uid, safe='@')}",
            params={"$select": "id,jobTitle,department"},
            headers={"Authorization": f"Bearer {token}"},
            timeout=ENTRA_TIMEOUT_SEC,
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()

    def resolve(self, uid: str) -> tuple[str | None, str | None]:
        user = self._usuario(uid, _get_entra_token(self.cfg))
        if user is None:
            return None, None
        return user.get("jobTitle"), user.get("department")

    def aplicar_riesgo(self, uid: str, nivel: str, revocar_sesiones: bool) -> bool:
        token = _get_entra_token(self.cfg)
        user = self._usuario(uid, token)
        if user is None:
            logger.info("iam_providers: uid=%r sin usuario en Entra, no se aplica riesgo", uid)
            return False
        headers = {"Authorization": f"Bearer {token}"}
        base = f"{GRAPH_BASE_URL}/users/{user['id']}"
        resp = requests.patch(
            base,
            json={"onPremisesExtensionAttributes": {ENTRA_ATRIBUTO_RIESGO: nivel}},
            headers=headers,
            timeout=ENTRA_TIMEOUT_SEC,
        )
        resp.raise_for_status()
        if revocar_sesiones:
            resp = requests.post(f"{base}/revokeSignInSessions", headers=headers, timeout=ENTRA_TIMEOUT_SEC)
            resp.raise_for_status()
        return True


# --- Cadena de providers (varios IAM a la vez) ---

class ChainIAMProvider:
    """Varios IAM en orden de precedencia: el primero que conoce al uid gana
    (un uid presente en dos IAM toma el primero). Una falla de un eslabon pasa
    al siguiente; si ninguno resolvio y alguno fallo, levanta (para que
    iam_service use su cache corto de fallas, no el de exito).
    ponytail: sin afinidad uid->provider; un uid del 2do IAM prueba el 1ro
    antes (resolve va cacheado 30 min, aplicar_riesgo solo en cambio de nivel).
    Agregar el cache de afinidad si hay muchos IAM o uids."""

    def __init__(self, providers: list[IAMProvider]):
        self.providers = providers

    def resolve(self, uid: str) -> tuple[str | None, str | None]:
        error: Exception | None = None
        for p in self.providers:
            try:
                res = p.resolve(uid)
            except Exception as exc:
                logger.warning("iam_providers: %s fallo en resolve uid=%r: %s", type(p).__name__, uid, exc)
                error = exc
                continue
            if res != (None, None):
                return res
        if error is not None:
            raise error
        return None, None

    def aplicar_riesgo(self, uid: str, nivel: str, revocar_sesiones: bool) -> bool:
        error: Exception | None = None
        for p in self.providers:
            try:
                if p.aplicar_riesgo(uid, nivel, revocar_sesiones):
                    return True
            except Exception as exc:
                logger.warning("iam_providers: %s fallo en aplicar_riesgo uid=%r: %s", type(p).__name__, uid, exc)
                error = exc
        if error is not None:
            raise error
        return False


def _build_provider(spec: str) -> IAMProvider:
    nombre, _, sufijo = spec.strip().partition(":")
    if nombre == "mock" and not sufijo:
        return MockIAMProvider()
    if nombre == "keycloak":
        if not sufijo:
            return KeycloakIAMProvider()
        pre = f"KEYCLOAK_{sufijo.upper()}_"
        return KeycloakIAMProvider(_KcCfg(
            os.getenv(pre + "BASE_URL", KEYCLOAK_BASE_URL),
            os.getenv(pre + "REALM", ""),
            os.getenv(pre + "CLIENT_ID", ""),
            os.getenv(pre + "CLIENT_SECRET", ""),
        ))
    if nombre == "entra" and sufijo:
        pre = f"ENTRA_{sufijo.upper()}_"
        return EntraIAMProvider(_EntraCfg(
            os.getenv(pre + "TENANT", ""), os.getenv(pre + "CLIENT_ID", ""), os.getenv(pre + "CLIENT_SECRET", ""),
        ))
    raise ValueError(f"IAM_PROVIDER desconocido: {spec!r}")


def proveedores_entorno() -> list[dict]:
    """Los proveedores que `IAM_PROVIDER` del entorno activa, con la forma de
    los items del dashboard (sin secretos: solo el nombre de la variable).
    Es lo que el panel muestra como 'ya desplegado' cuando no hay config
    guardada (la EC2 arranca con IAM_PROVIDER=keycloak)."""
    items = []
    for spec in (x.strip() for x in IAM_PROVIDER.split(",") if x.strip()):
        tipo, _, suf = spec.partition(":")
        if tipo not in PROVEEDORES:  # "none"
            continue
        base = {"nombre": suf.lower() or tipo, "tipo": tipo, "base_url": "", "realm": "", "client_id": "",
                "secret_env": "", "tenant": ""}
        if tipo == "keycloak":
            pre = f"KEYCLOAK_{suf.upper()}_" if suf else "KEYCLOAK_"
            base.update(base_url=os.getenv(pre + "BASE_URL", KEYCLOAK_BASE_URL), realm=os.getenv(pre + "REALM", ""),
                        client_id=os.getenv(pre + "CLIENT_ID", ""), secret_env=pre + "CLIENT_SECRET")
        elif tipo == "entra":
            pre = f"ENTRA_{suf.upper()}_"
            base.update(tenant=os.getenv(pre + "TENANT", ""), client_id=os.getenv(pre + "CLIENT_ID", ""),
                        secret_env=pre + "CLIENT_SECRET")
        items.append(base)
    return items


# --- Seleccion de provider ---

IAM_PROVIDER = os.getenv("IAM_PROVIDER") or "none"

_iam_provider: IAMProvider | None = None
_config_redis: list[dict] | None = None


def _config_redis_items() -> list[dict]:
    """Proveedores guardados desde el dashboard (config_store.get_iam_config).
    Se lee una vez por proceso y se invalida con reset_provider() (PUT): sin
    una lectura a Redis por evento. ponytail: otro proceso API contra el mismo
    Redis no se entera hasta reiniciar; agregar un TTL si hace falta."""
    global _config_redis
    if _config_redis is None:
        try:
            from app.scoring.config_store import get_iam_config  # lazy: config_store arrastra artifacts

            _config_redis = get_iam_config()
        except Exception:
            logger.exception("iam_providers: no se pudo leer la config de IAM de Redis; se usa el entorno")
            _config_redis = []
    return _config_redis


def reset_provider() -> None:
    """Hot-reload: el proximo get_iam_provider() reconstruye la cadena."""
    global _iam_provider, _config_redis
    _iam_provider = None
    _config_redis = None


def iam_habilitado() -> bool:
    return IAM_PROVIDER != "none" or bool(_config_redis_items())


# Registro de tipos: tipo -> factory desde el item guardado. Sumar un proveedor
# nuevo es una clase + una linea aca (+ IAM_TIPOS/_validate_iam en config_store).
PROVEEDORES = {
    "mock": lambda i: MockIAMProvider(),
    "keycloak": lambda i: KeycloakIAMProvider(_KcCfg(
        i["base_url"], i["realm"], i["client_id"], os.getenv(i["secret_env"], ""),
    )),
    "entra": lambda i: EntraIAMProvider(_EntraCfg(
        i["tenant"], i["client_id"], os.getenv(i["secret_env"], ""),
    )),
}


def _from_item(item: dict) -> IAMProvider:
    return PROVEEDORES[item["tipo"]](item)


def get_iam_provider() -> IAMProvider:
    global _iam_provider
    if _iam_provider is None:
        items = _config_redis_items()
        if items:
            provs = [_from_item(i) for i in items]
        else:
            specs = [x for x in IAM_PROVIDER.split(",") if x.strip()]
            provs = [_build_provider(x) for x in specs]
        if not provs:
            raise ValueError(f"IAM_PROVIDER desconocido: {IAM_PROVIDER!r}")
        _iam_provider = provs[0] if len(provs) == 1 else ChainIAMProvider(provs)
    return _iam_provider


def probar_proveedores() -> list[dict]:
    """Prueba de conexion de cada proveedor activo, sin tocar el cache de
    tokens: Keycloak pide un token de servicio nuevo; el mock hace un GET."""
    prov = get_iam_provider()
    resultados = []
    for p in (prov.providers if isinstance(prov, ChainIAMProvider) else [prov]):
        if isinstance(p, KeycloakIAMProvider):
            etiqueta = f"keycloak:{p.cfg.realm} @ {p.cfg.base_url}"
            sondeo = lambda p=p: _fetch_service_token(p.cfg)  # noqa: E731
        elif isinstance(p, EntraIAMProvider):
            etiqueta = f"entra:{p.cfg.tenant}"
            sondeo = lambda p=p: _fetch_entra_token(p.cfg)  # noqa: E731
        else:
            etiqueta = f"{type(p).__name__} @ {IAM_MOCK_URL}"
            sondeo = lambda: requests.get(f"{IAM_MOCK_URL}/Users/_probe", timeout=IAM_TIMEOUT_SEC)  # noqa: E731
        t0 = time.monotonic()
        try:
            sondeo()
            ok, error = True, None
        except Exception as exc:
            ok, error = False, str(exc)[:200]
        resultados.append({"proveedor": etiqueta, "ok": ok, "ms": round((time.monotonic() - t0) * 1000), "error": error})
    return resultados

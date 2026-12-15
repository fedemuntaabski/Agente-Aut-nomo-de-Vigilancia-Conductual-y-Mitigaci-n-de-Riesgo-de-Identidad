"""Configuración editable en caliente, persistida en Redis.

Umbrales de `nivel_sugerido` (PUT /config/umbrales): `w_iso`,
`vida_media_dias` y la regla de piso quedan fijos (no fueron pedidos como
configurables) y se leen siempre de `config_score_hibrido.json` a través de
`artifacts.config`. Los rangos de `umbrales` y el mapeo nivel->accion_id
(PUT /config/acciones) se pueden sobreescribir, con fallback a sus defaults
de módulo.

Periodicidad de reentrenamiento (PUT /config/reentrenamiento): `periodo_dias`,
`ventana_horaria` (RF-18) y `reentrenamiento_automatico` (RF-20) viven en la
misma key. Desde RF-20 los tres SÍ tienen efecto real: el loop periódico de
`app.scoring.reentrenamiento_scheduler` (arrancado desde el `lifespan` de
`main.py`) los lee en cada chequeo. `reentrenamiento_automatico=False`
(default) preserva el comportamiento históricamente manual (notebooks
`scripts/Fase1_analisis.ipynb` a `Fase6_score_hibrido.ipynb`, corridos a
mano). `reentrenamiento_automatico=True` hace que la propia API dispare el
pipeline completo (`export_clue_combinado.py` + nbconvert Fase1-6) como
subprocess separado cuando `periodo_dias` venció y la hora actual cae
dentro de `ventana_horaria` — la recarga de los modelos en el proceso vivo
de la API ocurre via RF-21 (implementado, condicionada a promocion). Su default vive acá y no en
`config_score_hibrido.json` porque ese JSON no tiene la clave.

Emails de notificacion (PUT /config/notificaciones): lista de destinos de
accion_id='notificar_admin'. Sin default de negocio (a diferencia de
umbrales/acciones/reentrenamiento) — lista vacia si nunca se configuro. El
envio real vive en `app.scoring.notifications`, no acá.

Limite de eventos recientes (PUT /config/eventos): cuantos eventos como maximo
guarda `scoring:{uid}:eventos` (LPUSH+LTRIM, ver `redis_state.push_recent_event`).
Cambiar este valor solo afecta el proximo LTRIM — no trunca ni extiende
retroactivamente lo ya persistido para un uid.

Umbral de aprendizaje (PUT /config/aprendizaje, RF-24/25): cantidad de eventos
por debajo de la cual un uid se considera "en aprendizaje" (CU-04) — ablanda
accion_id a Accion 1, salvo evento sobre recurso sensible. Antes era
`UMBRAL_USUARIO_NUEVO_TOTAL_EVENTS`, hardcodeada en hybrid_service.py; el default
=20 se mantiene (medido sobre poblacion real de usuarios "clean_valid" en data/processed/, la
mediana tarda ~68h/~11 eventos en su primer dia calendario para llegar a 20
eventos — orden de magnitud razonable, no se agota trivialmente con ruido de
fondo en el caso tipico). `hybrid_service.py` ya no tiene esta constante — lee
siempre `get_umbral_aprendizaje()`.
"""
from __future__ import annotations

import json
import math
import os
import re
import time

from app.scoring.artifacts import Artifacts
from app.scoring.redis_state import get_redis_client

# Cache en proceso de las lecturas de config, detras de SCORING_CONFIG_CACHE_SEG (segundos;
# 0 o sin definir = sin cache, identico a antes). Ahorra ~6 viajes a Redis por evento. Un PUT en este proceso
# vacia el cache; un PUT en otra API que comparta Redis se ve recien al vencer el TTL.
_cache: dict[str, tuple[float, object]] = {}


def _cache_seg() -> float:
    try:
        return float(os.environ.get("SCORING_CONFIG_CACHE_SEG", "0") or 0)
    except ValueError:
        return 0.0


def _get(key: str):
    ttl = _cache_seg()
    if ttl <= 0:
        return get_redis_client().get(key)
    hit = _cache.get(key)
    if hit is not None and time.monotonic() - hit[0] < ttl:
        return hit[1]
    raw = get_redis_client().get(key)
    _cache[key] = (time.monotonic(), raw)
    return raw


def _set(key: str, valor: str) -> None:
    get_redis_client().set(key, valor)
    _cache.clear()


def _mset(valores: dict) -> None:
    get_redis_client().mset(valores)
    _cache.clear()


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

UMBRALES_REDIS_KEY = "scoring:config:umbrales"

REENTRENAMIENTO_REDIS_KEY = "scoring:config:reentrenamiento"
PERIODO_REENTRENAMIENTO_DEFAULT_DIAS = 30
PERIODO_REENTRENAMIENTO_MIN_DIAS = 1
PERIODO_REENTRENAMIENTO_MAX_DIAS = 365


def get_umbrales(artifacts: Artifacts) -> dict[str, tuple[float, float]]:
    raw = _get(UMBRALES_REDIS_KEY)
    data = json.loads(raw) if raw else artifacts.config["umbrales"]
    return {nivel: (float(rango[0]), float(rango[1])) for nivel, rango in data.items()}


def set_umbrales(
    umbrales: dict[str, tuple[float, float]],
    nivel_minimo_piso: str,
    umbrales_vigentes: dict[str, tuple[float, float]],
    acciones: dict[str, str] | None = None,
    notif_niveles: dict[str, bool] | None = None,
) -> None:
    """RF-13: si cambia el conjunto de niveles, `acciones` y `notif_niveles`
    tienen que venir en el mismo PUT (si no, el primer evento en un nivel
    nuevo no tendria accion). Todo se valida contra los umbrales NUEVOS antes
    de escribir, y se escribe en un solo MSET: o se aplican todas las keys o
    ninguna."""
    _validate_umbrales(umbrales)
    _validate_regla_piso(umbrales, nivel_minimo_piso)
    if set(umbrales) != set(umbrales_vigentes) and (acciones is None or notif_niveles is None):
        raise ValueError(
            f"cambiar los niveles de umbrales (de {sorted(umbrales_vigentes)} a {sorted(umbrales)}) "
            "requiere enviar 'acciones' y 'notif_niveles' para los niveles nuevos en el mismo PUT"
        )
    escrituras = {UMBRALES_REDIS_KEY: json.dumps({nivel: list(rango) for nivel, rango in umbrales.items()})}
    if acciones is not None:
        _validate_acciones(acciones, umbrales)
        escrituras[ACCIONES_REDIS_KEY] = json.dumps(acciones)
    if notif_niveles is not None:
        _validate_notif_niveles(notif_niveles, umbrales)
        escrituras[NOTIF_NIVELES_REDIS_KEY] = json.dumps(notif_niveles)
    _mset(escrituras)


def _validate_regla_piso(umbrales: dict[str, tuple[float, float]], nivel_minimo: str) -> None:
    """RF-13 (gap): nivel_piso ('regla_piso.nivel_minimo' en config_score_hibrido.json,
    fijo por proceso) debe seguir existiendo dentro de las keys de `umbrales` que se
    estan por persistir, o assign_nivel_con_piso explota en el proximo evento que
    dispare la condicion de piso."""
    if nivel_minimo not in umbrales:
        raise ValueError(
            f"umbrales no puede excluir el nivel de regla_piso ({nivel_minimo!r}): "
            f"niveles recibidos {sorted(umbrales.keys())}"
        )


def _validate_umbrales(umbrales: dict[str, tuple[float, float]]) -> None:
    """RF-13: cantidad de niveles configurable (3 a 6). El orden real se
    deriva ordenando los rangos por su limite inferior, no por una lista de
    nombres fija — la contigüidad/piso/techo son chequeos por posicion, no
    por nombre."""
    if not (3 <= len(umbrales) <= 6):
        raise ValueError(f"umbrales debe tener entre 3 y 6 niveles (recibido: {len(umbrales)})")

    for nivel, (low, high) in umbrales.items():
        if not (math.isfinite(low) and math.isfinite(high)):
            raise ValueError(f"umbral de {nivel!r} no finito: [{low}, {high})")

    ordered = sorted(umbrales.values(), key=lambda rango: rango[0])
    if ordered[0][0] != 0.0:
        raise ValueError("el umbral del primer nivel (menor limite inferior) debe empezar en 0.0")
    for low, high in ordered:
        if low >= high:
            raise ValueError(f"rango invalido: [{low}, {high})")
    for (_, high), (next_low, _) in zip(ordered, ordered[1:]):
        if high != next_low:
            raise ValueError(f"los rangos deben ser contiguos, sin huecos ni solapes ({high} != {next_low})")
    # assign_nivel usa [low, high): con techo == 100.0 el score 100.0 exacto no cae en ningun nivel.
    if ordered[-1][1] <= 100.0:
        raise ValueError("el umbral del ultimo nivel (mayor limite inferior) debe ser > 100.0 (ej. 100.0001)")


ACCIONES_REDIS_KEY = "scoring:config:acciones"
ACCIONES_VALIDAS = (
    "alertar",
    "terminar_procesos",
    "denegar_carpeta",
    "terminar_y_denegar",
    "suspender_proceso",
    "notificar_admin",
)
ACCIONES_DEFAULT = {
    "bajo": "alertar",
    "medio": "alertar",
    "alto": "alertar",
    "critico": "terminar_y_denegar",
}


def _get_dict_config(key: str, default: dict) -> dict:
    raw = _get(key)
    return json.loads(raw) if raw else dict(default)


def get_acciones() -> dict[str, str]:
    return _get_dict_config(ACCIONES_REDIS_KEY, ACCIONES_DEFAULT)


def set_acciones(acciones: dict[str, str], umbrales_actuales: dict[str, tuple[float, float]]) -> None:
    _validate_acciones(acciones, umbrales_actuales)
    _set(ACCIONES_REDIS_KEY, json.dumps(acciones))


def _sobrantes_y_faltantes(por_nivel: dict, umbrales_actuales: dict) -> str:
    """Sufijo de mensaje que nombra los niveles de `por_nivel` que no existen
    en `umbrales_actuales` (sobrantes) y los que faltan."""
    sobrantes = sorted(set(por_nivel) - set(umbrales_actuales))
    faltantes = sorted(set(umbrales_actuales) - set(por_nivel))
    return f" (sobrantes: {sobrantes}; faltantes: {faltantes})"


def _validate_acciones(acciones: dict[str, str], umbrales_actuales: dict[str, tuple[float, float]]) -> None:
    """RF-13: las keys deben coincidir (como conjunto, sin importar orden)
    con las de `umbrales` vigente al momento del PUT — ya no con una lista
    fija de 4 nombres."""
    if set(acciones.keys()) != set(umbrales_actuales.keys()):
        raise ValueError(
            f"acciones debe tener exactamente los mismos niveles que umbrales: {sorted(umbrales_actuales.keys())}"
            f"{_sobrantes_y_faltantes(acciones, umbrales_actuales)}"
        )
    for nivel, accion_id in acciones.items():
        if accion_id not in ACCIONES_VALIDAS:
            raise ValueError(
                f"accion_id invalida para nivel {nivel!r}: {accion_id!r} (validas: {ACCIONES_VALIDAS})"
            )


VENTANA_HORARIA_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)$")


def _get_reentrenamiento_dict() -> dict:
    raw = _get(REENTRENAMIENTO_REDIS_KEY)
    return json.loads(raw) if raw else {}


def get_periodo_reentrenamiento() -> int:
    return _get_reentrenamiento_dict().get("periodo_dias", PERIODO_REENTRENAMIENTO_DEFAULT_DIAS)


def set_reentrenamiento(dias: int, automatico: bool, ventana: str | None) -> None:
    """Valida los tres campos antes de escribir y los persiste en un solo SET:
    un campo invalido no deja a los otros dos aplicados."""
    _validate_periodo_reentrenamiento(dias)
    if ventana is not None:
        _validate_ventana_horaria(ventana)
    data = _get_reentrenamiento_dict()
    data.update(periodo_dias=dias, reentrenamiento_automatico=automatico, ventana_horaria=ventana)
    _set(REENTRENAMIENTO_REDIS_KEY, json.dumps(data))


def _validate_periodo_reentrenamiento(dias: int) -> None:
    if not PERIODO_REENTRENAMIENTO_MIN_DIAS <= dias <= PERIODO_REENTRENAMIENTO_MAX_DIAS:
        raise ValueError(
            f"periodo_dias debe estar entre {PERIODO_REENTRENAMIENTO_MIN_DIAS} y "
            f"{PERIODO_REENTRENAMIENTO_MAX_DIAS} dias (recibido: {dias})"
        )


def get_ventana_horaria() -> str | None:
    """RF-18: ventana horaria de bajo impacto. Con efecto real desde RF-20:
    el scheduler solo dispara dentro de ella (reentrenamiento_scheduler.
    _dentro_de_ventana, puede cruzar medianoche); None no restringe."""
    return _get_reentrenamiento_dict().get("ventana_horaria")


def _validate_ventana_horaria(ventana: str) -> None:
    if not VENTANA_HORARIA_RE.match(ventana):
        raise ValueError(f'ventana_horaria debe tener formato "HH:MM-HH:MM" (recibido: {ventana!r})')


def get_reentrenamiento_automatico() -> bool:
    return _get_reentrenamiento_dict().get("reentrenamiento_automatico", False)


EMAILS_ADMIN_REDIS_KEY = "scoring:config:emails_admin"


def get_emails_admin() -> list[str]:
    raw = _get(EMAILS_ADMIN_REDIS_KEY)
    if raw is None:
        return []
    return json.loads(raw)["emails_admin"]


def _validate_emails_admin(emails: list[str]) -> None:
    for email in emails:
        if not _EMAIL_RE.match(email):
            raise ValueError(f"emails_admin tiene un email con formato invalido: {email!r}")


NOTIF_NIVELES_REDIS_KEY = "scoring:config:notif_niveles"
NOTIF_NIVELES_DEFAULT = {"bajo": False, "medio": True, "alto": False, "critico": False}


def get_notif_niveles() -> dict[str, bool]:
    return _get_dict_config(NOTIF_NIVELES_REDIS_KEY, NOTIF_NIVELES_DEFAULT)


def set_notificaciones(
    emails: list[str], niveles: dict[str, bool], umbrales_actuales: dict[str, tuple[float, float]]
) -> None:
    """Valida emails y niveles antes de escribir y persiste ambas keys en un
    solo MSET: un campo invalido no deja al otro aplicado."""
    _validate_emails_admin(emails)
    _validate_notif_niveles(niveles, umbrales_actuales)
    _mset({
        EMAILS_ADMIN_REDIS_KEY: json.dumps({"emails_admin": emails}),
        NOTIF_NIVELES_REDIS_KEY: json.dumps(niveles),
    })


def _validate_notif_niveles(niveles: dict[str, bool], umbrales_actuales: dict[str, tuple[float, float]]) -> None:
    """RF-13: mismo cross-check contra `umbrales` vigente que _validate_acciones."""
    if set(niveles.keys()) != set(umbrales_actuales.keys()):
        raise ValueError(
            f"notif_niveles debe tener exactamente los mismos niveles que umbrales: {sorted(umbrales_actuales.keys())}"
            f"{_sobrantes_y_faltantes(niveles, umbrales_actuales)}"
        )
    for nivel, flag in niveles.items():
        if not isinstance(flag, bool):
            raise ValueError(f"notif_niveles[{nivel!r}] debe ser bool (recibido: {flag!r})")


EVENTOS_RECIENTES_REDIS_KEY = "scoring:config:eventos_recientes"
EVENTOS_RECIENTES_LIMITE_DEFAULT = 30
EVENTOS_RECIENTES_LIMITE_MIN = 1
EVENTOS_RECIENTES_LIMITE_MAX = 200


def get_eventos_recientes_limite() -> int:
    raw = _get(EVENTOS_RECIENTES_REDIS_KEY)
    if raw is None:
        return EVENTOS_RECIENTES_LIMITE_DEFAULT
    return int(json.loads(raw)["limite"])


def set_eventos_recientes_limite(limite: int) -> None:
    _validate_eventos_recientes_limite(limite)
    _set(EVENTOS_RECIENTES_REDIS_KEY, json.dumps({"limite": limite}))


def _validate_eventos_recientes_limite(limite: int) -> None:
    if not EVENTOS_RECIENTES_LIMITE_MIN <= limite <= EVENTOS_RECIENTES_LIMITE_MAX:
        raise ValueError(
            f"limite debe estar entre {EVENTOS_RECIENTES_LIMITE_MIN} y "
            f"{EVENTOS_RECIENTES_LIMITE_MAX} (recibido: {limite})"
        )


UMBRAL_APRENDIZAJE_REDIS_KEY = "scoring:config:umbral_aprendizaje"
UMBRAL_APRENDIZAJE_DEFAULT = 20
UMBRAL_APRENDIZAJE_MIN = 1
UMBRAL_APRENDIZAJE_MAX = 1000


def get_umbral_aprendizaje() -> int:
    raw = _get(UMBRAL_APRENDIZAJE_REDIS_KEY)
    if raw is None:
        return UMBRAL_APRENDIZAJE_DEFAULT
    return int(json.loads(raw)["umbral"])


def set_umbral_aprendizaje(umbral: int) -> None:
    _validate_umbral_aprendizaje(umbral)
    _set(UMBRAL_APRENDIZAJE_REDIS_KEY, json.dumps({"umbral": umbral}))


def _validate_umbral_aprendizaje(umbral: int) -> None:
    if not UMBRAL_APRENDIZAJE_MIN <= umbral <= UMBRAL_APRENDIZAJE_MAX:
        raise ValueError(
            f"umbral_usuario_nuevo_total_events debe estar entre {UMBRAL_APRENDIZAJE_MIN} y "
            f"{UMBRAL_APRENDIZAJE_MAX} (recibido: {umbral})"
        )


# --- Proveedores de IAM (cadena), administrables desde el dashboard ---
# Lista ordenada (precedencia). El client secret NUNCA se guarda aca: cada item
# lleva `secret_env`, el NOMBRE de la variable de entorno donde esta, que debe
# empezar con KEYCLOAK_ (sin ese prefijo un admin podria apuntar secret_env a
# SMTP_PASSWORD/REDIS_URL y mandarlo a un base_url propio).
IAM_REDIS_KEY = "scoring:config:iam"
IAM_MAX_PROVEEDORES = 5
IAM_TIPOS = ("keycloak", "entra")  # = claves de iam_providers.PROVEEDORES
_IAM_NOMBRE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_IAM_SECRET_ENV_RE = re.compile(r"^(KEYCLOAK|ENTRA)_[A-Z0-9_]{1,56}$")
_IAM_URL_RE = re.compile(r"^https?://[^\s/]+(/[^\s]*)?$")
_IAM_TENANT_RE = re.compile(r"^[A-Za-z0-9.-]{1,64}$")
_IAM_CAMPOS = ("nombre", "tipo", "base_url", "realm", "client_id", "secret_env", "tenant")


def get_iam_config() -> list[dict]:
    raw = _get(IAM_REDIS_KEY)
    if raw is None:
        return []
    return json.loads(raw)["proveedores"]


def set_iam_config(proveedores: list[dict]) -> None:
    """Lista vacia = volver a la config por entorno (`IAM_PROVIDER`)."""
    limpios = _validate_iam(proveedores)
    _set(IAM_REDIS_KEY, json.dumps({"proveedores": limpios}))


def _validate_iam(proveedores: list[dict]) -> list[dict]:
    if len(proveedores) > IAM_MAX_PROVEEDORES:
        raise ValueError(f"maximo {IAM_MAX_PROVEEDORES} proveedores de IAM (recibidos: {len(proveedores)})")
    limpios: list[dict] = []
    nombres: set[str] = set()
    for p in proveedores:
        item = {k: str(p.get(k, "")).strip() for k in _IAM_CAMPOS}
        if not _IAM_NOMBRE_RE.match(item["nombre"]):
            raise ValueError(f"nombre invalido {item['nombre']!r}: minusculas, digitos, '-' o '_' (1-32)")
        if item["nombre"] in nombres:
            raise ValueError(f"nombre repetido: {item['nombre']!r}")
        nombres.add(item["nombre"])
        if item["tipo"] not in IAM_TIPOS:
            raise ValueError(f"{item['nombre']}: tipo debe ser uno de {list(IAM_TIPOS)}")
        if item["tipo"] in ("keycloak", "entra"):
            if item["tipo"] == "keycloak":
                if not _IAM_URL_RE.match(item["base_url"]):
                    raise ValueError(f"{item['nombre']}: base_url debe ser http(s)://host[/ruta]")
                item["base_url"] = item["base_url"].rstrip("/")
                if not item["realm"]:
                    raise ValueError(f"{item['nombre']}: realm es obligatorio")
                item["tenant"] = ""
            else:
                if not _IAM_TENANT_RE.match(item["tenant"]):
                    raise ValueError(f"{item['nombre']}: tenant (id o dominio del directorio) es obligatorio")
                item.update(base_url="", realm="")
            if not item["client_id"]:
                raise ValueError(f"{item['nombre']}: client_id es obligatorio")
            if not _IAM_SECRET_ENV_RE.match(item["secret_env"]):
                raise ValueError(
                    f"{item['nombre']}: secret_env debe ser el nombre de una variable KEYCLOAK_* o ENTRA_* "
                    "(ej. KEYCLOAK_SOCIO_CLIENT_SECRET), nunca el secreto en si"
                )
        else:
            item.update(base_url="", realm="", client_id="", secret_env="", tenant="")
        limpios.append(item)
    return limpios


# 3b (docs/implementacion_20261208/02_preregistro.md): cuentas de servicio declaradas. Un evento de un (uid, tipo)
# declarado no entra al agregado diario del IF; se guarda igual y sigue sujeto a las reglas. Lista vacia = nada declarado.
CUENTAS_SERVICIO_REDIS_KEY = "scoring:config:cuentas_servicio"
CUENTAS_SERVICIO_MAX = 200
CUENTAS_SERVICIO_MAX_TIPOS = 50
_TIPO_EVENTO_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


def get_cuentas_servicio() -> list[dict]:
    raw = _get(CUENTAS_SERVICIO_REDIS_KEY)
    return [] if raw is None else json.loads(raw)["cuentas"]


def set_cuentas_servicio(cuentas: list[dict]) -> None:
    _set(CUENTAS_SERVICIO_REDIS_KEY, json.dumps({"cuentas": _validate_cuentas_servicio(cuentas)}))


def tipos_declarados(uid: str) -> frozenset[str]:
    """Tipos de evento declarados para `uid` (vacio si no es cuenta de servicio declarada)."""
    return frozenset(t for c in get_cuentas_servicio() if c["uid"] == uid for t in c["tipos"])


def _validate_cuentas_servicio(cuentas: list[dict]) -> list[dict]:
    if len(cuentas) > CUENTAS_SERVICIO_MAX:
        raise ValueError(f"maximo {CUENTAS_SERVICIO_MAX} cuentas de servicio (recibidas: {len(cuentas)})")
    limpias, uids = [], set()
    for c in cuentas:
        uid = str(c.get("uid", "")).strip()
        if not uid or len(uid) > 256:
            raise ValueError("uid obligatorio (1-256 caracteres)")
        if uid in uids:
            raise ValueError(f"uid repetido: {uid!r}")
        uids.add(uid)
        tipos = sorted({str(t).strip() for t in c.get("tipos") or []})
        if not tipos or len(tipos) > CUENTAS_SERVICIO_MAX_TIPOS:
            raise ValueError(f"{uid}: entre 1 y {CUENTAS_SERVICIO_MAX_TIPOS} tipos de evento")
        malos = [t for t in tipos if not _TIPO_EVENTO_RE.match(t)]
        if malos:
            raise ValueError(f"{uid}: tipos de evento invalidos {malos} (minusculas, digitos y '_')")
        limpias.append({"uid": uid, "tipos": tipos})
    return limpias

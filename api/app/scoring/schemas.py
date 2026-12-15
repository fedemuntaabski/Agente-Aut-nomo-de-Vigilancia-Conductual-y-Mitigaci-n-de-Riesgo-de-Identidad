"""Esquemas Pydantic de la API de scoring. `EventoIn` sigue el esquema crudo
de CLUE-LDS (id, time, uid, uidType, type, params, location opcional)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field, RootModel, field_validator, model_validator


RESERVED_UID_PREFIXES = ("config:", "dedup:")
RESERVED_UID_SUFFIXES = (":eventos", ":notif_cooldown")

# RF-validacion-esquema: rango razonable de `time` respecto al reloj del
# servidor.
TIME_MAX_FUTURE = timedelta(minutes=5)
TIME_MAX_PAST = timedelta(days=90)


class EventoIn(BaseModel):
    id: int = Field(ge=0)
    time: str  # ISO8601, ej. '2017-07-07T08:57:57Z'
    uid: str = Field(min_length=1)
    uidType: str = Field(min_length=1)
    type: str = Field(min_length=1)
    params: dict = Field(default_factory=dict)
    location: dict | None = None
    role: str | None = None
    isLocalIP: bool | None = None

    @field_validator("time")
    @classmethod
    def _validate_time_iso8601(cls, value: str) -> str:
        parsed = value.strip()
        try:
            dt = datetime.fromisoformat(parsed.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("time debe tener formato ISO8601") from exc
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if os.getenv("SCORING_DISABLE_TIME_WINDOW") != "1":
            now = datetime.now(timezone.utc)
            if dt > now + TIME_MAX_FUTURE:
                raise ValueError("time no puede estar mas de 5 minutos en el futuro")
            if dt < now - TIME_MAX_PAST:
                raise ValueError("time no puede tener mas de 90 dias de antiguedad")
        return parsed

    @field_validator("uid")
    @classmethod
    def _validate_uid(cls, value: str) -> str:
        uid = value.strip()
        if not uid:
            raise ValueError("uid vacio")
        if any(ch in uid for ch in ("\n", "\r", "\t")):
            raise ValueError("uid contiene caracteres no permitidos")
        lowered = uid.lower()
        if lowered.startswith(RESERVED_UID_PREFIXES) or lowered.endswith(RESERVED_UID_SUFFIXES):
            raise ValueError("uid reservado para claves internas")
        return uid

    @field_validator("uidType", "type")
    @classmethod
    def _validate_non_empty_text(cls, value: str) -> str:
        parsed = value.strip()
        if not parsed:
            raise ValueError("campo de texto vacio")
        return parsed


class FeatureContribucion(BaseModel):
    """Desvío de una feature del día respecto de la distribución de entrenamiento."""
    feature: str
    z_score: float
    direccion: str  # 'por_encima' | 'por_debajo'


class EventoScoreOut(BaseModel):
    uid: str
    risk_score_hibrido: float | None
    nivel_sugerido: str | None
    cobertura: str
    accion_sugerida: str
    accion_id: str | None = None
    explicacion: list[FeatureContribucion] | None = None
    # CU-04 / RF-24-26: estado de linea base insuficiente, derivado de
    # total_events < umbral_aprendizaje. Runtime-configurable desde RF-24/25
    # via PUT /config/aprendizaje (ver AprendizajeConfig, config_store.
    # get_umbral_aprendizaje).
    en_aprendizaje: bool
    total_events: int
    umbral_aprendizaje: int
    # XAI: 4 campos de solo lectura adicionales. Opcionales/con default,
    # mismo patron aditivo que en_aprendizaje/total_events/umbral_aprendizaje
    # (CU-04) -- None cuando la cobertura es 'sin_score' (uidType
    # ipaddress/cuenta de servicio).
    w_iso_efectivo: float | None = None
    regla_piso_aplicada: bool | None = None
    personal_baseline_n: int | None = None
    motivo: str | None = None
    # Cola por cuenta (cola_service.py): vacio con SCORING_COLA_CUENTA apagado. No cambia nivel ni accion.
    cola_clases: list[str] = Field(default_factory=list)
    en_cola: bool = False
    # Eje 3 (b): rol/departamento resueltos via mock IAM (app.scoring.
    # iam_service), enriquecimiento de contexto puro -- no es feature de
    # ningun modelo, no afecta nivel_sugerido/accion_id/regla_piso.
    role: str | None = None
    department: str | None = None
    # UEBA -> IAM: ultimo nivel escrito en el IAM y si ese nivel cierra
    # sesiones (iam_service.NIVELES_REVOCAN_SESION). None si nunca se escribio.
    iam_nivel: str | None = None
    iam_sesiones_revocadas: bool | None = None
    # Umbral por cuantil movil (umbral_movil_service.py, solo con SCORING_UMBRAL_MOVIL=1): informativo, no cambia
    # nivel_sugerido. None con el flag apagado.
    umbral_movil: float | None = None
    umbral_movil_cold_start: bool | None = None
    supera_umbral_movil: bool | None = None
    # RF-10: ultima confirmacion de accion reportada por el agente (solo GET
    # /score; se pisa en cada confirmacion). None si nunca confirmo nada.
    last_confirmacion_accion_id: str | None = None
    last_confirmacion_estado: str | None = None
    last_confirmacion_timestamp: str | None = None
    last_confirmacion_detalle: list[str] | None = None


class UsuarioResumen(BaseModel):
    uid: str
    risk_score_hibrido: float | None
    nivel_sugerido: str | None
    cobertura: str
    accion_sugerida: str | None
    ultima_actividad: str | None
    en_aprendizaje: bool
    total_events: int
    umbral_aprendizaje: int
    # Segundos desde el ultimo evento recibido (reloj de la API); None si el
    # estado es anterior a este campo. `sin_reportar` lo decide la API.
    segundos_sin_eventos: int | None = None
    sin_reportar: bool = False
    cola_clases: list[str] = Field(default_factory=list)
    en_cola: bool = False


class UsuariosListOut(BaseModel):
    items: list[UsuarioResumen]
    total: int
    limit: int
    offset: int


class UsuarioHistorialItem(BaseModel):
    uid: str


class UsuariosHistorialOut(BaseModel):
    items: list[UsuarioHistorialItem]
    total: int
    postgres_ok: bool


class HistorialScoreItem(BaseModel):
    fecha: str
    risk_score_hibrido: float | None
    nivel_sugerido: str | None
    cobertura: str
    accion_sugerida: str
    # HU-15: explicacion/motivo tal como eran al cierre de este dia (ver
    # history_store.write_closed_day) -- no se recalculan contra el modelo
    # vigente actual.
    explicacion: list[FeatureContribucion] | None = None
    motivo: str | None = None


class HistorialScoresOut(BaseModel):
    uid: str
    items: list[HistorialScoreItem]


class EventoRecienteItem(BaseModel):
    """RF-09: entrada de la lista acotada `scoring:{uid}:eventos` (limite
    configurable, default 30, ver config_store.get_eventos_recientes_limite y
    redis_state.push_recent_event). Aditiva al snapshot vivo y al agregado
    diario — no los reemplaza."""
    timestamp: str
    tipo: str
    risk_score_hibrido: float | None
    nivel_sugerido: str | None
    accion_id: str | None
    # Default obligatorio (no solo estilo): entradas ya persistidas en Redis
    # antes de este campo no tienen esta clave, y EventoRecienteItem(**item)
    # fallaria con "field required" al leerlas sin un default.
    detalle: str | None = None
    # HU-05 c2: explicacion (top-3 features) del score de este evento. Mismo
    # motivo de default que `detalle`: entradas viejas en Redis no la traen.
    explicacion: list[FeatureContribucion] | None = None


class EventosRecientesOut(BaseModel):
    uid: str
    items: list[EventoRecienteItem]


class UmbralesConfig(RootModel[dict[str, tuple[float, float]]]):
    """RF-13: cantidad de niveles configurable (3 a 6), mismo patron ordenado
    bajo->critico. El modelo raiz preserva el wire format plano (JSON object
    nivel->[low,high], sin wrapper key). Las keys son el nombre de cada
    nivel; el orden real se deriva ordenando los rangos por su limite
    inferior (ver config_store.py), no por el orden de insercion del dict."""

    @field_validator("root")
    @classmethod
    def _validate_cantidad(cls, value: dict[str, tuple[float, float]]) -> dict[str, tuple[float, float]]:
        if not (3 <= len(value) <= 6):
            raise ValueError(f"umbrales debe tener entre 3 y 6 niveles (recibido: {len(value)})")
        return value

    def as_dict(self) -> dict[str, tuple[float, float]]:
        return dict(self.root)


# Claves reservadas del body de PUT /config/umbrales: no pueden ser nombre de nivel.
UMBRALES_PUT_CLAVES_RESERVADAS = ("acciones", "notif_niveles")


class UmbralesPutIn(BaseModel):
    """Body de PUT /config/umbrales. Mismo wire format plano que UmbralesConfig
    (nivel -> [low, high]), mas dos claves reservadas opcionales, `acciones`
    y `notif_niveles`, obligatorias cuando cambia el conjunto de niveles (el
    cross-check real vive en config_store.set_umbrales)."""
    umbrales: UmbralesConfig
    acciones: dict[str, str] | None = None
    notif_niveles: dict[str, bool] | None = None

    @model_validator(mode="before")
    @classmethod
    def _separar_reservadas(cls, data):
        if not isinstance(data, dict):
            return data
        umbrales = {k: v for k, v in data.items() if k not in UMBRALES_PUT_CLAVES_RESERVADAS}
        return {"umbrales": umbrales, **{k: data[k] for k in UMBRALES_PUT_CLAVES_RESERVADAS if k in data}}


class AccionesConfig(RootModel[dict[str, str]]):
    """RF-13: una entrada por nivel, mismas keys que UmbralesConfig vigente
    (cross-check real en config_store._validate_acciones, no aca)."""

    @field_validator("root")
    @classmethod
    def _validate_cantidad(cls, value: dict[str, str]) -> dict[str, str]:
        if not (3 <= len(value) <= 6):
            raise ValueError(f"acciones debe tener entre 3 y 6 niveles (recibido: {len(value)})")
        return value

    def as_dict(self) -> dict[str, str]:
        return dict(self.root)


class ReentrenamientoConfig(BaseModel):
    periodo_dias: int
    # RF-20: con efecto real. True hace que el loop periodico de
    # app.scoring.reentrenamiento_scheduler dispare el pipeline (subprocess
    # separado) cuando corresponda. La recarga de modelos en la API viva
    # ocurre via RF-21 (implementado, hot-swap condicionado a promocion).
    # En un PUT, omitido (None) = preservar el valor vigente; las respuestas
    # siempre traen el bool resuelto.
    reentrenamiento_automatico: bool | None = None
    # RF-18: ventana horaria de bajo impacto, formato "HH:MM-HH:MM" (24hs),
    # puede cruzar medianoche (ej. "22:00-02:00"). Leida por el mismo loop
    # cuando reentrenamiento_automatico=True; sin configurar (None) no
    # restringe el chequeo.
    ventana_horaria: str | None = None
    nota: str = (
        "Preferencia de periodicidad. Con reentrenamiento_automatico=False el "
        "reentrenamiento sigue siendo manual; con True, la API dispara el pipeline "
        "sola (ver app.scoring.reentrenamiento_scheduler)."
    )


class EventosConfig(BaseModel):
    """PUT /config/eventos: limite de `scoring:{uid}:eventos` (RF-09),
    default 30. Cambiarlo solo afecta el proximo LTRIM, no trunca/extiende
    retroactivamente lo ya persistido."""
    limite: int


class AprendizajeConfig(BaseModel):
    """PUT /config/aprendizaje (RF-24/25): umbral de eventos que define
    "usuario en aprendizaje" (CU-04) -- ablanda accion_id a Accion 1 mientras
    total_events este por debajo, salvo evento sobre recurso sensible.
    Default 20 (config_store.UMBRAL_APRENDIZAJE_DEFAULT), justificado con
    datos reales de poblacion."""
    umbral_usuario_nuevo_total_events: int


class NotificacionesConfig(BaseModel):
    """Notificacion por email, editable en caliente via PUT /config/notificaciones.
    `emails_admin`: destinatarios. Lista vacia si todavia no se configuro
    ninguno (pasa a loguear-solo). `notif_niveles`: gate independiente por
    nivel_sugerido — el mail se dispara si notif_niveles[nivel] es True,
    sin importar que accion_id se haya decidido para ese evento (ya no
    depende de que accion_id == 'notificar_admin'; esa accion sigue
    existiendo en el catalogo de enforcement pero no tiene efecto especial
    aca). Default preserva el comportamiento previo a este cambio: medio
    dispara el mail, el resto no."""
    emails_admin: list[str] = []
    notif_niveles: dict[str, bool] = {"bajo": False, "medio": True, "alto": False, "critico": False}


class AuditoriaEntryOut(BaseModel):
    form: str
    actor: str | None
    before: dict | None
    after: dict
    timestamp: str


class AuditoriaListOut(BaseModel):
    items: list[AuditoriaEntryOut]
    postgres_ok: bool


class ReentrenamientoLogEntryIn(BaseModel):
    """RF-22: carga manual de un reentrenamiento ya corrido a mano (Fase4-6).
    No dispara ni valida nada real contra los notebooks — es solo el
    registro de que alguien lo hizo."""
    fecha: str  # "YYYY-MM-DD", fecha en que se corrio el reentrenamiento
    cantidad_eventos: int
    variacion_metrica: str  # texto libre, ej. "AUC 0.91 -> 0.93"
    actor: str | None = None


class ReentrenamientoLogEntryOut(BaseModel):
    fecha: str
    cantidad_eventos: int
    variacion_metrica: str
    actor: str | None
    timestamp: str


class ReentrenamientoLogListOut(BaseModel):
    items: list[ReentrenamientoLogEntryOut]
    postgres_ok: bool


class DriftAlertFeature(BaseModel):
    feature: str
    corrimiento_std: float


class DriftAlertOut(BaseModel):
    """Fase 2b: la API escribe estas filas internamente (drift_service.py +
    history_store.write_drift_alerts), no hay carga manual -- por eso no
    existe un DriftAlertIn ni un POST /config/drift-alerts."""
    uid: str
    fecha: str
    lado: str  # "iso" | "lstm"
    features: list[DriftAlertFeature]
    corrimiento_max: float
    timestamp: str


class DriftAlertListOut(BaseModel):
    items: list[DriftAlertOut]
    postgres_ok: bool


class HealthStatus(BaseModel):
    status: str
    artefactos_cargados: bool
    redis_ok: bool
    redis_modo: str
    postgres_configurado: bool
    postgres_ok: bool
    detalle: dict[str, bool]
    # RF 2.5: total_eventos_crudos en None si Postgres no respondio en el
    # momento de la consulta (degradacion, no error del endpoint) -- nunca
    # tumba /health. errores_redis_total/errores_postgres_total son
    # acumuladores in-memory que se resetean en cada reinicio del proceso
    # (no persisten en Redis ni Postgres).
    total_eventos_crudos: int | None
    errores_redis_total: int
    errores_postgres_total: int


class ReadinessStatus(BaseModel):
    """GET /health/ready: mismo criterio que HealthStatus.status, pero
    expresado en el status code (200/503) para probes de orquestador."""
    status: str
    artefactos_cargados: bool
    redis_ok: bool


class HealthMetrics(BaseModel):
    """RF 2.5: latencia de process_event() (ms), ultimas N=100 muestras en
    memoria de proceso -- se resetea en cada reinicio. Endpoint separado de
    /health (no poleado por el dashboard) porque calcular p95 en cada
    refresco de 2s no tiene sentido si nadie lo esta mirando en tiempo
    real. promedio_ms/p95_ms en None si muestras < 2 ("datos
    insuficientes")."""
    muestras: int
    promedio_ms: float | None
    p95_ms: float | None


class ResetOut(BaseModel):
    uid: str
    reset: bool


class ReloadArtifactsOut(BaseModel):
    reloaded: bool
    detalle: str


class ConfirmarAccionIn(BaseModel):
    """RF-11: el agente (PEP) confirma a la API la ejecución local de la
    mitigación que la API decidió vía `accion_id`. Solo se espera para
    acciones concretas (terminar_procesos/denegar_carpeta/terminar_y_denegar);
    `alertar` no tiene ejecución que confirmar. En dry-run el agente no llama
    a este endpoint (ver agent/main.py)."""
    accion_id: str
    # sin_cambios: nada que hacer (ej. denegacion ya vigente); parcial: terminar_y_denegar
    # con una parte ejecutada y otra fallida.
    estado: Literal["ejecutado", "sin_cambios", "fallido", "parcial"]
    detalle: list[str] = Field(default_factory=list)
    timestamp: str  # ISO8601, reloj del agente


class ConfirmarAccionOut(BaseModel):
    uid: str
    accion_id: str
    estado: str
    registrado: bool


class LoginIn(BaseModel):
    username: str
    password: str


class LoginOut(BaseModel):
    role: str
    api_key: str  # token de sesion opaco (auth.crear_sesion), no la key fija


class IAMProveedorItem(BaseModel):
    """Un proveedor de IAM de la cadena. `secret_env` es el NOMBRE de la
    variable de entorno con el client secret (nunca el secreto);
    `secret_definido` es solo de salida."""
    nombre: str
    tipo: str
    base_url: str = ""
    realm: str = ""
    client_id: str = ""
    secret_env: str = ""
    tenant: str = ""  # solo tipo "entra"
    secret_definido: bool = False


class CuentaServicioItem(BaseModel):
    uid: str
    tipos: list[str]


class CuentasServicioConfig(BaseModel):
    """GET/PUT /config/cuentas_servicio (3b): (uid, tipos de evento) que no entran al agregado diario del IF."""
    cuentas: list[CuentaServicioItem]


class IAMConfig(BaseModel):
    """GET/PUT /config/iam. `origen` y `iam_provider_env` son solo de salida:
    sin proveedores guardados rige `IAM_PROVIDER` del entorno."""
    proveedores: list[IAMProveedorItem]
    origen: str = "entorno"
    iam_provider_env: str = "none"


class IAMProbarItem(BaseModel):
    proveedor: str
    ok: bool
    ms: int
    error: str | None = None


class IAMProbarOut(BaseModel):
    resultados: list[IAMProbarItem]


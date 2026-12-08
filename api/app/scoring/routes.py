"""Endpoints de la API de scoring en tiempo real (Fase 7)."""
from __future__ import annotations

import logging
import os
import time
from dataclasses import asdict

import redis
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from sqlalchemy.exc import SQLAlchemyError

from app.scoring import iam_providers, umbral_movil_service
from app.scoring.artifacts import ARTIFACT_PATHS, get_artifacts, reload_artifacts, score_common
from app.scoring.auth import (
    _rol_de_sesion,
    authenticate,
    autorizar_agente,
    cerrar_sesion,
    crear_sesion,
    limpiar_fallos_login,
    login_bloqueado,
    registrar_fallo_login,
    require_admin_key,
    require_agent_key,
    require_api_key,
)
from app.scoring.config_store import (
    get_cuentas_servicio,
    set_cuentas_servicio,
    get_acciones,
    get_emails_admin,
    get_eventos_recientes_limite,
    get_iam_config,
    get_notif_niveles,
    get_periodo_reentrenamiento,
    get_reentrenamiento_automatico,
    get_umbral_aprendizaje,
    get_umbrales,
    get_ventana_horaria,
    set_acciones,
    set_eventos_recientes_limite,
    set_iam_config,
    set_notificaciones,
    set_reentrenamiento,
    set_umbral_aprendizaje,
    set_umbrales,
)
from app.scoring import cola_service
from app.scoring.coverage import COBERTURA_SIN_SCORE
from app.scoring.dedup_service import compute_event_hash, get_cached_response, store_response
from app.scoring.explainability import explicar_features
from app.scoring.history_store import (
    contar_error_postgres,
    estimar_eventos_crudos,
    delete_historial,
    get_errores_postgres_total,
    get_historial,
    list_audit_entries,
    list_drift_alerts,
    list_historial_uids,
    list_reentrenamiento_log,
    postgres_configurado,
    write_audit_entry,
    write_reentrenamiento_log,
)
from app.scoring.hybrid_service import (
    accion_atenuada,
    construir_motivo,
    obtener_metricas_latencia_scoring,
    personal_baseline_n,
    process_event,
    regla_piso_aplicada,
    w_iso_efectivo,
)
from app.scoring.isoforest_service import feature_dict_desde
from app.scoring.iam_service import NIVELES_REVOCAN_SESION
from app.scoring.features import feature_set_de
from app.scoring.redis_state import (
    contar_error_redis,
    delete_notif_cooldown,
    delete_recent_events,
    fake_redis_activo,
    get_errores_redis_total,
    get_redis_client,
    list_recent_events,
    list_uids,
    load_state,
    load_states,
    reset_state,
    update_state,
)
from app.scoring.iam_providers import probar_proveedores
from app.scoring.schemas import (
    AccionesConfig,
    AprendizajeConfig,
    AuditoriaEntryOut,
    AuditoriaListOut,
    ConfirmarAccionIn,
    ConfirmarAccionOut,
    CuentasServicioConfig,
    IAMConfig,
    IAMProbarOut,
    IAMProveedorItem,
    DriftAlertListOut,
    DriftAlertOut,
    EventoIn,
    EventoRecienteItem,
    EventoScoreOut,
    EventosConfig,
    EventosRecientesOut,
    HealthMetrics,
    HealthStatus,
    HistorialScoreItem,
    HistorialScoresOut,
    LoginIn,
    LoginOut,
    NotificacionesConfig,
    ReadinessStatus,
    ReentrenamientoConfig,
    ReentrenamientoLogEntryIn,
    ReentrenamientoLogEntryOut,
    ReentrenamientoLogListOut,
    ReloadArtifactsOut,
    ResetOut,
    UmbralesConfig,
    UmbralesPutIn,
    UsuarioHistorialItem,
    UsuarioResumen,
    UsuariosHistorialOut,
    UsuariosListOut,
)

router = APIRouter()
logger = logging.getLogger(__name__)

# Sin heartbeat en el agente: "sin reportar" = sin eventos hace este tiempo (agente
# caido o usuario sin actividad). Sin evidencia empirica propia.
SIN_REPORTAR_SEGUNDOS = 900
DETALLE_CONFIRMACION_MAX = 200  # D25: el detalle de la confirmacion lleva rutas locales


def _con_fallback_postgres(fn, *args, default, **kwargs):
    # Unicas fallas esperadas del acceso a Postgres: la jerarquia de SQLAlchemy
    # (conexion, timeout, tabla ausente, URL invalida) y el RuntimeError de
    # `get_engine` sin SUPABASE_DB_URL. Cualquier otra excepcion se propaga en
    # vez de disfrazarse de "Postgres no disponible".
    try:
        return fn(*args, **kwargs), True
    except (SQLAlchemyError, RuntimeError):
        contar_error_postgres()
        return default, False


def _fecha_str(valor) -> str:
    return valor.isoformat() if hasattr(valor, "isoformat") else valor


def _actor_desde_key(x_api_key: str | None) -> str:
    """FNV-1a de 32 bits sobre la key, hex de 8 chars, o "sin-key": mismo
    valor que calculaba el frontend (lib/auditLog.ts) cuando era el que
    registraba la auditoria. Itera code units UTF-16 como `charCodeAt`. No es
    identidad de persona: distingue el tier de la key, no a quien la usa.
    Con un token de sesion del dashboard (cambia en cada login) se antepone
    el rol, `sesion-admin-<hash>`, para que la fila siga diciendo el tier."""
    if not x_api_key:
        return "sin-key"
    h = 0x811C9DC5
    raw = x_api_key.encode("utf-16-le")
    for i in range(0, len(raw), 2):
        h = ((h ^ int.from_bytes(raw[i : i + 2], "little")) * 0x01000193) & 0xFFFFFFFF
    role = _rol_de_sesion(x_api_key)
    return f"sesion-{role}-{h:08x}" if role else f"{h:08x}"


def _snapshot_politica(form: str) -> dict | None:
    """Valor vigente de la politica `form` leido del store, con la misma forma
    que el frontend mandaba como before/after. None si no se pudo leer (la
    auditoria es best-effort y nunca debe romper el PUT)."""
    try:
        if form == "umbrales":
            return {nivel: list(rango) for nivel, rango in get_umbrales(get_artifacts()).items()}
        if form == "acciones":
            return get_acciones()
        if form == "notificaciones":
            return {"emails_admin": get_emails_admin(), "notif_niveles": get_notif_niveles()}
        if form == "reentrenamiento":
            return {
                "periodo_dias": get_periodo_reentrenamiento(),
                "reentrenamiento_automatico": get_reentrenamiento_automatico(),
                "ventana_horaria": get_ventana_horaria(),
            }
        if form == "aprendizaje":
            return {"umbral_usuario_nuevo_total_events": get_umbral_aprendizaje()}
        if form == "iam":
            return {"proveedores": get_iam_config()}
        if form == "cuentas_servicio":
            return {"cuentas": get_cuentas_servicio()}
    except Exception:
        logger.exception("No se pudo leer la politica %r para auditoria", form)
    return None


def _auditar(form: str, before: dict | None, x_api_key: str | None) -> None:
    """RF-17: registra un cambio de politica ya aplicado. `before` se leyo
    antes de escribir; `after` se lee aca, despues. Best-effort: ninguna falla
    rompe el PUT (write_audit_entry ya traga los errores de Postgres)."""
    after = _snapshot_politica(form)
    if after is None:
        return
    try:
        write_audit_entry(form, _actor_desde_key(x_api_key), before, after)
    except Exception:
        logger.exception("No se pudo auditar el cambio de politica %r", form)


@router.post("/eventos", response_model=EventoScoreOut)
def post_evento(evento: EventoIn, agente: dict | None = Depends(require_agent_key)) -> EventoScoreOut:
    """Deduplica por hash de los campos del evento antes de procesar (ver
    app.scoring.dedup_service): un reintento agente-side con el mismo body
    no debe mutar Redis/Postgres ni contar dos veces, solo re-devolver la
    respuesta ya calculada la primera vez. La validacion cruzada key <->
    agent_id/uid va antes del dedup: un evento ajeno no debe recibir la
    respuesta cacheada de otro."""
    autorizar_agente(agente, evento.uid, evento.params.get("agent_id"))
    event_dict = evento.model_dump()
    hash_hex = compute_event_hash(event_dict)
    cached = get_cached_response(hash_hex)
    if cached is not None:
        return EventoScoreOut(**cached)

    artifacts = get_artifacts()
    try:
        result = process_event(evento.uid, event_dict, artifacts)
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=f"Evento invalido: {exc}") from exc
    store_response(hash_hex, result)
    return EventoScoreOut(**result)


def _cola(state) -> dict:
    clases, en_cola = cola_service.resumen(state.cola, state.iso_day.date)
    return {"cola_clases": clases, "en_cola": en_cola}


@router.get("/usuarios/{uid}/score", response_model=EventoScoreOut, dependencies=[Depends(require_api_key)])
def get_score(uid: str) -> EventoScoreOut:
    state = load_state(uid)
    if state.last_cobertura is None:
        raise HTTPException(status_code=404, detail=f"No hay eventos registrados para uid={uid!r}")

    # lo guardado por POST /eventos trae regla de ubicacion y novedad; recalcular las perdia (m1_criticos_sin_causa.md)
    explicacion = state.last_explicacion
    if explicacion is None and state.last_cobertura != COBERTURA_SIN_SCORE and state.iso_day.date is not None:
        contribuciones = explicar_features(
            feature_dict_desde(state.iso_day, feature_set_de(get_artifacts().config)), get_artifacts()
        )
        explicacion = [asdict(contribucion) for contribucion in contribuciones]

    umbral_aprendizaje = get_umbral_aprendizaje()
    en_aprendizaje = state.en_aprendizaje(umbral_aprendizaje)

    # XAI: mismos 4 campos derivados que _mutate() en hybrid_service.py --
    # este endpoint (no POST /eventos) es el que alimenta el dashboard via
    # poll, asi que necesita la misma derivacion. None cuando la cobertura es
    # 'sin_score' (no hay risk_score_hibrido/nivel_sugerido contra que
    # derivar nada).
    w_iso_ef = None
    piso_aplicado = None
    motivo = None
    if state.last_risk_score_hibrido is not None and state.last_nivel_sugerido is not None:
        artifacts = get_artifacts()
        w_iso_ef = w_iso_efectivo(state.last_cobertura, artifacts)
        piso_aplicado = regla_piso_aplicada(
            state.last_risk_score_hibrido, state.last_nivel_sugerido, get_umbrales(artifacts)
        )
        motivo = construir_motivo(
            piso_aplicado, w_iso_ef, accion_atenuada(en_aprendizaje, state.continuity.last_type),
            tercer_modelo=artifacts.markov is not None, iso_solo=artifacts.nudos_iso is not None,
            con_historia=state.last_cobertura == "completa",
        )
        motivo = state.last_motivo or motivo
    n_personal = personal_baseline_n(state.personal_baseline)
    movil = {}
    if umbral_movil_service.umbral_movil_activo() and state.iso_day.date:
        um, cold = umbral_movil_service.umbral(state.iso_day.date)
        movil = {"umbral_movil": um, "umbral_movil_cold_start": cold,
                 "supera_umbral_movil": state.last_risk_score_hibrido is not None and state.last_risk_score_hibrido >= um}

    return EventoScoreOut(
        uid=uid,
        risk_score_hibrido=state.last_risk_score_hibrido,
        nivel_sugerido=state.last_nivel_sugerido,
        cobertura=state.last_cobertura,
        accion_sugerida=state.last_accion_sugerida,
        accion_id=state.last_accion_id,
        explicacion=explicacion,
        en_aprendizaje=en_aprendizaje,
        total_events=state.total_events,
        umbral_aprendizaje=umbral_aprendizaje,
        w_iso_efectivo=w_iso_ef,
        regla_piso_aplicada=piso_aplicado,
        personal_baseline_n=n_personal,
        motivo=motivo,
        role=state.last_role,
        department=state.last_department,
        iam_nivel=state.last_iam_nivel,
        iam_sesiones_revocadas=(
            state.last_iam_nivel in NIVELES_REVOCAN_SESION if state.last_iam_nivel else None
        ),
        last_confirmacion_accion_id=state.last_confirmacion_accion_id,
        last_confirmacion_estado=state.last_confirmacion_estado,
        last_confirmacion_timestamp=state.last_confirmacion_timestamp,
        # El detalle lleva rutas locales del host: se acota al exponerlo.
        last_confirmacion_detalle=[l[:DETALLE_CONFIRMACION_MAX] for l in state.last_confirmacion_detalle] or None,
        **_cola(state),
        **movil,
    )


@router.post(
    "/usuarios/{uid}/confirmar-accion",
    response_model=ConfirmarAccionOut,
)
def confirmar_accion(
    uid: str, confirmacion: ConfirmarAccionIn, agente: dict | None = Depends(require_agent_key)
) -> ConfirmarAccionOut:
    """RF-11: recibe del agente (PEP) la confirmación de que una mitigación
    decidida por la API se ejecutó (o falló) realmente en el host. Solo
    registra el reporte (tier agente: lo llama el agente con su propia key,
    igual que POST /eventos); no valida contra el `accion_id` que la API sugirió
    en su momento (el agente puede reportar con latencia frente al último
    veredicto). Una key de agente solo confirma para sus propios `uids`."""
    autorizar_agente(agente, uid)

    def _mutate(state):
        state.last_confirmacion_accion_id = confirmacion.accion_id
        state.last_confirmacion_estado = confirmacion.estado
        state.last_confirmacion_timestamp = confirmacion.timestamp
        state.last_confirmacion_detalle = confirmacion.detalle
        return state

    update_state(uid, _mutate)
    return ConfirmarAccionOut(
        uid=uid, accion_id=confirmacion.accion_id, estado=confirmacion.estado, registrado=True
    )


@router.post("/usuarios/{uid}/reset", response_model=ResetOut, dependencies=[Depends(require_admin_key)])
def reset_usuario(uid: str) -> ResetOut:
    reset_state(uid)
    delete_notif_cooldown(uid)
    return ResetOut(uid=uid, reset=True)


@router.delete("/usuarios/{uid}", status_code=204, dependencies=[Depends(require_admin_key)])
def delete_usuario(uid: str) -> Response:
    """Herramienta de limpieza para pruebas/demo: a diferencia de
    POST .../reset (que solo borra scoring:{uid}), esto borra también la
    lista de eventos recientes y todas las filas de historial_scores en
    Postgres, para poder reusar el mismo uid entre corridas sin que el
    historial viejo contamine la baseline/decaimiento de la corrida
    siguiente. No toca historial_politicas (auditoría de config global, sin
    uid asociado). No crea/borra ninguna entidad "usuario" — no existe tal
    registro persistido; esto solo limpia las claves/filas implícitas que
    ya identifican a un uid hoy."""
    state = load_state(uid)
    existed_redis = state.total_events > 0
    reset_state(uid)
    delete_recent_events(uid)
    delete_notif_cooldown(uid)
    deleted_rows = delete_historial(uid)
    if not existed_redis and deleted_rows == 0:
        raise HTTPException(status_code=404, detail=f"uid={uid!r} no tiene estado ni historial")
    return Response(status_code=204)


@router.post("/admin/reload-artifacts", response_model=ReloadArtifactsOut, dependencies=[Depends(require_admin_key)])
def post_reload_artifacts() -> ReloadArtifactsOut:
    """AWS migration prep: fuerza un reload de los artefactos de modelo desde
    disco en el proceso de la API que atiende esta request. Pensado para ser
    llamado por scripts/run_reentrenamiento_task.py -- ese script corre
    comparar_y_promover() en su PROPIO proceso Python (una task standalone de
    vida corta), y ese hot-swap in-process nunca llega al proceso real de
    uvicorn -- solo este POST lo propaga (ver reload_artifacts() en
    artifacts.py: swap atomico por GIL, si _build_artifacts() levanta,
    _artifacts global queda intacto, nunca a medio construir)."""
    try:
        reload_artifacts()
    except Exception as exc:
        logger.error("POST /admin/reload-artifacts: fallo reconstruyendo artefactos (%s)", exc)
        raise HTTPException(status_code=500, detail=f"reload_artifacts fallo: {exc}") from exc
    logger.warning("POST /admin/reload-artifacts: artefactos recargados desde disco")
    return ReloadArtifactsOut(reloaded=True, detalle="artefactos recargados")


@router.get("/usuarios/{uid}/eventos-recientes", response_model=EventosRecientesOut, dependencies=[Depends(require_api_key)])
def get_eventos_recientes(uid: str) -> EventosRecientesOut:
    """RF-09: últimos eventos evaluados de `uid`, más reciente primero, hasta
    el límite configurado (GET/PUT /config/eventos, default 30 — ver
    redis_state.push_recent_event/list_recent_events)."""
    items = [EventoRecienteItem(**item) for item in list_recent_events(uid)]
    return EventosRecientesOut(uid=uid, items=items)


@router.get("/usuarios/{uid}/historial", response_model=HistorialScoresOut, dependencies=[Depends(require_api_key)])
def get_historial_usuario(
    uid: str, desde: str | None = None, hasta: str | None = None, limit: int = 90
) -> HistorialScoresOut:
    limit = max(1, min(limit, 365))
    rows = get_historial(uid, desde=desde, hasta=hasta, limit=limit)
    items = [
        HistorialScoreItem(
            fecha=_fecha_str(row["fecha"]),
            risk_score_hibrido=row["risk_score_hibrido"],
            nivel_sugerido=row["nivel_sugerido"],
            cobertura=row["cobertura"],
            accion_sugerida=row["accion_sugerida"],
            explicacion=row["explicacion"],
            motivo=row["motivo"],
        )
        for row in rows
    ]
    return HistorialScoresOut(uid=uid, items=items)


@router.get("/usuarios/historial", response_model=UsuariosHistorialOut, dependencies=[Depends(require_api_key)])
def list_usuarios_historial(limit: int = 500) -> UsuariosHistorialOut:
    limit = max(1, min(limit, 1000))
    uids, postgres_ok = _con_fallback_postgres(list_historial_uids, limit, default=[])
    items = [UsuarioHistorialItem(uid=uid) for uid in uids]
    return UsuariosHistorialOut(items=items, total=len(items), postgres_ok=postgres_ok)


@router.get("/usuarios", response_model=UsuariosListOut, dependencies=[Depends(require_api_key)])
def list_usuarios(limit: int = 50, offset: int = 0) -> UsuariosListOut:
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    all_uids = sorted(list_uids())
    page = all_uids[offset : offset + limit]
    umbral_aprendizaje = get_umbral_aprendizaje()
    items = []
    ahora = time.time()
    for uid, state in zip(page, load_states(page)):
        sin_eventos = None if state.last_event_epoch is None else max(0, int(ahora - state.last_event_epoch))
        items.append(
            UsuarioResumen(
                uid=uid,
                risk_score_hibrido=state.last_risk_score_hibrido,
                nivel_sugerido=state.last_nivel_sugerido,
                cobertura=state.last_cobertura or "sin_score",
                accion_sugerida=state.last_accion_sugerida,
                ultima_actividad=state.continuity.last_time,
                en_aprendizaje=state.en_aprendizaje(umbral_aprendizaje),
                total_events=state.total_events,
                umbral_aprendizaje=umbral_aprendizaje,
                segundos_sin_eventos=sin_eventos,
                sin_reportar=sin_eventos is not None and sin_eventos >= SIN_REPORTAR_SEGUNDOS,
                **_cola(state),
            )
        )
    return UsuariosListOut(items=items, total=len(all_uids), limit=limit, offset=offset)


@router.get("/config/umbrales", response_model=UmbralesConfig, dependencies=[Depends(require_api_key)])
def get_config_umbrales() -> UmbralesConfig:
    umbrales = get_umbrales(get_artifacts())
    return UmbralesConfig(umbrales)


@router.put("/config/umbrales", response_model=UmbralesConfig, dependencies=[Depends(require_admin_key)])
def put_config_umbrales(config: UmbralesPutIn, x_api_key: str | None = Header(default=None)) -> UmbralesConfig:
    artifacts = get_artifacts()
    before = _snapshot_politica("umbrales")
    # acciones/notif_niveles viajan en el mismo body y se escriben junto con
    # los umbrales (MSET): cada uno se audita bajo su propio form.
    before_acciones = _snapshot_politica("acciones") if config.acciones is not None else None
    before_notif = _snapshot_politica("notificaciones") if config.notif_niveles is not None else None
    try:
        set_umbrales(
            config.umbrales.as_dict(),
            artifacts.config["regla_piso"]["nivel_minimo"],
            get_umbrales(artifacts),
            acciones=config.acciones,
            notif_niveles=config.notif_niveles,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _auditar("umbrales", before, x_api_key)
    if config.acciones is not None:
        _auditar("acciones", before_acciones, x_api_key)
    if config.notif_niveles is not None:
        _auditar("notificaciones", before_notif, x_api_key)
    return config.umbrales


@router.get("/config/acciones", response_model=AccionesConfig, dependencies=[Depends(require_api_key)])
def get_config_acciones() -> AccionesConfig:
    return AccionesConfig(get_acciones())


@router.put("/config/acciones", response_model=AccionesConfig, dependencies=[Depends(require_admin_key)])
def put_config_acciones(config: AccionesConfig, x_api_key: str | None = Header(default=None)) -> AccionesConfig:
    before = _snapshot_politica("acciones")
    try:
        set_acciones(config.as_dict(), get_umbrales(get_artifacts()))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _auditar("acciones", before, x_api_key)
    return config


@router.get("/config/reentrenamiento", response_model=ReentrenamientoConfig, dependencies=[Depends(require_api_key)])
def get_config_reentrenamiento() -> ReentrenamientoConfig:
    return ReentrenamientoConfig(
        periodo_dias=get_periodo_reentrenamiento(),
        reentrenamiento_automatico=get_reentrenamiento_automatico(),
        ventana_horaria=get_ventana_horaria(),
    )


@router.put("/config/reentrenamiento", response_model=ReentrenamientoConfig, dependencies=[Depends(require_admin_key)])
def put_config_reentrenamiento(
    config: ReentrenamientoConfig, x_api_key: str | None = Header(default=None)
) -> ReentrenamientoConfig:
    """Persiste periodicidad, ventana horaria (RF-18) y el flag
    reentrenamiento_automatico (RF-20). Con el flag en True, el loop
    periodico de app.scoring.reentrenamiento_scheduler puede disparar el
    pipeline sola: ver el docstring de config_store.py."""
    before = _snapshot_politica("reentrenamiento")
    automatico = config.reentrenamiento_automatico
    if automatico is None:
        automatico = get_reentrenamiento_automatico()
    try:
        set_reentrenamiento(config.periodo_dias, automatico, config.ventana_horaria)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _auditar("reentrenamiento", before, x_api_key)
    return ReentrenamientoConfig(
        periodo_dias=config.periodo_dias,
        reentrenamiento_automatico=automatico,
        ventana_horaria=config.ventana_horaria,
    )


@router.post(
    "/config/reentrenamiento-log",
    response_model=ReentrenamientoLogEntryIn,
    dependencies=[Depends(require_admin_key)],
)
def post_reentrenamiento_log(entrada: ReentrenamientoLogEntryIn) -> ReentrenamientoLogEntryIn:
    """RF-22: registra a mano un reentrenamiento ya corrido (notebooks
    Fase4-6). Best-effort: si Postgres no responde, no rompe el flujo (ver
    `write_reentrenamiento_log`)."""
    write_reentrenamiento_log(entrada.fecha, entrada.cantidad_eventos, entrada.variacion_metrica, entrada.actor)
    return entrada


@router.get(
    "/config/reentrenamiento-log",
    response_model=ReentrenamientoLogListOut,
    dependencies=[Depends(require_api_key)],
)
def get_reentrenamiento_log(limit: int = 50) -> ReentrenamientoLogListOut:
    limit = max(1, min(limit, 200))
    rows, postgres_ok = _con_fallback_postgres(list_reentrenamiento_log, limit, default=[])
    items = [
        ReentrenamientoLogEntryOut(
            fecha=row["fecha"].isoformat(),
            cantidad_eventos=row["cantidad_eventos"],
            variacion_metrica=row["variacion_metrica"],
            actor=row["actor"],
            timestamp=_fecha_str(row["created_at"]),
        )
        for row in rows
    ]
    return ReentrenamientoLogListOut(items=items, postgres_ok=postgres_ok)


@router.get(
    "/config/drift-alerts",
    response_model=DriftAlertListOut,
    dependencies=[Depends(require_api_key)],
)
def get_drift_alerts(limit: int = 50) -> DriftAlertListOut:
    """Fase 2b: lectura de los drift alerts que la API escribe internamente
    (drift_service.check_and_rotate_anchor + history_store.write_drift_
    alerts). Solo lectura -- no existe un POST, nadie carga estas filas a
    mano."""
    limit = max(1, min(limit, 200))
    rows, postgres_ok = _con_fallback_postgres(list_drift_alerts, limit, default=[])
    items = [
        DriftAlertOut(
            uid=row["uid"],
            fecha=row["fecha"].isoformat(),
            lado=row["lado"],
            features=row["features"],
            corrimiento_max=row["corrimiento_max"],
            timestamp=_fecha_str(row["created_at"]),
        )
        for row in rows
    ]
    return DriftAlertListOut(items=items, postgres_ok=postgres_ok)


@router.get("/config/eventos", response_model=EventosConfig, dependencies=[Depends(require_api_key)])
def get_config_eventos() -> EventosConfig:
    return EventosConfig(limite=get_eventos_recientes_limite())


@router.put("/config/eventos", response_model=EventosConfig, dependencies=[Depends(require_admin_key)])
def put_config_eventos(config: EventosConfig) -> EventosConfig:
    """Persiste el limite deseado de `scoring:{uid}:eventos` (RF-09). Solo
    afecta el proximo LTRIM (ver config_store.py); no reescribe listas ya
    truncadas con el limite anterior."""
    try:
        set_eventos_recientes_limite(config.limite)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return EventosConfig(limite=config.limite)


@router.get("/config/aprendizaje", response_model=AprendizajeConfig, dependencies=[Depends(require_api_key)])
def get_config_aprendizaje() -> AprendizajeConfig:
    return AprendizajeConfig(umbral_usuario_nuevo_total_events=get_umbral_aprendizaje())


@router.put("/config/aprendizaje", response_model=AprendizajeConfig, dependencies=[Depends(require_admin_key)])
def put_config_aprendizaje(
    config: AprendizajeConfig, x_api_key: str | None = Header(default=None)
) -> AprendizajeConfig:
    """RF-24/25: umbral de eventos que define "usuario en aprendizaje"
    (CU-04). Efecto real desde el proximo evento evaluado (hybrid_service lee
    este valor por evento, no cachea nada)."""
    before = _snapshot_politica("aprendizaje")
    try:
        set_umbral_aprendizaje(config.umbral_usuario_nuevo_total_events)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _auditar("aprendizaje", before, x_api_key)
    return AprendizajeConfig(umbral_usuario_nuevo_total_events=config.umbral_usuario_nuevo_total_events)


def _iam_config_out() -> IAMConfig:
    items = get_iam_config()
    # Sin config guardada se muestran los proveedores que activa IAM_PROVIDER
    # (p. ej. el Keycloak de la EC2): "ya desplegado", sin escribir en el Redis compartido.
    mostrar = items or iam_providers.proveedores_entorno()
    return IAMConfig(
        proveedores=[
            IAMProveedorItem(**i, secret_definido=bool(i["secret_env"] and os.getenv(i["secret_env"])))
            for i in mostrar
        ],
        origen="redis" if items else "entorno",
        iam_provider_env=iam_providers.IAM_PROVIDER,
    )


@router.get("/config/iam", response_model=IAMConfig, dependencies=[Depends(require_api_key)])
def get_config_iam() -> IAMConfig:
    return _iam_config_out()


@router.put("/config/iam", response_model=IAMConfig, dependencies=[Depends(require_admin_key)])
def put_config_iam(config: IAMConfig, x_api_key: str | None = Header(default=None)) -> IAMConfig:
    """Cadena de proveedores de IAM administrable en caliente. Lista vacia =
    volver a `IAM_PROVIDER` del entorno. Aplica desde el proximo evento
    (reset_provider); el cache de rol/departamento por uid (30 min) no se
    invalida."""
    before = _snapshot_politica("iam")
    try:
        set_iam_config([p.model_dump(exclude={"secret_definido"}) for p in config.proveedores])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    iam_providers.reset_provider()
    _auditar("iam", before, x_api_key)
    return _iam_config_out()


@router.post("/config/iam/probar", response_model=IAMProbarOut, dependencies=[Depends(require_admin_key)])
def post_config_iam_probar() -> IAMProbarOut:
    """Prueba de conexion de cada proveedor activo (no escribe nada)."""
    if not iam_providers.iam_habilitado():
        raise HTTPException(status_code=400, detail="No hay ningun proveedor de IAM configurado (IAM_PROVIDER=none).")
    return IAMProbarOut(resultados=probar_proveedores())


@router.get("/config/cuentas_servicio", response_model=CuentasServicioConfig, dependencies=[Depends(require_api_key)])
def get_config_cuentas_servicio() -> CuentasServicioConfig:
    return CuentasServicioConfig(cuentas=get_cuentas_servicio())


@router.put("/config/cuentas_servicio", response_model=CuentasServicioConfig, dependencies=[Depends(require_admin_key)])
def put_config_cuentas_servicio(
    config: CuentasServicioConfig, x_api_key: str | None = Header(default=None)
) -> CuentasServicioConfig:
    """3b: aplica desde el proximo evento (hybrid_service lee la lista por evento, con el cache de config_store)."""
    before = _snapshot_politica("cuentas_servicio")
    try:
        set_cuentas_servicio([c.model_dump() for c in config.cuentas])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _auditar("cuentas_servicio", before, x_api_key)
    return CuentasServicioConfig(cuentas=get_cuentas_servicio())


@router.get("/config/notificaciones", response_model=NotificacionesConfig, dependencies=[Depends(require_api_key)])
def get_config_notificaciones() -> NotificacionesConfig:
    return NotificacionesConfig(emails_admin=get_emails_admin(), notif_niveles=get_notif_niveles())


@router.put("/config/notificaciones", response_model=NotificacionesConfig, dependencies=[Depends(require_admin_key)])
def put_config_notificaciones(
    config: NotificacionesConfig, x_api_key: str | None = Header(default=None)
) -> NotificacionesConfig:
    before = _snapshot_politica("notificaciones")
    try:
        set_notificaciones(config.emails_admin, config.notif_niveles, get_umbrales(get_artifacts()))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _auditar("notificaciones", before, x_api_key)
    return NotificacionesConfig(emails_admin=config.emails_admin, notif_niveles=config.notif_niveles)


@router.get("/config/auditoria", response_model=AuditoriaListOut, dependencies=[Depends(require_api_key)])
def get_config_auditoria(limit: int = 50) -> AuditoriaListOut:
    limit = max(1, min(limit, 200))
    rows, postgres_ok = _con_fallback_postgres(list_audit_entries, limit, default=[])
    items = [
        AuditoriaEntryOut(
            form=row["form"],
            actor=row["actor"],
            before=row["before_json"],
            after=row["after_json"],
            timestamp=_fecha_str(row["created_at"]),
        )
        for row in rows
    ]
    return AuditoriaListOut(items=items, postgres_ok=postgres_ok)


def _chequear_artefactos_y_redis() -> tuple[bool, dict[str, bool], bool]:
    """Chequeos compartidos por /health y /health/ready: artefactos en memoria
    y en disco, y ping a Redis. Devuelve (artefactos_cargados, detalle, redis_ok)."""
    detalle: dict[str, bool] = {}
    artefactos_cargados = True
    try:
        artifacts = get_artifacts()
        detalle["isolation_forest"] = artifacts.isolation_forest is not None and ARTIFACT_PATHS["isolation_forest"].exists()
        detalle["scaler_isoforest"] = artifacts.scaler_isoforest is not None and ARTIFACT_PATHS["scaler_isoforest"].exists()
        con_lstm = artifacts.markov is None and artifacts.nudos_iso is None  # sin LSTM no se exigen sus artefactos
        if con_lstm:
            detalle["lstm_autoencoder"] = artifacts.lstm_autoencoder is not None and ARTIFACT_PATHS["lstm_autoencoder"].exists()
            detalle["scaler_lstm"] = artifacts.scaler_lstm is not None and ARTIFACT_PATHS["scaler_lstm"].exists()
        detalle["type_encoding"] = bool(artifacts.type_encoding) and ARTIFACT_PATHS["type_encoding"].exists()
        if con_lstm:
            detalle["lstm_threshold"] = artifacts.lstm_threshold is not None and ARTIFACT_PATHS["lstm_threshold"].exists()
        detalle["config_score_hibrido"] = bool(artifacts.config) and ARTIFACT_PATHS["config_score_hibrido"].exists()
        detalle["train_references"] = (
            len(artifacts.iso_train_reference) > 0
            and ARTIFACT_PATHS["iso_train_reference"].exists()
            and (not con_lstm or (len(artifacts.lstm_user_mean_error_train_reference) > 0
                                  and ARTIFACT_PATHS["lstm_user_mean_error_train_reference"].exists()))
        )
    except RuntimeError:
        artefactos_cargados = False

    try:
        get_redis_client().ping()
        redis_ok = True
    except redis.exceptions.RedisError:
        redis_ok = False
        contar_error_redis()
    return artefactos_cargados, detalle, redis_ok


def _es_sano(artefactos_cargados: bool, redis_ok: bool) -> bool:
    """Criterio unico de healthy/degraded (/health) y ready/not_ready
    (/health/ready). Postgres y SCORING_FAKE_REDIS no participan, a
    proposito."""
    return artefactos_cargados and redis_ok


@router.get("/health", response_model=HealthStatus)
def health() -> HealthStatus:
    artefactos_cargados, detalle, redis_ok = _chequear_artefactos_y_redis()
    redis_modo = "fake" if fake_redis_activo() else "real"

    postgres_configurado_flag = postgres_configurado()
    _, postgres_ok = _con_fallback_postgres(list_historial_uids, limit=1, default=None)
    total_eventos_crudos, _ = _con_fallback_postgres(estimar_eventos_crudos, default=None)

    status = "healthy" if _es_sano(artefactos_cargados, redis_ok) else "degraded"
    return HealthStatus(
        status=status,
        artefactos_cargados=artefactos_cargados,
        redis_ok=redis_ok,
        redis_modo=redis_modo,
        postgres_configurado=postgres_configurado_flag,
        postgres_ok=postgres_ok,
        detalle=detalle,
        total_eventos_crudos=total_eventos_crudos,
        errores_redis_total=get_errores_redis_total(),
        errores_postgres_total=get_errores_postgres_total(),
    )


@router.get("/health/ready", response_model=ReadinessStatus)
def health_ready(response: Response) -> ReadinessStatus:
    """Readiness probe para orquestadores (ALB/ECS), que deciden por status
    code: 503 cuando /health diria "degraded". Endpoint separado en vez de
    cambiar /health porque los 3 callers de /health (dashboard, demo_narracion.py,
    ensayo_carga_pool_hash_chain.py) tratan un no-2xx como error y perderian
    justo el detalle del estado degradado. Sin auth por el
    mismo motivo que /health (un health check de ALB no manda headers custom)
    y sin queries a Postgres para que el probe sea barato."""
    artefactos_cargados, _, redis_ok = _chequear_artefactos_y_redis()
    ready = _es_sano(artefactos_cargados, redis_ok)
    if not ready:
        response.status_code = 503
    return ReadinessStatus(
        status="ready" if ready else "not_ready",
        artefactos_cargados=artefactos_cargados,
        redis_ok=redis_ok,
    )


@router.get("/health/metrics", response_model=HealthMetrics, dependencies=[Depends(require_api_key)])
def health_metrics() -> HealthMetrics:
    """RF 2.5: latencia de process_event(), no poleado por el dashboard (ver
    HealthMetrics) -- mismo tier de
    auth (require_api_key) que el resto de endpoints GET de solo lectura/
    diagnostico del proyecto (/config/auditoria, /config/drift-alerts,
    /usuarios, etc.); /health es la unica excepcion sin auth hoy, no el
    patron a replicar para un endpoint nuevo."""
    return HealthMetrics(**obtener_metricas_latencia_scoring())


# --- Login del dashboard (token de sesion a partir de user/pass) ---


@router.post("/auth/login", response_model=LoginOut)
def login(credentials: LoginIn) -> LoginOut:
    """Login hardcodeado (2 usuarios en memoria, ver `authenticate` en auth.py)
    para desarrollo/demo del PFI. No es un sistema de usuarios real: sin base
    de datos, sin hashing fuerte, sin gestión de altas/bajas. Producción
    necesitaría reemplazar esto por un store real. Devuelve un token de
    sesion opaco (8 h, ver `crear_sesion` en auth.py), nunca la key fija del
    tier: el cliente lo manda como X-API-Key igual que antes."""
    if login_bloqueado(credentials.username):
        raise HTTPException(status_code=429, detail="Demasiados intentos fallidos: probar de nuevo en unos minutos")
    role = authenticate(credentials.username, credentials.password)
    if role is None:
        registrar_fallo_login(credentials.username)
        raise HTTPException(status_code=401, detail="Usuario o contraseña inválidos")
    limpiar_fallos_login(credentials.username)
    return LoginOut(role=role, api_key=crear_sesion(role))


@router.post("/auth/logout", status_code=204)
def logout(x_api_key: str | None = Header(default=None)) -> Response:
    """Invalida el token de sesion del header. 204 siempre: borrar un token
    inexistente o una key fija no tiene efecto (la key fija no vive en
    scoring:session:)."""
    if x_api_key:
        cerrar_sesion(x_api_key)
    return Response(status_code=204)

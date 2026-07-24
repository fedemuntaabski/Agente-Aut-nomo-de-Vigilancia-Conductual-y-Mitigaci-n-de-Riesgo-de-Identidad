"""Endpoints de la API de scoring en tiempo real (Fase 7)."""
from __future__ import annotations

import redis
from fastapi import APIRouter, Depends, HTTPException

from app.scoring.artifacts import get_artifacts
from app.scoring.auth import require_admin_key, require_api_key
from app.scoring.config_store import get_umbrales, set_umbrales
from app.scoring.history_store import get_historial
from app.scoring.hybrid_service import process_event
from app.scoring.redis_state import get_redis_client, list_uids, load_state, reset_state
from app.scoring.schemas import (
    EventoIn,
    EventoScoreOut,
    HealthStatus,
    HistorialScoreItem,
    HistorialScoresOut,
    ResetOut,
    UmbralesConfig,
    UsuarioResumen,
    UsuariosListOut,
)

router = APIRouter()


@router.post("/eventos", response_model=EventoScoreOut, dependencies=[Depends(require_admin_key)])
def post_evento(evento: EventoIn) -> EventoScoreOut:
    artifacts = get_artifacts()
    result = process_event(evento.uid, evento.model_dump(), artifacts)
    return EventoScoreOut(**result)


@router.get("/usuarios/{uid}/score", response_model=EventoScoreOut, dependencies=[Depends(require_api_key)])
def get_score(uid: str) -> EventoScoreOut:
    state = load_state(uid)
    if state.last_cobertura is None:
        raise HTTPException(status_code=404, detail=f"No hay eventos registrados para uid={uid!r}")
    return EventoScoreOut(
        uid=uid,
        risk_score_hibrido=state.last_risk_score_hibrido,
        nivel_sugerido=state.last_nivel_sugerido,
        cobertura=state.last_cobertura,
        accion_sugerida=state.last_accion_sugerida,
    )


@router.post("/usuarios/{uid}/reset", response_model=ResetOut, dependencies=[Depends(require_admin_key)])
def reset_usuario(uid: str) -> ResetOut:
    reset_state(uid)
    return ResetOut(uid=uid, reset=True)


@router.get("/usuarios/{uid}/historial", response_model=HistorialScoresOut, dependencies=[Depends(require_api_key)])
def get_historial_usuario(
    uid: str, desde: str | None = None, hasta: str | None = None, limit: int = 90
) -> HistorialScoresOut:
    limit = max(1, min(limit, 365))
    rows = get_historial(uid, desde=desde, hasta=hasta, limit=limit)
    items = [
        HistorialScoreItem(
            fecha=row["fecha"].isoformat() if hasattr(row["fecha"], "isoformat") else row["fecha"],
            risk_score_hibrido=row["risk_score_hibrido"],
            nivel_sugerido=row["nivel_sugerido"],
            cobertura=row["cobertura"],
            accion_sugerida=row["accion_sugerida"],
        )
        for row in rows
    ]
    return HistorialScoresOut(uid=uid, items=items)


@router.get("/usuarios", response_model=UsuariosListOut, dependencies=[Depends(require_api_key)])
def list_usuarios(limit: int = 50, offset: int = 0) -> UsuariosListOut:
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    all_uids = sorted(list_uids())
    page = all_uids[offset : offset + limit]
    items = []
    for uid in page:
        state = load_state(uid)
        items.append(
            UsuarioResumen(
                uid=uid,
                risk_score_hibrido=state.last_risk_score_hibrido,
                nivel_sugerido=state.last_nivel_sugerido,
                cobertura=state.last_cobertura or "sin_score",
                ultima_actividad=state.continuity.last_time,
            )
        )
    return UsuariosListOut(items=items, total=len(all_uids), limit=limit, offset=offset)


@router.get("/config/umbrales", response_model=UmbralesConfig, dependencies=[Depends(require_api_key)])
def get_config_umbrales() -> UmbralesConfig:
    umbrales = get_umbrales(get_artifacts())
    return UmbralesConfig(**umbrales)


@router.put("/config/umbrales", response_model=UmbralesConfig, dependencies=[Depends(require_api_key)])
def put_config_umbrales(config: UmbralesConfig) -> UmbralesConfig:
    try:
        set_umbrales(config.as_dict())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return config


@router.get("/health", response_model=HealthStatus)
def health() -> HealthStatus:
    detalle: dict[str, bool] = {}
    artefactos_cargados = True
    try:
        artifacts = get_artifacts()
        detalle["isolation_forest"] = artifacts.isolation_forest is not None
        detalle["scaler_isoforest"] = artifacts.scaler_isoforest is not None
        detalle["lstm_autoencoder"] = artifacts.lstm_autoencoder is not None
        detalle["scaler_lstm"] = artifacts.scaler_lstm is not None
        detalle["type_encoding"] = bool(artifacts.type_encoding)
        detalle["lstm_threshold"] = artifacts.lstm_threshold is not None
        detalle["config_score_hibrido"] = bool(artifacts.config)
        detalle["train_references"] = (
            len(artifacts.iso_train_reference) > 0 and len(artifacts.lstm_user_mean_error_train_reference) > 0
        )
    except RuntimeError:
        artefactos_cargados = False

    try:
        get_redis_client().ping()
        redis_ok = True
    except redis.exceptions.RedisError:
        redis_ok = False

    status = "healthy" if (artefactos_cargados and redis_ok) else "degraded"
    return HealthStatus(status=status, artefactos_cargados=artefactos_cargados, redis_ok=redis_ok, detalle=detalle)

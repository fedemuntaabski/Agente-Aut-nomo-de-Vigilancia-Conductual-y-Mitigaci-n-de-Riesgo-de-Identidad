"""
Ingest Routes
Endpoint para ingestar eventos de comportamiento
"""
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from datetime import datetime

from app.models.schemas import (
    EventSchema,
    IngestEventResponse,
    AlertResponse,
    AlertSeverity,
)
from app.services.supabase_service import supabase_service
from app.services.redis_service import redis_service
from app.dependencies import get_optional_user
from app.models.schemas import UserMetadata
from ueba.scoring import ueba_scorer
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ingest", tags=["ingest"])


def determine_severity(risk_score: float) -> AlertSeverity:
    """Determinar severidad de alerta basada en score
    
    Args:
        risk_score: Score entre 0-1
        
    Returns:
        AlertSeverity enum
    """
    if risk_score >= 0.9:
        return AlertSeverity.CRITICAL
    elif risk_score >= 0.7:
        return AlertSeverity.HIGH
    elif risk_score >= 0.5:
        return AlertSeverity.MEDIUM
    else:
        return AlertSeverity.LOW


@router.post("/event", response_model=IngestEventResponse)
async def ingest_event(
    event: EventSchema,
    user: Optional[UserMetadata] = Depends(get_optional_user)
) -> IngestEventResponse:
    """Ingestar un evento de comportamiento
    
    Este es el endpoint CORE del sistema UEBA.
    
    Flujo:
    1. Validar evento (Pydantic)
    2. Obtener/crear usuario en Supabase
    3. Crear sesión en Supabase
    4. Calcular risk score con UEBA
    5. Crear alerta si score > threshold
    6. Cachear resultados en Redis
    
    Args:
        event: EventSchema validado
        user: Usuario opcional desde JWT (puede ser anónimo si viene de LANL feed)
        
    Returns:
        IngestEventResponse con resultado
        
    Status Codes:
        - 200: Evento procesado exitosamente
        - 400: Evento inválido
        - 503: Servicios no disponibles
    """
    try:
        logger.info(f"📥 Ingesting event: user_id={event.user_id}, type={event.event_type}")
        
        # ========== 1. Obtener o crear usuario ==========
        user_metadata = await supabase_service.get_or_create_user(
            username=f"user_{event.user_id}",  # Placeholder username
            email=f"user{event.user_id}@localhost",  # Placeholder email
            security_level="medium"  # Default
        )
        
        if not user_metadata:
            logger.error(f"❌ Failed to create/get user {event.user_id}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not create or retrieve user",
            )
        
        # ========== 2. Crear sesión en BD ==========
        session_id = await supabase_service.create_session(
            user_id=user_metadata.id,
            ip_address=event.ip_address,
            hostname=event.hostname,
            process_name=event.process_name,
            event_type=event.event_type.value,
            source_system=event.source_system,
        )
        
        if not session_id:
            logger.error(f"❌ Failed to create session for user {user_metadata.id}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not create session",
            )
        
        logger.debug(f"✅ Session created: id={session_id}")
        
        # ========== 3. Cachear contadores en Redis ==========
        await redis_service.increment_session_count(user_metadata.id, window="hourly")
        await redis_service.increment_session_count(user_metadata.id, window="daily")
        await redis_service.add_user_ip(user_metadata.id, event.ip_address, window="daily")
        
        # ========== 4. Calcular risk score ==========
        event_dict = event.dict()
        risk_score = await ueba_scorer.compute_risk_score(
            user_metadata.id,
            event_dict
        )
        
        logger.info(f"✅ Risk score calculated: {risk_score:.3f}")
        
        # ========== 5. Crear alerta si score > threshold ==========
        alert_id = None
        alert_triggered = False
        
        if risk_score > settings.SCORE_THRESHOLD_ALERT:
            alert_triggered = True
            severity = determine_severity(risk_score)
            
            features = await ueba_scorer.extract_features(user_metadata.id, event_dict)
            reason = await ueba_scorer.generate_alert_reason(features, risk_score)
            
            alert_id = await supabase_service.create_alert(
                user_id=user_metadata.id,
                score=risk_score,
                reason=reason,
                severity=severity,
                event_ids=[session_id],
            )
            
            if alert_id:
                logger.warning(
                    f"🚨 ALERT CREATED: id={alert_id}, user={user_metadata.id}, "
                    f"score={risk_score:.3f}, severity={severity.value}"
                )
            else:
                logger.error(f"❌ Failed to create alert for user {user_metadata.id}")
        
        # ========== 6. Preparar response ==========
        response = IngestEventResponse(
            status="success",
            event_id=session_id,
            risk_score=round(risk_score, 3),
            alert_triggered=alert_triggered,
            alert_id=alert_id,
            cached=False,  # Este fue un insert fresco
        )
        
        logger.info(
            f"✅ Event ingested successfully: "
            f"event_id={session_id}, risk_score={risk_score:.3f}, "
            f"alert_triggered={alert_triggered}"
        )
        
        return response
        
    except HTTPException:
        raise
    except ValueError as e:
        logger.error(f"⚠️  Validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"❌ Error ingesting event: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Error processing event",
        )


@router.get("/user/{user_id}/risk-summary")
async def get_user_risk_summary(
    user_id: int,
    hours: int = 24,
    user: UserMetadata = Depends(get_optional_user),
) -> dict:
    """Obtener resumen de riesgo de un usuario
    
    Estadísticas de comportamiento y alertas.
    
    Args:
        user_id: ID del usuario
        hours: Últimas N horas para análisis
        
    Returns:
        Dict con resumen de riesgo
    """
    try:
        stats = await supabase_service.get_user_risk_stats(user_id, hours=hours)
        
        if not stats:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No stats found for user",
            )
        
        return {
            "user_id": user_id,
            "period_hours": hours,
            "stats": stats,
            "timestamp": datetime.utcnow().isoformat(),
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching risk summary for user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error fetching risk summary",
        )


@router.get("/health")
async def health_check() -> dict:
    """Health check endpoint
    
    Verifica que Supabase y Redis estén disponibles.
    """
    try:
        from app.config import verify_supabase_connection, verify_redis_connection
        
        supabase_ok = verify_supabase_connection()
        redis_ok = verify_redis_connection()
        
        status_code = "healthy" if (supabase_ok and redis_ok) else "degraded"
        
        return {
            "status": status_code,
            "timestamp": datetime.utcnow().isoformat(),
            "services": {
                "supabase": "ok" if supabase_ok else "error",
                "redis": "ok" if redis_ok else "error",
            },
        }
        
    except Exception as e:
        logger.error(f"Error in health check: {e}")
        return {
            "status": "error",
            "timestamp": datetime.utcnow().isoformat(),
            "services": {
                "supabase": "error",
                "redis": "error",
            },
        }


__all__ = ["router"]

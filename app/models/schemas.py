"""
Pydantic Schemas for Request/Response validation
DRY: Define once, use everywhere
"""
from pydantic import BaseModel, Field, validator
from typing import Optional, List
from datetime import datetime
from enum import Enum


# ========== Enums ==========
class EventType(str, Enum):
    """Tipos de eventos permitidos"""
    AUTH = "auth"
    PROCESS = "process"
    NETWORK = "network"
    FILE = "file"
    REGISTRY = "registry"


class AlertSeverity(str, Enum):
    """Severidad de alertas"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# ========== Event Schemas (Ingesta) ==========
class EventSchema(BaseModel):
    """Schema para eventos de ingesta
    
    Validación centralizada para todos los eventos de ingesta.
    Si actualmente recibís eventos LANL, mapear sus campos aquí.
    """
    user_id: str = Field(..., min_length=1, max_length=256)
    ip_address: str = Field(..., regex=r"^(\d{1,3}\.){3}\d{1,3}$")  # IPv4 simple
    hostname: str = Field(..., min_length=1, max_length=256)
    process_name: Optional[str] = Field(None, max_length=512)
    event_type: EventType
    timestamp: datetime
    source_system: Optional[str] = Field("lanl", max_length=128)  # Para tracking
    
    class Config:
        use_enum_values = True


# ========== User Schemas ==========
class UserMetadata(BaseModel):
    """Metadata del usuario (cacheado en Redis)"""
    id: int
    username: str
    email: str
    security_level: str  # "low", "medium", "high", "admin"
    is_active: bool
    created_at: datetime
    last_activity: Optional[datetime]


class UserResponse(BaseModel):
    """Respuesta de usuario"""
    id: int
    username: str
    email: str
    security_level: str


# ========== Alert Schemas ==========
class AlertCreateRequest(BaseModel):
    """Schema para crear alertas (interno)"""
    user_id: int
    score: float = Field(..., ge=0.0, le=1.0)  # Entre 0 y 1
    reason: str = Field(..., max_length=1024)  # Explicabilidad
    severity: AlertSeverity
    event_ids: Optional[List[int]] = None  # IDs de eventos que dispararon la alerta


class AlertResponse(BaseModel):
    """Respuesta de alerta"""
    id: int
    user_id: int
    score: float
    reason: str
    severity: AlertSeverity
    timestamp: datetime
    resolved: bool


# ========== Ingest Response ==========
class IngestEventResponse(BaseModel):
    """Respuesta tras ingestar un evento"""
    status: str = "processed"
    event_id: int
    risk_score: float
    alert_triggered: bool
    alert_id: Optional[int] = None
    cached: bool = False  # Si se cacheó en Redis


# ========== Health Check ==========
class HealthStatus(BaseModel):
    """Estado del sistema"""
    status: str  # "healthy", "degraded", "unhealthy"
    supabase: bool
    redis: bool
    timestamp: datetime


# ========== Error Responses ==========
class ErrorResponse(BaseModel):
    """Schema para errores"""
    detail: str
    status_code: int
    timestamp: datetime


__all__ = [
    "EventType",
    "AlertSeverity",
    "EventSchema",
    "UserMetadata",
    "UserResponse",
    "AlertCreateRequest",
    "AlertResponse",
    "IngestEventResponse",
    "HealthStatus",
    "ErrorResponse",
]

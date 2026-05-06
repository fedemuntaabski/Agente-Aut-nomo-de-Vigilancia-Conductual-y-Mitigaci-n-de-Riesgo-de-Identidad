"""
FastAPI Dependencies and Middleware
Inyección de dependencias para autenticación, autorización y verificación de JWT
"""
import logging
from typing import Optional
import jwt
from fastapi import Depends, HTTPException, status, Header
from app.config import settings, SUPABASE_URL, SUPABASE_KEY
from app.models.schemas import UserMetadata
from app.services.supabase_service import supabase_service
from app.services.redis_service import redis_service

logger = logging.getLogger(__name__)


# ========== JWT Verification ==========

async def verify_jwt_token(authorization: Optional[str] = Header(None)) -> dict:
    """Verificar JWT token del header Authorization
    
    Para endpoints que requieren autenticación.
    
    Args:
        authorization: Header Authorization (Bearer <token>)
        
    Returns:
        Payload del JWT decodificado
        
    Raises:
        HTTPException: Si el token es inválido o está expirado
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header missing",
        )
    
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header format. Expected: Bearer <token>",
        )
    
    token = parts[1]
    
    try:
        # Usar la clave pública de Supabase para verificar el JWT
        # En producción, sería bueno cachear la clave pública
        payload = jwt.decode(
            token,
            SUPABASE_KEY,
            algorithms=["HS256"],  # Supabase usa HS256 por defecto
        )
        return payload
        
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired",
        )
    except jwt.InvalidTokenError as e:
        logger.warning(f"Invalid token: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )


# ========== User Resolution (Cache-First Pattern) ==========

async def get_current_user(
    token_payload: dict = Depends(verify_jwt_token)
) -> UserMetadata:
    """Obtener usuario actual desde JWT payload
    
    Implementa Cache-First pattern:
    1. Intenta obtener de Redis
    2. Si no está, obtiene de Supabase
    3. Cachea en Redis
    
    Args:
        token_payload: Payload del JWT verificado
        
    Returns:
        UserMetadata del usuario autenticado
        
    Raises:
        HTTPException: Si el usuario no existe
    """
    try:
        # El JWT generado por Supabase tiene 'sub' con el usuario ID
        user_id_from_token = token_payload.get("sub")
        
        if not user_id_from_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token structure",
            )
        
        # 1. Intentar desde Redis (CACHE HIT es rápido)
        cached_user = await redis_service.get_user_metadata(user_id_from_token)
        if cached_user:
            logger.debug(f"✅ User from Redis cache: {user_id_from_token}")
            return UserMetadata(**cached_user)
        
        # 2. Cargar desde Supabase (CACHE MISS)
        user = await supabase_service.get_user_by_id(user_id_from_token)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )
        
        # 3. Cachear en Redis para próximos requests
        user_dict = user.dict()
        await redis_service.cache_user_metadata(user_id_from_token, user_dict)
        
        return user
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting current user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error fetching user information",
        )


# ========== Optional User (para endpoints públicos que pueden ser anónimos) ==========

async def get_optional_user(
    authorization: Optional[str] = Header(None)
) -> Optional[UserMetadata]:
    """Obtener usuario si está autenticado, None si no
    
    Útil para endpoints que aceptan requests anónimas o autenticadas.
    """
    if not authorization:
        return None
    
    try:
        token_payload = await verify_jwt_token(authorization)
        user = await get_current_user(token_payload)
        return user
    except HTTPException:
        return None


# ========== Authorization Checks ==========

async def require_high_security_level(
    user: UserMetadata = Depends(get_current_user)
) -> UserMetadata:
    """Dependencia que requiere security_level alto
    
    Útil para endpoints sensibles (resolver alertas, modificar config).
    """
    allowed_levels = ["high", "admin"]
    if user.security_level not in allowed_levels:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Insufficient security level. Required: {allowed_levels}",
        )
    return user


async def require_admin(
    user: UserMetadata = Depends(get_current_user)
) -> UserMetadata:
    """Dependencia que requiere rol admin"""
    if user.security_level != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required",
        )
    return user


# ========== Service Availability ==========

async def check_services_health() -> dict:
    """Verificar que todos los servicios están disponibles
    
    Útil para endpoints que requieren todas las dependencias.
    """
    from app.config import verify_supabase_connection, verify_redis_connection
    
    supabase_ok = verify_supabase_connection()
    redis_ok = verify_redis_connection()
    
    if not (supabase_ok and redis_ok):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "supabase": supabase_ok,
                "redis": redis_ok,
            },
        )
    
    return {"supabase": supabase_ok, "redis": redis_ok}


__all__ = [
    "verify_jwt_token",
    "get_current_user",
    "get_optional_user",
    "require_high_security_level",
    "require_admin",
    "check_services_health",
]

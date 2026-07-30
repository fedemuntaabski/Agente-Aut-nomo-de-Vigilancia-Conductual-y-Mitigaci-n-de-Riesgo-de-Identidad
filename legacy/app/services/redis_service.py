"""
Redis Service Layer
Cachea metadata del usuario y scores recientes para evitar saturar Supabase
"""
import logging
import json
from typing import Optional, Dict, Any
import asyncio
from app.config import redis_client, settings

logger = logging.getLogger(__name__)


class RedisService:
    """Servicio centralizado para Redis operations
    
    Patrón: DRY - Las claves y TTL se definen UNA SOLA VEZ aquí
    """
    
    # ========== Key Patterns (DRY: Define once) ==========
    
    @staticmethod
    def _user_metadata_key(user_id: int) -> str:
        """Clave para metadata del usuario"""
        return f"user:metadata:{user_id}"
    
    @staticmethod
    def _user_risk_score_key(user_id: int) -> str:
        """Clave para score reciente del usuario"""
        return f"user:score:{user_id}"
    
    @staticmethod
    def _user_session_count_key(user_id: int, window: str = "hourly") -> str:
        """Clave para contador de sesiones (ventana temporal)"""
        return f"user:sessions:{window}:{user_id}"
    
    @staticmethod
    def _user_unique_ips_key(user_id: int, window: str = "daily") -> str:
        """Clave para IPs únicas del usuario (para detectar anomalías)"""
        return f"user:unique_ips:{window}:{user_id}"
    
    # ========== User Metadata ==========
    
    @staticmethod
    async def cache_user_metadata(
        user_id: int,
        metadata: Dict[str, Any]
    ) -> bool:
        """Cachear metadata del usuario en Redis
        
        Args:
            user_id: ID del usuario
            metadata: Dict con datos del usuario
            
        Returns:
            True si se cacheó exitosamente
        """
        try:
            key = RedisService._user_metadata_key(user_id)
            loop = asyncio.get_event_loop()
            
            await loop.run_in_executor(
                None,
                lambda: redis_client.setex(
                    key,
                    settings.CACHE_TTL_USER_METADATA,
                    json.dumps(metadata)
                )
            )
            logger.debug(f"✅ User metadata cached: {key}")
            return True
            
        except Exception as e:
            logger.error(f"Error caching user metadata {user_id}: {e}")
            return False
    
    
    @staticmethod
    async def get_user_metadata(user_id: int) -> Optional[Dict[str, Any]]:
        """Obtener metadata del usuario desde Redis
        
        Returns None si no está cacheada (para hacer miss y cargar desde BD)
        """
        try:
            key = RedisService._user_metadata_key(user_id)
            loop = asyncio.get_event_loop()
            
            data = await loop.run_in_executor(None, lambda: redis_client.get(key))
            
            if data:
                logger.debug(f"✅ Cache HIT: {key}")
                return json.loads(data)
            
            logger.debug(f"⏭️  Cache MISS: {key}")
            return None
            
        except Exception as e:
            logger.error(f"Error getting user metadata {user_id}: {e}")
            return None
    
    
    @staticmethod
    async def invalidate_user_metadata(user_id: int) -> bool:
        """Invalidar cache de metadata (cuando cambia en BD)"""
        try:
            key = RedisService._user_metadata_key(user_id)
            loop = asyncio.get_event_loop()
            
            await loop.run_in_executor(None, lambda: redis_client.delete(key))
            logger.info(f"✅ User metadata cache invalidated: {key}")
            return True
            
        except Exception as e:
            logger.error(f"Error invalidating user metadata {user_id}: {e}")
            return False
    
    
    # ========== Risk Scores ==========
    
    @staticmethod
    async def cache_user_risk_score(
        user_id: int,
        score: float
    ) -> bool:
        """Cachear score de riesgo reciente del usuario
        
        Evita recalcular el score en cada evento dentro de 5 minutos.
        """
        try:
            key = RedisService._user_risk_score_key(user_id)
            loop = asyncio.get_event_loop()
            
            await loop.run_in_executor(
                None,
                lambda: redis_client.setex(
                    key,
                    settings.CACHE_TTL_USER_SCORE,
                    str(score)
                )
            )
            logger.debug(f"✅ User risk score cached: {key}={score}")
            return True
            
        except Exception as e:
            logger.error(f"Error caching risk score for user {user_id}: {e}")
            return False
    
    
    @staticmethod
    async def get_user_risk_score(user_id: int) -> Optional[float]:
        """Obtener score cacheado del usuario
        
        Returns None si no está cacheado o está expirado.
        """
        try:
            key = RedisService._user_risk_score_key(user_id)
            loop = asyncio.get_event_loop()
            
            score = await loop.run_in_executor(None, lambda: redis_client.get(key))
            
            if score:
                logger.debug(f"✅ Cache HIT: {key}={score}")
                return float(score)
            
            logger.debug(f"⏭️  Cache MISS: {key}")
            return None
            
        except Exception as e:
            logger.error(f"Error getting risk score for user {user_id}: {e}")
            return None
    
    
    # ========== Session Counting (para frecuencia de eventos) ==========
    
    @staticmethod
    async def increment_session_count(
        user_id: int,
        window: str = "hourly"
    ) -> int:
        """Incrementar contador de sesiones en ventana temporal
        
        Útil para detectar ráfagas de actividad anómala.
        
        Args:
            user_id: ID del usuario
            window: "hourly" (TTL 1h) o "daily" (TTL 24h)
            
        Returns:
            Nuevo contador
        """
        try:
            key = RedisService._user_session_count_key(user_id, window)
            ttl = (
                settings.CACHE_TTL_USER_METADATA
                if window == "hourly"
                else settings.CACHE_TTL_USER_METADATA * 24
            )
            
            loop = asyncio.get_event_loop()
            count = await loop.run_in_executor(
                None,
                lambda: redis_client.incr(key)
            )
            
            # Set TTL si es la primera vez
            if count == 1:
                await loop.run_in_executor(
                    None,
                    lambda: redis_client.expire(key, ttl)
                )
            
            logger.debug(f"Session count ({window}): {key}={count}")
            return count
            
        except Exception as e:
            logger.error(f"Error incrementing session count for user {user_id}: {e}")
            return 0
    
    
    @staticmethod
    async def get_session_count(
        user_id: int,
        window: str = "hourly"
    ) -> int:
        """Obtener contador de sesiones en ventana temporal"""
        try:
            key = RedisService._user_session_count_key(user_id, window)
            loop = asyncio.get_event_loop()
            
            count = await loop.run_in_executor(None, lambda: redis_client.get(key))
            return int(count) if count else 0
            
        except Exception as e:
            logger.error(f"Error getting session count for user {user_id}: {e}")
            return 0
    
    
    # ========== IP Tracking (para análisis de anomalías) ==========
    
    @staticmethod
    async def add_user_ip(
        user_id: int,
        ip_address: str,
        window: str = "daily"
    ) -> int:
        """Agregar IP del usuario a un set (para IPs únicas)
        
        Útil para detectar conexiones desde IPs nuevas.
        """
        try:
            key = RedisService._user_unique_ips_key(user_id, window)
            ttl = (
                settings.CACHE_TTL_USER_METADATA
                if window == "daily"
                else settings.CACHE_TTL_USER_METADATA * 7
            )
            
            loop = asyncio.get_event_loop()
            
            # Agregar a set
            unique_count = await loop.run_in_executor(
                None,
                lambda: redis_client.sadd(key, ip_address)
            )
            
            # Set TTL si es el primer IP
            if unique_count == 1:
                await loop.run_in_executor(
                    None,
                    lambda: redis_client.expire(key, ttl)
                )
            
            total_ips = await loop.run_in_executor(
                None,
                lambda: redis_client.scard(key)
            )
            
            logger.debug(f"IP track ({window}): {key} has {total_ips} unique IPs")
            return total_ips
            
        except Exception as e:
            logger.error(f"Error tracking IP for user {user_id}: {e}")
            return 0
    
    
    @staticmethod
    async def get_user_unique_ips(
        user_id: int,
        window: str = "daily"
    ) -> set:
        """Obtener IPs únicas del usuario en ventana"""
        try:
            key = RedisService._user_unique_ips_key(user_id, window)
            loop = asyncio.get_event_loop()
            
            ips = await loop.run_in_executor(
                None,
                lambda: redis_client.smembers(key)
            )
            return ips or set()
            
        except Exception as e:
            logger.error(f"Error getting unique IPs for user {user_id}: {e}")
            return set()
    
    
    # ========== Health Check ==========
    
    @staticmethod
    async def health_check() -> bool:
        """Verificar que Redis está disponible"""
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, lambda: redis_client.ping())
            return True
        except Exception as e:
            logger.error(f"Redis health check failed: {e}")
            return False


# Singleton instance
redis_service = RedisService()

__all__ = ["redis_service", "RedisService"]

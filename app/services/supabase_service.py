"""
Supabase Service Layer
Encapsula toda la lógica de base de datos
DRY: Funciones reutilizables para CRUD operations
"""
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
import asyncio
from app.config import supabase_client
from app.models.schemas import UserMetadata, AlertSeverity

logger = logging.getLogger(__name__)


class SupabaseService:
    """Servicio centralizado para operaciones con Supabase
    
    Todos los métodos son async-compatible usando asyncio.to_thread
    para no bloquear el event loop de FastAPI.
    """
    
    # ========== Users ==========
    
    @staticmethod
    async def get_user_by_id(user_id: int) -> Optional[UserMetadata]:
        """Obtener usuario por ID
        
        Args:
            user_id: ID del usuario
            
        Returns:
            UserMetadata o None si no existe
        """
        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: supabase_client.table("users")
                .select("*")
                .eq("id", user_id)
                .single()
                .execute()
            )
            
            if response.data:
                return UserMetadata(**response.data)
            return None
            
        except Exception as e:
            logger.error(f"Error fetching user {user_id}: {e}")
            return None
    
    
    @staticmethod
    async def get_user_by_username(username: str) -> Optional[UserMetadata]:
        """Obtener usuario por username (para búsquedas)"""
        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: supabase_client.table("users")
                .select("*")
                .eq("username", username)
                .single()
                .execute()
            )
            
            if response.data:
                return UserMetadata(**response.data)
            return None
            
        except Exception as e:
            logger.error(f"Error fetching user {username}: {e}")
            return None
    
    
    @staticmethod
    async def get_or_create_user(
        username: str,
        email: str,
        security_level: str = "low"
    ) -> Optional[UserMetadata]:
        """Obtener usuario o crearlo si no existe
        
        Útil para el primer evento de un usuario nuevo.
        """
        try:
            # Intentar obtener
            user = await SupabaseService.get_user_by_username(username)
            if user:
                return user
            
            # Crear si no existe
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: supabase_client.table("users")
                .insert({
                    "username": username,
                    "email": email,
                    "security_level": security_level,
                    "is_active": True,
                    "created_at": datetime.utcnow().isoformat(),
                })
                .execute()
            )
            
            if response.data:
                return UserMetadata(**response.data[0])
            return None
            
        except Exception as e:
            logger.error(f"Error creating user {username}: {e}")
            return None
    
    
    # ========== Sessions (Eventos) ==========
    
    @staticmethod
    async def create_session(
        user_id: int,
        ip_address: str,
        hostname: str,
        process_name: Optional[str] = None,
        event_type: str = "auth",
        source_system: str = "lanl"
    ) -> Optional[int]:
        """Crear sesión/evento en BD
        
        Args:
            user_id: ID del usuario
            ip_address: IP del evento
            hostname: Hostname del evento
            process_name: Proceso (si aplica)
            event_type: Tipo de evento
            source_system: Sistema origen (LANL, endpoint, etc.)
            
        Returns:
            ID de la sesión creada o None en error
        """
        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: supabase_client.table("sessions")
                .insert({
                    "user_id": user_id,
                    "ip_address": ip_address,
                    "hostname": hostname,
                    "process_name": process_name,
                    "event_type": event_type,
                    "source_system": source_system,
                    "start_time": datetime.utcnow().isoformat(),
                })
                .execute()
            )
            
            if response.data:
                return response.data[0].get("id")
            return None
            
        except Exception as e:
            logger.error(f"Error creating session for user {user_id}: {e}")
            return None
    
    
    @staticmethod
    async def get_user_sessions(
        user_id: int,
        hours: int = 24,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Obtener sesiones recientes de un usuario
        
        Útil para análisis de comportamiento.
        
        Args:
            user_id: ID del usuario
            hours: Últimas N horas
            limit: Máximo de sesiones
            
        Returns:
            Lista de sesiones
        """
        try:
            since = datetime.utcnow() - timedelta(hours=hours)
            
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: supabase_client.table("sessions")
                .select("*")
                .eq("user_id", user_id)
                .gte("start_time", since.isoformat())
                .order("start_time", desc=True)
                .limit(limit)
                .execute()
            )
            
            return response.data or []
            
        except Exception as e:
            logger.error(f"Error fetching sessions for user {user_id}: {e}")
            return []
    
    
    # ========== Alerts ==========
    
    @staticmethod
    async def create_alert(
        user_id: int,
        score: float,
        reason: str,
        severity: AlertSeverity,
        event_ids: Optional[List[int]] = None
    ) -> Optional[int]:
        """Crear alerta cuando score > THRESHOLD
        
        Args:
            user_id: ID del usuario
            score: Score de riesgo (0-1)
            reason: Explicabilidad de la alerta
            severity: Nivel de severidad
            event_ids: IDs de eventos relacionados
            
        Returns:
            ID de la alerta o None en error
        """
        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: supabase_client.table("alerts")
                .insert({
                    "user_id": user_id,
                    "score": score,
                    "reason": reason,
                    "severity": severity.value,
                    "event_ids": event_ids,
                    "timestamp": datetime.utcnow().isoformat(),
                    "resolved": False,
                })
                .execute()
            )
            
            if response.data:
                alert_id = response.data[0].get("id")
                logger.info(f"✅ Alert created: ID={alert_id}, user={user_id}, score={score}")
                return alert_id
            return None
            
        except Exception as e:
            logger.error(f"Error creating alert for user {user_id}: {e}")
            return None
    
    
    @staticmethod
    async def get_user_alerts(
        user_id: int,
        hours: int = 24,
        resolved: Optional[bool] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Obtener alertas de un usuario
        
        Args:
            user_id: ID del usuario
            hours: Últimas N horas
            resolved: Filtrar por estado resuelto/no resuelto
            limit: Máximo de alertas
            
        Returns:
            Lista de alertas
        """
        try:
            since = datetime.utcnow() - timedelta(hours=hours)
            
            query = (
                supabase_client.table("alerts")
                .select("*")
                .eq("user_id", user_id)
                .gte("timestamp", since.isoformat())
            )
            
            if resolved is not None:
                query = query.eq("resolved", resolved)
            
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: query.order("timestamp", desc=True)
                .limit(limit)
                .execute()
            )
            
            return response.data or []
            
        except Exception as e:
            logger.error(f"Error fetching alerts for user {user_id}: {e}")
            return []
    
    
    @staticmethod
    async def resolve_alert(alert_id: int) -> bool:
        """Marcar alerta como resuelta
        
        Args:
            alert_id: ID de la alerta
            
        Returns:
            True si se resolvió, False en error
        """
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: supabase_client.table("alerts")
                .update({"resolved": True})
                .eq("id", alert_id)
                .execute()
            )
            logger.info(f"✅ Alert {alert_id} marked as resolved")
            return True
            
        except Exception as e:
            logger.error(f"Error resolving alert {alert_id}: {e}")
            return False
    
    
    # ========== Statistics / Analytics ==========
    
    @staticmethod
    async def get_user_risk_stats(user_id: int, hours: int = 24) -> Dict[str, Any]:
        """Obtener estadísticas de riesgo de un usuario
        
        Útil para dashboards y análisis.
        
        Args:
            user_id: ID del usuario
            hours: Últimas N horas
            
        Returns:
            Dict con estadísticas
        """
        try:
            since = datetime.utcnow() - timedelta(hours=hours)
            
            # Alertas
            loop = asyncio.get_event_loop()
            alerts = await loop.run_in_executor(
                None,
                lambda: supabase_client.table("alerts")
                .select("score, severity")
                .eq("user_id", user_id)
                .gte("timestamp", since.isoformat())
                .execute()
            )
            
            # Sesiones
            sessions = await loop.run_in_executor(
                None,
                lambda: supabase_client.table("sessions")
                .select("id")
                .eq("user_id", user_id)
                .gte("start_time", since.isoformat())
                .execute()
            )
            
            alert_data = alerts.data or []
            session_data = sessions.data or []
            
            avg_score = (
                sum(a["score"] for a in alert_data) / len(alert_data)
                if alert_data else 0.0
            )
            
            return {
                "total_alerts": len(alert_data),
                "total_sessions": len(session_data),
                "avg_risk_score": round(avg_score, 3),
                "high_alerts": len([a for a in alert_data if a["severity"] == "high"]),
                "critical_alerts": len([a for a in alert_data if a["severity"] == "critical"]),
            }
            
        except Exception as e:
            logger.error(f"Error fetching stats for user {user_id}: {e}")
            return {}


# Singleton instance
supabase_service = SupabaseService()

__all__ = ["supabase_service", "SupabaseService"]

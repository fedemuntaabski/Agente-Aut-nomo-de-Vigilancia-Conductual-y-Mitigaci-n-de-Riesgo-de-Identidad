"""
UEBA Scoring Engine
Calcula score de riesgo using Isolation Forest
"""
import logging
from typing import List, Dict, Any, Optional
import numpy as np
from sklearn.ensemble import IsolationForest
from datetime import datetime, timedelta
import asyncio
from app.config import settings
from app.services.supabase_service import supabase_service
from app.services.redis_service import redis_service

logger = logging.getLogger(__name__)


class UEBAScorer:
    """Motor de scoring de comportamiento basado en Isolation Forest
    
    Detecta anomalías en patrones de usuario:
    - Frecuencia de sesiones
    - IPs nuevas
    - Horarios inusuales
    - Tipos de evento anómalos
    """
    
    def __init__(self):
        """Inicializar el modelo"""
        self.contamination = settings.ISOLATION_FOREST_CONTAMINATION
        self.model = IsolationForest(
            contamination=self.contamination,
            random_state=42,
            n_estimators=100,
        )
        logger.info(f"✅ UEBA Scorer initialized with contamination={self.contamination}")
    
    
    @staticmethod
    async def extract_features(
        user_id: int,
        current_event: Dict[str, Any],
        lookback_hours: int = 24
    ) -> Dict[str, float]:
        """Extraer features del usuario para scoring
        
        Features extraídas:
        - session_count: Sesiones en últimas N horas
        - unique_ips: IPs únicas
        - event_rate: Eventos por hora
        - time_of_day_score: Anomalía horaria
        - ip_novelty: IP es nueva para el usuario
        - process_novelty: Proceso nuevo
        
        Args:
            user_id: ID del usuario
            current_event: Evento actual que se está procesando
            lookback_hours: Horas de lookback para análisis
            
        Returns:
            Dict con features normalizados (0-1)
        """
        try:
            # Obtener sesiones recientes
            sessions = await supabase_service.get_user_sessions(
                user_id,
                hours=lookback_hours,
                limit=1000
            )
            
            # 1. Session Count Feature
            session_count = len(sessions)
            session_rate = session_count / max(lookback_hours, 1)  # Sesiones/hora
            session_feature = min(session_rate / 10.0, 1.0)  # Normalizar
            
            # 2. Unique IPs Feature
            ips_in_window = {s["ip_address"] for s in sessions}
            unique_ips_count = len(ips_in_window)
            unique_ips_feature = min(unique_ips_count / 5.0, 1.0)  # Normalizar
            
            # 3. IP Novelty (¿es una IP nueva?)
            historical_ips = await redis_service.get_user_unique_ips(
                user_id,
                window="daily"
            )
            ip_novelty = 0.8 if current_event["ip_address"] not in historical_ips else 0.2
            
            # 4. Time-of-Day Feature (¿actividad a horas inusuales?)
            current_hour = datetime.utcnow().hour
            # Asumir horario de oficina 8-18
            is_business_hours = 8 <= current_hour <= 18
            time_feature = 0.1 if is_business_hours else 0.7
            
            # 5. Process Novelty
            process_name = current_event.get("process_name", "unknown")
            if process_name and sessions:
                historical_processes = {s.get("process_name") for s in sessions if s.get("process_name")}
                process_novelty = 0.7 if process_name not in historical_processes else 0.2
            else:
                process_novelty = 0.5  # Neutral si no hay data
            
            # 6. Event Rate Feature
            event_type = current_event.get("event_type", "unknown")
            event_type_count = sum(1 for s in sessions if s.get("event_type") == event_type)
            event_rate = event_type_count / max(session_count, 1)
            event_rate_feature = 1.0 - min(event_rate, 1.0)  # Invertir (menos común = más riesgo)
            
            features = {
                "session_rate": session_feature,
                "unique_ips": unique_ips_feature,
                "ip_novelty": ip_novelty,
                "time_anomaly": time_feature,
                "process_novelty": process_novelty,
                "event_rate_anomaly": event_rate_feature,
                "session_count": min(session_count / 100.0, 1.0),  # Raw count normalizado
            }
            
            logger.debug(f"Features for user {user_id}: {features}")
            return features
            
        except Exception as e:
            logger.error(f"Error extracting features for user {user_id}: {e}")
            # Retornar features neutros en caso de error
            return {
                "session_rate": 0.5,
                "unique_ips": 0.5,
                "ip_novelty": 0.5,
                "time_anomaly": 0.5,
                "process_novelty": 0.5,
                "event_rate_anomaly": 0.5,
                "session_count": 0.5,
            }
    
    
    async def compute_risk_score(
        self,
        user_id: int,
        current_event: Dict[str, Any]
    ) -> float:
        """Computar score de riesgo para un usuario
        
        Return a score entre 0 (sin riesgo) y 1 (máximo riesgo).
        
        Este es el CORE del motor UEBA.
        
        Args:
            user_id: ID del usuario
            current_event: Evento actual
            
        Returns:
            Score entre 0 y 1
        """
        try:
            # 1. Verificar cache (evitar recalcular en ventana de 5 min)
            cached_score = await redis_service.get_user_risk_score(user_id)
            if cached_score is not None:
                logger.debug(f"Using cached score for user {user_id}: {cached_score}")
                return cached_score
            
            # 2. Extraer features
            features = await self.extract_features(user_id, current_event)
            feature_vector = np.array([
                features["session_rate"],
                features["unique_ips"],
                features["ip_novelty"],
                features["time_anomaly"],
                features["process_novelty"],
                features["event_rate_anomaly"],
                features["session_count"],
            ]).reshape(1, -1)
            
            # 3. Obtener score de Isolation Forest
            # anomaly_score es entre -1 (normal) y 1 (anómalo)
            anomaly_score = self.model.score_samples(feature_vector)[0]
            
            # 4. Convertir a rango 0-1
            # anomaly_score -1 -> 0, anomaly_score 1 -> 1
            risk_score = (anomaly_score + 1) / 2.0
            risk_score = max(0.0, min(1.0, risk_score))  # Clamp 0-1
            
            # 5. Multiplicar por factores adicionales
            # Si la metadata del usuario indica "high security level", reducir score
            user_metadata = await redis_service.get_user_metadata(user_id)
            if user_metadata:
                security_level = user_metadata.get("security_level", "medium")
                if security_level == "low":
                    risk_score *= 1.2  # Aumentar riesgo
                elif security_level == "high":
                    risk_score *= 0.8  # Reducir riesgo
            
            risk_score = max(0.0, min(1.0, risk_score))  # Re-clamp
            
            logger.info(
                f"✅ Risk score computed for user {user_id}: {risk_score:.3f} "
                f"(features: {features})"
            )
            
            # 6. Cachear el score
            await redis_service.cache_user_risk_score(user_id, risk_score)
            
            return risk_score
            
        except Exception as e:
            logger.error(f"Error computing risk score for user {user_id}: {e}")
            # En caso de error, retornar score neutral
            return 0.5
    
    
    async def generate_alert_reason(
        self,
        features: Dict[str, float],
        risk_score: float
    ) -> str:
        """Generar explicabilidad (reason) para una alerta
        
        Explicar por qué se disparó la alerta (Zero Trust: transparency).
        
        Args:
            features: Dict de features extraídos
            risk_score: Score final
            
        Returns:
            String con explicación
        """
        reasons = []
        
        if features["ip_novelty"] > 0.7:
            reasons.append("New IP detected")
        
        if features["time_anomaly"] > 0.6:
            reasons.append("Activity outside business hours")
        
        if features["process_novelty"] > 0.7:
            reasons.append("New process type")
        
        if features["session_rate"] > 0.8:
            reasons.append("Unusual session frequency")
        
        if features["unique_ips"] > 0.8:
            reasons.append("High number of unique IPs")
        
        if features["event_rate_anomaly"] > 0.7:
            reasons.append("Unexpected event type pattern")
        
        reason = " | ".join(reasons) if reasons else "Behavioral anomaly detected"
        reason += f" (score: {risk_score:.2%})"
        
        return reason


# Singleton instance
ueba_scorer = UEBAScorer()

__all__ = ["ueba_scorer", "UEBAScorer"]

"""
Configuration: Supabase Client & Redis Connection
DRY principle: Singleton pattern - instanciar UNA SOLA VEZ
"""
import os
import logging
from typing import Optional
import redis
from supabase import create_client
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# ========== Supabase Configuration ==========
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_ANON_KEY")  # Para client-side
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")  # Para server-side (admin)

if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
    raise ValueError(
        "Missing SUPABASE_URL or SUPABASE_SERVICE_KEY in environment variables"
    )

# Singleton: Cliente Supabase (server-side con permisos admin)
supabase_client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)

# ========== Redis Configuration ==========
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", None)
REDIS_DB = int(os.getenv("REDIS_DB", 0))

# Singleton: Redis client
redis_client = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    password=REDIS_PASSWORD,
    db=REDIS_DB,
    decode_responses=True,
    socket_connect_timeout=5,
)

# ========== Application Configuration ==========
class Settings:
    """Configuración centralizada de la aplicación"""
    
    API_HOST = os.getenv("API_HOST", "0.0.0.0")
    API_PORT = int(os.getenv("API_PORT", 8000))
    ENVIRONMENT = os.getenv("ENVIRONMENT", "dev")
    
    # UEBA Model Parameters
    ISOLATION_FOREST_CONTAMINATION = float(
        os.getenv("ISOLATION_FOREST_CONTAMINATION", 0.05)
    )
    SCORE_THRESHOLD_ALERT = float(os.getenv("SCORE_THRESHOLD_ALERT", 0.75))
    TIME_WINDOW_SECONDS = int(os.getenv("TIME_WINDOW_SECONDS", 3600))
    
    # Redis Cache TTL (segundos)
    CACHE_TTL_USER_METADATA = 3600  # 1 hora
    CACHE_TTL_USER_SCORE = 300      # 5 minutos
    CACHE_TTL_SESSION = 1800        # 30 minutos
    
    # Base de datos
    SUPABASE_URL = SUPABASE_URL
    SUPABASE_KEY = SUPABASE_KEY
    
    # Data Injection
    INJECTOR_RATE = int(os.getenv("INJECTOR_RATE", 10))
    LANL_DATA_PATH = os.getenv("LANL_DATA_PATH", "data/lanl/dataset.gz")
    

settings = Settings()


def verify_redis_connection() -> bool:
    """Verificar que Redis está disponible"""
    try:
        redis_client.ping()
        logger.info("✅ Redis connection established")
        return True
    except Exception as e:
        logger.error(f"❌ Redis connection failed: {e}")
        return False


def verify_supabase_connection() -> bool:
    """Verificar que Supabase está disponible"""
    try:
        # Query simple para verificar conexión
        response = supabase_client.table("users").select("id").limit(1).execute()
        logger.info("✅ Supabase connection established")
        return True
    except Exception as e:
        logger.error(f"❌ Supabase connection failed: {e}")
        return False


__all__ = [
    "supabase_client",
    "redis_client",
    "settings",
    "verify_redis_connection",
    "verify_supabase_connection",
]

"""
FastAPI Application Factory
Punto de entrada principal de la aplicación UEBA
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from datetime import datetime

from app.config import settings, verify_supabase_connection, verify_redis_connection
from app.routes.ingest import router as ingest_router
from app.models.schemas import HealthStatus

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan events (startup/shutdown)"""
    
    # ========== STARTUP ==========
    logger.info("🚀 Starting FastAPI application...")
    
    # Verificar servicios
    supabase_ok = verify_supabase_connection()
    redis_ok = verify_redis_connection()
    
    if not (supabase_ok and redis_ok):
        logger.error("❌ Required services not available!")
        if not supabase_ok:
            logger.error("   - Supabase: FAILED")
        if not redis_ok:
            logger.error("   - Redis: FAILED")
    else:
        logger.info("✅ All services verified")
    
    logger.info(f"📝 Running in {settings.ENVIRONMENT} environment")
    logger.info(f"🤖 Isolation Forest contamination: {settings.ISOLATION_FOREST_CONTAMINATION}")
    logger.info(f"⚠️  Alert threshold: {settings.SCORE_THRESHOLD_ALERT}")
    
    yield  # App runs here
    
    # ========== SHUTDOWN ==========
    logger.info("🛑 Shutting down FastAPI application...")
    # Cleanup logic (close connections, etc.)


def create_app() -> FastAPI:
    """Factory function to create FastAPI app
    
    Retorna una instancia completamente configurada de FastAPI.
    """
    
    app = FastAPI(
        title="UEBA System",
        description="Behavioral User Analytics with Supabase & Redis",
        version="0.1.0",
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    
    # ========== CORS Middleware ==========
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://localhost:8000",
            "http://localhost:8080",
        ] if settings.ENVIRONMENT == "dev" else ["https://yourdomain.com"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # ========== Exception Handlers ==========
    @app.exception_handler(HTTPException)
    async def http_exception_handler(request, exc):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.detail,
                "status_code": exc.status_code,
                "timestamp": datetime.utcnow().isoformat(),
            },
        )
    
    @app.exception_handler(Exception)
    async def general_exception_handler(request, exc):
        logger.error(f"Unhandled exception: {exc}", exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "Internal server error",
                "status_code": 500,
                "timestamp": datetime.utcnow().isoformat(),
            },
        )
    
    # ========== Root Route ==========
    @app.get("/")
    async def root() -> dict:
        """Health check básico"""
        return {
            "name": "UEBA System",
            "version": "0.1.0",
            "status": "running",
            "timestamp": datetime.utcnow().isoformat(),
        }
    
    # ========== Health Route ==========
    @app.get("/health", response_model=HealthStatus)
    async def health() -> HealthStatus:
        """Verificar estado de servicios"""
        supabase_ok = verify_supabase_connection()
        redis_ok = verify_redis_connection()
        
        return HealthStatus(
            status="healthy" if (supabase_ok and redis_ok) else "degraded",
            supabase=supabase_ok,
            redis=redis_ok,
            timestamp=datetime.utcnow(),
        )
    
    # ========== Ready Route (K8s readiness probe) ==========
    @app.get("/ready")
    async def ready() -> dict:
        """Readiness probe para Kubernetes/Docker"""
        supabase_ok = verify_supabase_connection()
        redis_ok = verify_redis_connection()
        
        if not (supabase_ok and redis_ok):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Service dependencies not ready",
            )
        
        return {"ready": True}
    
    # ========== Router Registration ==========
    app.include_router(ingest_router)
    
    logger.info("✅ FastAPI app created successfully")
    return app


# Crear la instancia
app = create_app()


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.main:app",
        host=settings.API_HOST,
        port=8000,
        reload=settings.ENVIRONMENT == "dev",
        log_level="info",
    )

"""FastAPI app del motor de scoring en tiempo real (Fase 7).

Independiente de `api/app/main.py` (que falla al importarse sin credenciales
reales de Supabase) — corre standalone:
    uvicorn app.scoring.main:app --reload --port 8001
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv

# Cargar .env antes de importar los modulos del motor: redis_state.py lee
# REDIS_URL y history_store.py lee SUPABASE_DB_URL a nivel de modulo (import-time).
load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.scoring.artifacts import load_artifacts
from app.scoring.auth import admin_key_configurada, keys_configuradas
from app.scoring.redis_state import fake_redis_activo
from app.scoring.routes import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


def _avisar_modos_degradados() -> None:
    """Los modos degradados del entorno tienen el default correcto pero cambian
    el comportamiento sin dejar rastro. Se anuncian al arranque, igual que hacen
    `--hora-simulada` y el país simulado en el agente."""
    if fake_redis_activo():
        logger.warning("SCORING_FAKE_REDIS=1: Redis esta sustituido por un stand-in en "
                       "memoria del proceso. El estado NO persiste al reiniciar la API y "
                       "NO se comparte entre workers")
    if not keys_configuradas():
        logger.warning("Sin SCORING_API_KEY ni SCORING_ADMIN_KEY: la API corre SIN "
                       "autenticacion, todos los endpoints quedan abiertos")
    elif not admin_key_configurada():
        logger.warning("Sin SCORING_ADMIN_KEY: POST /eventos y POST /usuarios/{uid}/reset "
                       "quedan sin autenticacion")


@asynccontextmanager
async def lifespan(app: FastAPI):
    _avisar_modos_degradados()
    logger.info("Cargando artefactos de Fase 3-6 (IsolationForest, LSTM, scalers, config)...")
    load_artifacts()
    logger.info("Artefactos cargados.")
    yield


def create_scoring_app() -> FastAPI:
    app = FastAPI(
        title="Scoring UEBA - Fase 7",
        description="API de inferencia en tiempo real: IsolationForest + LSTM Autoencoder + score hibrido",
        version="0.1.0",
        lifespan=lifespan,
    )
    origins = os.getenv("SCORING_CORS_ORIGINS", "http://localhost:5173").split(",")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_scoring_app()

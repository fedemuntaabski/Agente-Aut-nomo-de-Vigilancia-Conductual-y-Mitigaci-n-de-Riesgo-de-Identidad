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
from app.scoring.routes import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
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

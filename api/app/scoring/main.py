"""FastAPI app del motor de scoring en tiempo real (Fase 7).

Independiente de `api/app/main.py` (que falla al importarse sin credenciales
reales de Supabase) — corre standalone:
    uvicorn app.scoring.main:app --reload --port 8001
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from contextlib import asynccontextmanager

from dotenv import dotenv_values, load_dotenv

from app.scoring.paths import REPO_ROOT

# Cargar .env antes de importar los modulos del motor: redis_state.py lee
# REDIS_URL y history_store.py lee SUPABASE_DB_URL a nivel de modulo (import-time).
# Path explicito a la raiz del repo: load_dotenv() sin argumentos busca desde el
# cwd hacia arriba, y si el proceso arranca con `cd api && uvicorn ...` encuentra
# api/.env primero y nunca llega al .env real de la raiz (bug ya visto una vez).
# api/.env sigue siendo una capa local opcional,
# pero acotada a SMTP_*/GEMINI_* (lo unico que hoy solo vive ahi): sus otras
# claves (SCORING_ADMIN_KEY/ADMIN_PASSWORD/SCORING_FAKE_REDIS de ejemplo) son
# justamente el shadowing que este fix corrige, no algo para heredar.
# REPO_ROOT viene de paths.py (ancla estable, no parents[N]); SCORING_REPO_ROOT,
# si se usa, tiene que estar en el entorno del proceso, no en este .env.
_ROOT_ENV = REPO_ROOT / ".env"
_API_ENV = REPO_ROOT / "api" / ".env"
load_dotenv(_ROOT_ENV)
for _key, _value in dotenv_values(_API_ENV).items():
    if _key.startswith(("SMTP_", "GEMINI_")) and _value and _key not in os.environ:
        os.environ[_key] = _value

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.scoring.artifacts import load_artifacts
from app.scoring.auth import admin_key_configurada, agent_key_configurada, keys_configuradas
from app.scoring.history_store import vaciar_cola_crudos
from app.scoring.redis_state import fake_redis_activo, registrar_uids_existentes
from app.scoring.reentrenamiento_scheduler import loop_reentrenamiento_periodico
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
        logger.warning("Sin SCORING_ADMIN_KEY: POST /usuarios/{uid}/reset y "
                       "DELETE /usuarios/{uid} quedan sin autenticacion")
        if not agent_key_configurada():
            logger.warning("Sin agent keys provisionadas (scripts/manage_agent_key.py) "
                           "ni SCORING_ADMIN_KEY: POST /eventos queda sin autenticacion")


@asynccontextmanager
async def lifespan(app: FastAPI):
    _avisar_modos_degradados()
    logger.info("Cargando artefactos de modelo (IsolationForest, tercer modelo, scalers, config)...")
    try:
        load_artifacts()
    except FileNotFoundError as exc:
        logger.error(
            "No se pudo arrancar la API: falta un artefacto de modelo (%s). "
            "Si falta models/score_hibrido/markov_reference.json, correr "
            "'python scripts/export_markov_reference.py'; si falta iso_calibracion.json, "
            "'python scripts/export_iso_calibracion.py'; o fijar SCORING_TERCER_MODELO=lstm. "
            "Si falta algo bajo models/score_hibrido/ (iso_train_reference.pkl, "
            "lstm_user_mean_error_train_reference.pkl), correr "
            "'python scripts/export_train_references.py' desde scripts/; "
            "config_score_hibrido.json esta versionado en git y solo lo escribe "
            "scripts/Fase6_score_hibrido.ipynb. "
            "Si falta algo bajo scripts/models/ (isolation_forest.joblib, "
            "lstm_threshold.pkl, lstm_autoencoder.keras, lstm_split_users.pkl), "
            "esos binarios no estan versionados y hay que generarlos corriendo "
            "manualmente scripts/Fase4_forest.ipynb y scripts/Fase5_autoencoders.ipynb "
            "(ver README, seccion 'Artefactos de modelo').",
            exc,
        )
        raise SystemExit(1) from exc
    logger.info("Artefactos cargados.")
    try:
        logger.info("Uids registrados para GET /usuarios: %d", registrar_uids_existentes())
    except Exception:
        logger.exception("No se pudieron registrar los uids existentes (GET /usuarios no los listara hasta su proximo evento)")
    # SCORING_DISABLE_SCHEDULER=1 (default apagado): despliegues donde el pipeline
    # de reentrenamiento no existe (la EC2 solo lleva la API y los artefactos) o
    # donde otro proceso comparte Redis/Supabase y no debe disparar el suyo.
    task = None
    if os.getenv("SCORING_DISABLE_SCHEDULER") == "1":
        logger.warning("SCORING_DISABLE_SCHEDULER=1: el loop de reentrenamiento automatico "
                       "NO se arranca en este proceso")
    else:
        task = asyncio.create_task(loop_reentrenamiento_periodico())
    try:
        yield
    finally:
        vaciar_cola_crudos()
        if task is not None:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


# RF-validacion-esquema: limite de tamano de body, acotado a POST /eventos.
MAX_EVENTO_BODY_BYTES = 262144  # 256 KB


def create_scoring_app() -> FastAPI:
    # SCORING_DISABLE_DOCS=1 (default apagado): sin /docs, /redoc ni /openapi.json,
    # para no publicar el mapa de endpoints en una API expuesta a internet.
    docs_off = os.getenv("SCORING_DISABLE_DOCS") == "1"
    app = FastAPI(
        title="Scoring UEBA - Fase 7",
        description="API de inferencia en tiempo real: IsolationForest + perfil Markov + score hibrido",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if docs_off else "/docs",
        redoc_url=None if docs_off else "/redoc",
        openapi_url=None if docs_off else "/openapi.json",
    )
    origins = os.getenv("SCORING_CORS_ORIGINS", "http://localhost:5173").split(",")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def limitar_tamano_body_eventos(request: Request, call_next):
        if request.method == "POST" and request.url.path == "/eventos":
            content_length = request.headers.get("content-length")
            if content_length is not None and int(content_length) > MAX_EVENTO_BODY_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Body excede el limite de 256 KB para POST /eventos"},
                )
        return await call_next(request)

    app.include_router(router)
    return app


app = create_scoring_app()

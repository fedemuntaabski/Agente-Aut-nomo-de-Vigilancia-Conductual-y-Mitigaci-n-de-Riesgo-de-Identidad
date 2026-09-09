"""Entrypoint standalone para el reentrenamiento automatico (AWS migration
prep, Parte 2): pensado para correr como un job/container de vida corta
(ECS scheduled task / cron), NO como reemplazo del loop en-proceso de
app.scoring.reentrenamiento_scheduler.loop_reentrenamiento_periodico -- ese
sigue viviendo dentro del proceso de uvicorn para el caso actual on-host
(ver docker_config/Dockerfile.api, sin cambios). Este script hace UNA
pasada equivalente a un tick del scheduler y sale; no loopea.

Por que este script hace un POST HTTP al final en vez de llamar
reload_artifacts() el mismo: metricas_service.comparar_y_promover() hace
reload_artifacts() in-process (ver api/app/scoring/artifacts.py) -- eso
muta el global `_artifacts` de app.scoring.artifacts, pero solo en el
Python interpreter que lo ejecuta. Si ESTE script (un proceso separado del
que corre `uvicorn app.scoring.main:app`) llama comparar_y_promover(), el
hot-swap resultante solo existe en la memoria de este script, que va a morir
al salir (es one-shot) -- nunca llega al proceso real que sirve
POST /eventos. La unica forma de propagar una promocion real al proceso
vivo es un aviso fuera de proceso: el POST a /admin/reload-artifacts de
abajo corre reload_artifacts() DENTRO del proceso real de la API, que es
el que efectivamente importa. No "simplificar" quitando este POST.

Uso:
    python scripts/run_reentrenamiento_task.py

Variables de entorno (ademas de REDIS_URL/SUPABASE_DB_URL, ya requeridas
por config_store.py/history_store.py sin cambios):
    SCORING_RELOAD_URL   URL completa del endpoint de reload (default:
                         http://localhost:8001/admin/reload-artifacts)
    SCORING_ADMIN_KEY    misma key de administrador que ya usa el resto de
                         la API (X-API-Key, tier admin) -- sin key nueva.
                         Si la API real la tiene configurada y este proceso
                         no la manda (o manda una incorrecta), el POST
                         final devuelve 403: se loguea como WARNING, no
                         hace fallar el script (el pipeline y la promocion
                         ya se registraron en Postgres para cuando eso pasa).

Codigo de salida:
    0  "no habia nada que hacer" (debe_reentrenar()=False) -- NO es una
       falla, es el camino esperado la mayoria de las veces.
    0  pipeline corrio y termino exitoso (promueva o no el modelo).
    1  el pipeline en si fallo (ejecutar_pipeline_reentrenamiento
       devuelve exito=False), o una excepcion no prevista escapo.

Sin reintento interno -- mismo criterio que ejecutar_pipeline_reentrenamiento
ya usa hoy en el loop en-proceso.
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
API_DIR = REPO_ROOT / "api"
sys.path.insert(0, str(API_DIR))

load_dotenv(REPO_ROOT / ".env")

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("run_reentrenamiento_task")

# 127.0.0.1, no "localhost" (Windows resuelve localhost lento, ver CLAUDE.md)
DEFAULT_RELOAD_URL = "http://127.0.0.1:8001/admin/reload-artifacts"


def _llamar_reload_endpoint() -> None:
    url = os.getenv("SCORING_RELOAD_URL", DEFAULT_RELOAD_URL)
    admin_key = os.getenv("SCORING_ADMIN_KEY")
    headers = {"X-API-Key": admin_key} if admin_key else {}
    try:
        resp = requests.post(url, headers=headers, timeout=30)
    except requests.RequestException as exc:
        logger.warning(
            "No se pudo contactar %s para propagar el hot-swap (%s) -- la "
            "promocion ya quedo registrada en Postgres, pero el proceso real "
            "de la API puede seguir sirviendo el modelo anterior hasta el "
            "proximo reinicio/reload manual",
            url,
            exc,
        )
        return
    if resp.status_code == 200 and resp.json().get("reloaded"):
        logger.warning("Hot-swap propagado al proceso real de la API (%s)", url)
    else:
        logger.warning(
            "POST %s no confirmo el reload (status=%s, body=%s) -- la "
            "promocion ya quedo registrada en Postgres, ver nota de arriba",
            url,
            resp.status_code,
            resp.text,
        )


async def _run() -> int:
    # Imports perezosos y en este orden: metricas_service (via artifacts.py
    # -> _audit_common.py) importa tensorflow: en Windows, si pandas/numpy
    # cargan primero, su DLL de MKL/OpenMP pisa la que tensorflow necesita
    # (mismo hallazgo documentado en scripts/run_regression_test.py). Ninguna
    # de estas funciones toca FastAPI/uvicorn ni el lifespan -- son las
    # mismas piezas puras/import-light que ya usa reentrenamiento_scheduler.py.
    from app.scoring import config_store, history_store, metricas_service
    from app.scoring.reentrenamiento_scheduler import debe_reentrenar, ejecutar_pipeline_reentrenamiento

    automatico = config_store.get_reentrenamiento_automatico()
    periodo_dias = config_store.get_periodo_reentrenamiento()
    ventana_horaria = config_store.get_ventana_horaria()
    ultimo = history_store.get_ultimo_reentrenamiento()
    ultima_fecha = ultimo["created_at"] if ultimo else None
    ahora = datetime.now()

    if not debe_reentrenar(ahora, periodo_dias, ventana_horaria, ultima_fecha, automatico):
        logger.info(
            "debe_reentrenar()=False (automatico=%s, periodo_dias=%s, "
            "ventana_horaria=%s, ultima_fecha=%s) -- nada que hacer, saliendo limpio",
            automatico,
            periodo_dias,
            ventana_horaria,
            ultima_fecha,
        )
        return 0

    logger.warning("debe_reentrenar()=True -- disparando pipeline completo (export + Fase1-6)")
    exito, detalle = await ejecutar_pipeline_reentrenamiento()
    cantidad_eventos = history_store.contar_eventos_crudos()
    reentrenamiento_id = history_store.write_reentrenamiento_log(
        fecha=ahora.date().isoformat(),
        cantidad_eventos=cantidad_eventos,
        variacion_metrica=(
            "pipeline en curso -- comparar_y_promover() actualiza este valor "
            "si el paso de comparacion corre"
        ),
        actor="scheduler-standalone-task",
    )
    logger.info("Pipeline terminado exito=%s detalle=%s cantidad_eventos=%s", exito, detalle, cantidad_eventos)

    if not exito:
        return 1

    promovio, detalle_metricas = metricas_service.comparar_y_promover(reentrenamiento_id)
    logger.info("comparar_y_promover terminado promovio=%s detalle=%s", promovio, detalle_metricas)

    if promovio:
        _llamar_reload_endpoint()

    return 0


def main() -> int:
    return asyncio.run(_run())


if __name__ == "__main__":
    sys.exit(main())

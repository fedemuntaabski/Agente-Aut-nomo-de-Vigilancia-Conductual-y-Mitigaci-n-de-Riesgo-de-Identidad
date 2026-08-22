"""RF-20: loop periodico que decide si corresponde reentrenar y, si
corresponde, dispara el pipeline (export_clue_combinado.py + nbconvert
Fase1-6) como subprocess separado del proceso de la API.

Import-light a proposito (solo stdlib) para que `debe_reentrenar` se pueda
probar sin arrastrar TensorFlow via `artifacts.py` -- ese import solo pasa
dentro de `_tick`, que importa `config_store`/`history_store` de forma
perezosa para el mismo fin.

RF-21: tras un pipeline exitoso, delega en `metricas_service.comparar_y_promover()`
la decision de hot-swap — este modulo solo dispara el pipeline, registra el
intento en `historial_reentrenamientos` y pasa el id de esa fila para que
`comparar_y_promover()` reemplace el placeholder con el resultado real.
"""
from __future__ import annotations

import asyncio
import logging
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[3]

INTERVALO_CHEQUEO_SEGUNDOS = 300  # fijo, no runtime-editable (ver CLAUDE.md)

_NOTEBOOKS_ORDEN = [
    "Fase1_analisis.ipynb",
    "Fase2_limpieza.ipynb",
    "Fase3_engineering.ipynb",
    "Fase4_forest.ipynb",
    "Fase5_autoencoders.ipynb",
    "Fase6_score_hibrido.ipynb",
]


def _dentro_de_ventana(ahora: datetime, ventana_horaria: str | None) -> bool:
    """ventana_horaria=None (nunca configurada) no restringe el chequeo."""
    if ventana_horaria is None:
        return True
    inicio_str, fin_str = ventana_horaria.split("-")
    inicio = time.fromisoformat(inicio_str)
    fin = time.fromisoformat(fin_str)
    ahora_time = ahora.time()
    if inicio <= fin:
        return inicio <= ahora_time <= fin
    return ahora_time >= inicio or ahora_time <= fin


def _a_naive_local(dt: datetime) -> datetime:
    """historial_reentrenamientos.created_at es TIMESTAMPTZ (Postgres lo
    devuelve tz-aware, en UTC); `ahora`/ventana_horaria usan hora local
    naive (decision de diseño). Convertir a hora local antes de sacar el
    tzinfo evita comparar naive contra aware (TypeError) y evita el sesgo
    de tratar UTC como si ya fuera local."""
    if dt.tzinfo is None:
        return dt
    return dt.astimezone().replace(tzinfo=None)


def _periodo_vencido(ahora: datetime, ultima_fecha: datetime | None, periodo_dias: int) -> bool:
    """historial_reentrenamientos vacia (deploy nuevo) cuenta como vencido:
    la alternativa dejaria reentrenamiento_automatico=True inerte para
    siempre sin un bootstrap manual. Se autocorrige: la primera vez que
    dispara ya escribe la primera fila real."""
    if ultima_fecha is None:
        return True
    return ahora - _a_naive_local(ultima_fecha) >= timedelta(days=periodo_dias)


def debe_reentrenar(
    ahora: datetime,
    periodo_dias: int,
    ventana_horaria: str | None,
    ultima_fecha: datetime | None,
    automatico: bool,
) -> bool:
    if not automatico:
        return False
    if not _dentro_de_ventana(ahora, ventana_horaria):
        return False
    return _periodo_vencido(ahora, ultima_fecha, periodo_dias)


def construir_comandos_pipeline() -> list[list[str]]:
    """Ensambla, sin ejecutar, la cadena ordenada de comandos: primero el
    adapter RF-19, despues nbconvert --execute sobre Fase1-6 en orden.
    Nombres de notebook hardcodeados (no glob en runtime) para no correr
    un notebook inesperado si aparece uno nuevo en scripts/.
    --ExecutePreprocessor.timeout=-1 por precedente documentado de Fase5
    (docs/agente/ronda2_agente_cambios.md): el timeout default de nbconvert
    (1800s) no alcanza."""
    comandos = [[sys.executable, str(_REPO_ROOT / "scripts" / "export_clue_combinado.py")]]
    for nb in _NOTEBOOKS_ORDEN:
        comandos.append(
            [
                "jupyter",
                "nbconvert",
                "--to",
                "notebook",
                "--execute",
                "--inplace",
                "--ExecutePreprocessor.timeout=-1",
                str(_REPO_ROOT / "scripts" / nb),
            ]
        )
    return comandos


async def ejecutar_pipeline_reentrenamiento(
    comandos: list[list[str]] | None = None,
) -> tuple[bool, str]:
    """Corre cada comando como proceso de SO separado (asyncio.create_subprocess_exec,
    no bloqueante), en orden, cortando en el primer paso que falla. Separado
    del proceso de la API porque los notebooks importan TensorFlow antes que
    pandas, lo que en Windows entra en conflicto con los imports del proceso
    que sirve /eventos (ver run_regression_test.py).

    `comandos` es inyectable solo para pruebas de wiring (reemplazar la
    cadena real por un comando corto/fallido) -- default None arma la
    cadena real via construir_comandos_pipeline()."""
    if comandos is None:
        comandos = construir_comandos_pipeline()
    for cmd in comandos:
        proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(_REPO_ROOT))
        try:
            returncode = await proc.wait()
        except asyncio.CancelledError:
            proc.kill()
            await proc.wait()
            raise
        if returncode != 0:
            return False, f"fallo en paso {cmd[0]!r} (returncode={returncode})"
    return True, "pipeline completo"


async def _tick() -> None:
    from app.scoring import config_store, history_store

    automatico = config_store.get_reentrenamiento_automatico()
    if not automatico:
        logger.debug("Chequeo de reentrenamiento: reentrenamiento_automatico=False, sin accion")
        return

    ultimo = history_store.get_ultimo_reentrenamiento()
    ultima_fecha = ultimo["created_at"] if ultimo else None

    if not debe_reentrenar(
        datetime.now(),
        config_store.get_periodo_reentrenamiento(),
        config_store.get_ventana_horaria(),
        ultima_fecha,
        automatico,
    ):
        logger.info("Chequeo de reentrenamiento: no corresponde disparar todavia")
        return

    logger.warning("Disparando pipeline de reentrenamiento automatico (scheduler-automatico)")
    exito, detalle = await ejecutar_pipeline_reentrenamiento()
    cantidad_eventos = history_store.contar_eventos_crudos()
    reentrenamiento_id = history_store.write_reentrenamiento_log(
        fecha=date.today().isoformat(),
        cantidad_eventos=cantidad_eventos,
        variacion_metrica=(
            "pipeline en curso — comparar_y_promover() actualiza este valor "
            "si el paso de comparacion corre"
        ),
        actor="scheduler-automatico",
    )
    logger.info(
        "Pipeline de reentrenamiento terminado exito=%s detalle=%s cantidad_eventos=%s",
        exito,
        detalle,
        cantidad_eventos,
    )

    if exito:
        from app.scoring import metricas_service

        promovio, detalle_metricas = metricas_service.comparar_y_promover(reentrenamiento_id)
        logger.info(
            "comparar_y_promover terminado promovio=%s detalle=%s",
            promovio,
            detalle_metricas,
        )


async def loop_reentrenamiento_periodico() -> None:
    """Arrancado como asyncio.Task desde el lifespan de main.py. Check-then-sleep:
    dispara de inmediato si ya corresponde al arrancar, en vez de esperar el
    primer intervalo. except Exception amplio es obligatorio: es una Task
    fire-and-forget sin supervisor, una excepcion sin atrapar mataria el
    loop para siempre."""
    while True:
        try:
            await _tick()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Chequeo periodico de reentrenamiento fallo, se reintenta en el proximo tick")
        await asyncio.sleep(INTERVALO_CHEQUEO_SEGUNDOS)

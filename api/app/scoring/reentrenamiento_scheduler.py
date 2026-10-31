"""RF-20: loop periodico que decide si corresponde reentrenar y, si
corresponde, dispara el pipeline (export_clue_combinado.py + nbconvert
Fase1-6 + export_train_references.py) como subprocess separado del proceso de
la API.

Import-light a proposito (solo stdlib) para que `debe_reentrenar` se pueda
probar sin arrastrar TensorFlow via `artifacts.py` -- ese import solo pasa
dentro de `_tick`, que importa `config_store`/`history_store` de forma
perezosa para el mismo fin.

RF-21: tras un pipeline exitoso, delega en `metricas_service.comparar_y_promover()`
la decision de hot-swap (gate sobre el benchmark DEV: candidato en disco contra el
respaldo de este modulo) — este modulo solo dispara el pipeline, registra el
intento en `historial_reentrenamientos` y pasa el id de esa fila para que
`comparar_y_promover()` reemplace el placeholder con el resultado real.

Backup y restauracion (auditoria v7, §1 punto 3a): Fase3-6 pisan los
artefactos en disco ANTES de que comparar_y_promover decida. Sin esto, un
modelo rechazado quedaba en disco y el proximo reinicio de la API lo cargaba.
`correr_reentrenamiento()` respalda ARCHIVOS_RESPALDO antes del pipeline y los
restaura si no hubo promocion (rechazo, fallo o cancelacion). Lo usan el loop
de este modulo y scripts/run_reentrenamiento_task.py.
"""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
import sys
from datetime import date, datetime, time, timedelta

from app.scoring.paths import REPO_ROOT as _REPO_ROOT

logger = logging.getLogger(__name__)

INTERVALO_CHEQUEO_SEGUNDOS = 300  # fijo, no runtime-editable (ver CLAUDE.md)
# E75 C6: tiempo maximo del pipeline completo (una corrida real ~1 h 50 min).
TIMEOUT_PIPELINE_DEFAULT_SEGUNDOS = 4 * 3600


def _timeout_pipeline() -> float:
    """SCORING_REENTRENAMIENTO_TIMEOUT_SEC (env var del proceso), default 4 h."""
    return float(os.getenv("SCORING_REENTRENAMIENTO_TIMEOUT_SEC") or TIMEOUT_PIPELINE_DEFAULT_SEGUNDOS)

_NOTEBOOKS_ORDEN = [
    "Fase1_analisis.ipynb",
    "Fase2_limpieza.ipynb",
    "Fase3_engineering.ipynb",
    "Fase4_forest.ipynb",
    "Fase5_autoencoders.ipynb",
    # R-3: Fase6 (celda 37) lee tabla_cobertura.csv que produce Auditoria2; sin esto usaba la tabla vieja
    "Auditoria2_cobertura_cruzada.ipynb",
    "Fase6_score_hibrido.ipynb",
]

# R-1 y R-7 (docs/revision_modelos_20261028/17_reentrenamiento_corregido.md): sin PFI_LOW_MEM, Fase3 supera los
# 16 GB de la maquina (con el flag la salida es identica bit a bit); PFI_DETERMINISTA activa enable_op_determinism
# en Fase5 v1. Se suman al entorno heredado: PFI_CLASIFICACION, PFI_CORTE_TEMPORAL o PFI_SCALER_TRAIN_ONLY se
# respetan si el proceso de la API los tiene definidos.
ENTORNO_PIPELINE = {"PFI_LOW_MEM": "1", "PFI_DETERMINISTA": "1"}

# Rutas relativas a la raiz del repo que el pipeline pisa y que forman el set
# vigente: lo que lee load_artifacts() (artifacts.py) o comparar_y_promover()
# (metricas_service.py), incluidas las referencias de percentil que escribe
# export_train_references.py, mas las salidas offline de Fase6 de las que
# dependen esas referencias y run_regression_test.py. Ante un rechazo vuelve
# todo junto: un modelo nunca queda con referencias o scalers de otro.
ARCHIVOS_RESPALDO = (
    "scripts/models/isolation_forest.joblib",
    "scripts/models/isoforest_test_results.parquet",
    "scripts/models/lstm_autoencoder.keras",
    "scripts/models/lstm_threshold.pkl",
    "scripts/models/lstm_test_results.parquet",
    "data/feature/scaler_isoforest.pkl",
    "data/feature/scaler_lstm.pkl",
    "data/feature/type_encoding.pkl",
    "models/score_hibrido/config_score_hibrido.json",
    "models/score_hibrido/iso_train_reference.pkl",
    "models/score_hibrido/lstm_user_mean_error_train_reference.pkl",
    "models/score_hibrido/markov_reference.json",
    "models/score_hibrido/iso_calibracion.json",
    "data/processed/score_hibrido/isoforest_risk_full.parquet",
    "data/processed/score_hibrido/lstm_risk_full.parquet",
    "data/processed/score_hibrido/score_hibrido_final.parquet",
    "data/processed/score_hibrido/score_hibrido_final.csv",
    "data/processed/score_hibrido/resumen_normalizacion_full.csv",
    "reports/score_hibrido/ejemplos_decaimiento.csv",
)


def _dir_respaldos():
    return _REPO_ROOT / "scripts" / "models_backup"


def respaldar_artefactos():
    """Copia ARCHIVOS_RESPALDO (los que existen) a
    scripts/models_backup/<timestamp>/<ruta relativa>. Borra antes los
    respaldos previos: se conserva solo el ultimo, para no llenar el disco."""
    base = _dir_respaldos()
    if base.exists():
        shutil.rmtree(base)
    destino = base / datetime.now().strftime("%Y%m%dT%H%M%S")
    for rel in ARCHIVOS_RESPALDO:
        origen = _REPO_ROOT / rel
        if origen.exists():
            (destino / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origen, destino / rel)
    destino.mkdir(parents=True, exist_ok=True)
    logger.info("Artefactos respaldados en %s", destino)
    return destino


def restaurar_artefactos(respaldo) -> None:
    """Deja ARCHIVOS_RESPALDO como estaban al respaldar: copia de vuelta los
    respaldados y borra los que no existian (ej. un lstm_test_results.parquet
    creado por la corrida rechazada)."""
    for rel in ARCHIVOS_RESPALDO:
        copia, original = respaldo / rel, _REPO_ROOT / rel
        if copia.exists():
            shutil.copy2(copia, original)
        else:
            original.unlink(missing_ok=True)
    logger.warning("Artefactos restaurados desde %s (el modelo nuevo no se promovio)", respaldo)


async def correr_reentrenamiento(actor: str, fecha: str) -> tuple[bool, bool]:
    """Un reentrenamiento completo: respaldo -> pipeline -> log en
    historial_reentrenamientos -> comparar_y_promover (solo si el pipeline
    termino bien). Si promovio, borra el respaldo; si no (rechazo, fallo,
    excepcion o CancelledError), restaura. Devuelve (exito_pipeline, promovio).

    ponytail: un SIGKILL/SIGTERM sin handler saltea el finally y deja el disco
    a medio pisar; el respaldo queda en scripts/models_backup/ para restaurar a mano."""
    from app.scoring import history_store

    respaldo = respaldar_artefactos()
    promovio = False
    # E75 C6: la fila se inserta antes del pipeline, asi una excepcion o un
    # corte por tiempo quedan registrados y _tick respeta periodo_dias (lee
    # created_at de la ultima fila). Sin columna de estado (no se toca el
    # schema): el resultado va como prefijo "fallido: " en variacion_metrica.
    try:
        cantidad_eventos = history_store.contar_eventos_crudos()
    except Exception:  # ya logueado: sin Postgres se reentrena igual (39_promocion_planificador.md)
        cantidad_eventos = 0
    reentrenamiento_id = history_store.write_reentrenamiento_log(
        fecha=fecha,
        cantidad_eventos=cantidad_eventos,
        variacion_metrica=(
            "pipeline en curso — comparar_y_promover() actualiza este valor "
            "si el paso de comparacion corre"
        ),
        actor=actor,
    )

    def _registrar_fallo(motivo: str) -> None:
        if reentrenamiento_id is not None:
            history_store.update_variacion_metrica(reentrenamiento_id, f"fallido: {motivo}")

    try:
        timeout = _timeout_pipeline()
        try:
            exito, detalle = await asyncio.wait_for(ejecutar_pipeline_reentrenamiento(), timeout=timeout)
        except asyncio.TimeoutError:
            logger.error("Pipeline de reentrenamiento cortado: supero el tiempo maximo de %ss", timeout)
            _registrar_fallo(f"tiempo máximo excedido ({timeout:g} s)")
            return False, False
        except Exception as exc:
            _registrar_fallo(f"excepción {exc!r}")
            raise
        if not exito:
            _registrar_fallo(detalle)
        logger.info(
            "Pipeline de reentrenamiento terminado exito=%s detalle=%s cantidad_eventos=%s",
            exito,
            detalle,
            cantidad_eventos,
        )
        if exito:
            from app.scoring import metricas_service

            try:
                promovio, detalle_metricas = await metricas_service.comparar_y_promover(reentrenamiento_id, respaldo)
            except Exception as exc:
                _registrar_fallo(f"excepción en la comparación {exc!r}")
                raise
            logger.info(
                "comparar_y_promover terminado promovio=%s detalle=%s",
                promovio,
                detalle_metricas,
            )
    finally:
        if promovio:
            shutil.rmtree(respaldo.parent, ignore_errors=True)
        else:
            restaurar_artefactos(respaldo)
    return exito, promovio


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


def construir_comandos_pipeline(salida_notebooks=None) -> list[list[str]]:
    """Ensambla, sin ejecutar, la cadena ordenada de comandos: primero el
    adapter RF-19, despues nbconvert --execute sobre Fase1-6 en orden, y al
    final export_train_references.py (lee las salidas de Fase6 y regenera las
    referencias de percentil del modelo recien entrenado).
    Nombres de notebook hardcodeados (no glob en runtime) para no correr
    un notebook inesperado si aparece uno nuevo en scripts/.
    --ExecutePreprocessor.timeout=-1 por precedente documentado de Fase5
    (docs/agente/ronda2_agente_cambios.md): el timeout default de nbconvert
    (1800s) no alcanza.
    R-2: los notebooks ejecutados van a `salida_notebooks` (default reports/reentrenamiento/<timestamp>/) con
    --output-dir, no --inplace: el reentrenamiento ya no reescribe los .ipynb versionados. Al final, la referencia
    del tercer modelo (export_markov_reference.py). Sin LSTM (default) no corren Fase5, Auditoria2 ni Fase6: los
    reemplaza scripts/fase6_sin_lstm.py; con SCORING_TERCER_MODELO=lstm, la cadena completa de v1."""
    from app.scoring.markov_service import tercer_modelo_markov  # diferido: importa artifacts
    con_lstm = not tercer_modelo_markov()
    if salida_notebooks is None:
        salida_notebooks = _REPO_ROOT / "reports" / "reentrenamiento" / datetime.now().strftime("%Y%m%dT%H%M%S")
    comandos = [[sys.executable, str(_REPO_ROOT / "scripts" / "export_clue_combinado.py")]]
    for nb in _NOTEBOOKS_ORDEN if con_lstm else _NOTEBOOKS_ORDEN[:_NOTEBOOKS_ORDEN.index("Fase5_autoencoders.ipynb")]:
        comandos.append(
            [
                # sys.executable -m jupyter + kernel python3: el Python del mismo .venv de la API, sin depender del PATH
                # ni del kernelspec guardado en el notebook (Fase2-6 declaran "pfi-venv", que no existe en todas las
                # maquinas: el pipeline fallaba en Fase2, docs/revision_modelos_20261028/39_promocion_planificador.md)
                sys.executable,
                "-m",
                "jupyter",
                "nbconvert",
                "--to",
                "notebook",
                "--execute",
                f"--output-dir={salida_notebooks}",
                "--ExecutePreprocessor.timeout=-1",
                "--ExecutePreprocessor.kernel_name=python3",
                str(_REPO_ROOT / "scripts" / nb),
            ]
        )
    if not con_lstm:
        comandos.append([sys.executable, str(_REPO_ROOT / "scripts" / "fase6_sin_lstm.py")])
    comandos.append([sys.executable, str(_REPO_ROOT / "scripts" / "export_train_references.py"),
                     *([] if con_lstm else ["--solo-iso"])])
    if not con_lstm:
        comandos.append([sys.executable, str(_REPO_ROOT / "scripts" / "export_iso_calibracion.py")])
    comandos.append([sys.executable, str(_REPO_ROOT / "scripts" / "export_markov_reference.py")])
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
        proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(_REPO_ROOT), env={**os.environ, **ENTORNO_PIPELINE})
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
    await correr_reentrenamiento("scheduler-automatico", date.today().isoformat())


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

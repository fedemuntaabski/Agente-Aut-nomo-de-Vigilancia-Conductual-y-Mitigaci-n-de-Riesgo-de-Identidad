"""RF-21: metrica comparable por modelo (IsolationForest, LSTM autoencoder)
y decision de promocion/hot-swap.

Metrica por modelo (decidido por el autor, sin tolerancia difusa —
"iguala o mejora" es literal: `nuevo <= vigente`):
- IsoForest: tasa de anomalias en test (`is_anomaly.mean()` sobre
  `scripts/models/isoforest_test_results.parquet`, Fase4 celda 9).
- LSTM: reconstruction error medio en test (`reconstruction_error.mean()`
  sobre `scripts/models/lstm_test_results.parquet`, celda nueva de
  Fase5 — ver docs/general/rf21_diagnostico_metricas_hotswap.md).

No reentrena ni recalcula nada — solo lee los parquets que el pipeline de
`scripts/` ya deja en disco tras correr Fase4/Fase5."""
from __future__ import annotations

import logging

import pandas as pd

from app.scoring import history_store
from app.scoring.artifacts import ISOFOREST_MODEL_DIR, reload_artifacts

logger = logging.getLogger(__name__)

ISOFOREST_TEST_RESULTS_PATH = ISOFOREST_MODEL_DIR / "isoforest_test_results.parquet"
LSTM_TEST_RESULTS_PATH = ISOFOREST_MODEL_DIR / "lstm_test_results.parquet"

_MODELOS = ("iso", "lstm")

# Neutraliza el ruido de ~1-2 ULP que introduce el round-trip de un
# DOUBLE PRECISION por el protocolo de texto de psycopg2 (confirmado: dos
# calculos en el mismo proceso sobre el mismo parquet dan bit-a-bit el
# mismo resultado -- la diferencia aparece solo al comparar contra un valor
# que paso por Postgres). NO es la tolerancia difusa de negocio que el
# autor decidio no agregar todavia ("iguala o mejora" sigue siendo literal,
# ver docstring de comparar_y_promover) -- 6 decimales preserva cualquier
# diferencia real de negocio (las metricas de este proyecto se mueven en
# ordenes de magnitud de 1e-2 a 1e-1) mientras absorbe el ruido de
# representacion de ~1e-16 a 1e-18. Ver docs/general/rf21_metricas_hotswap.md,
# seccion "Hallazgo no anticipado".
PRECISION_COMPARACION_DECIMALES = 6


def calcular_metrica_iso() -> tuple[float, int]:
    """Tasa de anomalias en test (Fase4). Deja propagar FileNotFoundError
    si el parquet no existe — no deberia pasar en un repo con Fase4 ya
    corrida al menos una vez, a diferencia del lado LSTM."""
    df = pd.read_parquet(ISOFOREST_TEST_RESULTS_PATH)
    return float(df["is_anomaly"].mean()), len(df)


def calcular_metrica_lstm() -> tuple[float, int]:
    """Reconstruction error medio en test (Fase5, celda nueva RF-21). Deja
    propagar FileNotFoundError si el parquet no existe todavia (Fase5 no
    corrio con la celda nueva) — el caller decide como tolerarlo."""
    df = pd.read_parquet(LSTM_TEST_RESULTS_PATH)
    return float(df["reconstruction_error"].mean()), len(df)


_CALCULADORAS = {"iso": calcular_metrica_iso, "lstm": calcular_metrica_lstm}


def bootstrap_metricas_vigentes() -> None:
    """Llamar desde el lifespan de main.py, despues de load_artifacts().
    Si un modelo todavia no tiene ninguna fila es_vigente=True en
    metricas_modelo (deploy nuevo, o lado LSTM antes de la primera corrida
    de Fase5 con la celda nueva), calcula su metrica actual y la persiste
    como baseline vigente — sin esto, comparar_y_promover() no tendria
    contra que comparar la primera vez.

    Best-effort completo (try/except por modelo): Postgres caido, o un
    parquet todavia inexistente, no deben tumbar el arranque de la API.
    El lado que falla queda sin baseline hasta la proxima corrida del
    lifespan (o hasta el bootstrap manual) — comparar_y_promover() ya
    tolera `vigente is None` como "cualquier valor nuevo pasa"."""
    for modelo in _MODELOS:
        try:
            if history_store.get_metrica_vigente(modelo) is not None:
                continue
            valor, cantidad = _CALCULADORAS[modelo]()
            history_store.write_metrica_modelo(modelo, valor, cantidad, es_vigente=True)
            logger.info("Bootstrap metrica vigente modelo=%r valor=%.6f n=%d", modelo, valor, cantidad)
        except FileNotFoundError:
            logger.warning(
                "Bootstrap metrica vigente modelo=%r: parquet de test no existe todavia, "
                "sin baseline hasta la proxima corrida del pipeline",
                modelo,
            )
        except Exception:
            logger.exception("Bootstrap metrica vigente modelo=%r fallo, sin baseline por ahora", modelo)


def comparar_y_promover(reentrenamiento_id: int | None) -> tuple[bool, str]:
    """RF-21: compara la metrica nueva de cada modelo contra la vigente en
    metricas_modelo. "Iguala o mejora" es literal (`nuevo <= vigente`, sin
    tolerancia difusa) — decision explicita del autor, no una omision. Si
    AMBOS lados igualan o mejoran: hace hot-swap (reload_artifacts()) y
    marca las metricas nuevas como vigentes. Si cualquiera empeora, o no
    se pudo evaluar (parquet faltante): NO hace hot-swap, persiste la
    metrica nueva como no-vigente, y deja el motivo en el detalle.

    Siempre actualiza `variacion_metrica` de la fila `reentrenamiento_id`
    de historial_reentrenamientos (reemplaza el placeholder que deja el
    scheduler al insertar) — salvo que ese id sea None (Postgres estaba
    caido cuando se inserto el log, no hay fila que actualizar)."""
    resultados: dict[str, dict] = {}
    for modelo in _MODELOS:
        try:
            nuevo_valor, nuevo_n = _CALCULADORAS[modelo]()
        except FileNotFoundError:
            resultados[modelo] = {"evaluable": False, "motivo": "parquet de test no existe todavia"}
            continue
        except Exception:
            logger.exception("No se pudo calcular metrica nueva modelo=%r", modelo)
            resultados[modelo] = {"evaluable": False, "motivo": "error calculando metrica"}
            continue

        try:
            vigente = history_store.get_metrica_vigente(modelo)
        except Exception:
            resultados[modelo] = {"evaluable": False, "motivo": "no se pudo leer metrica vigente (Postgres)"}
            continue

        vigente_valor = vigente["metrica_valor"] if vigente is not None else None
        mejora = (
            vigente_valor is None
            or round(nuevo_valor, PRECISION_COMPARACION_DECIMALES)
            <= round(vigente_valor, PRECISION_COMPARACION_DECIMALES)
        )
        resultados[modelo] = {
            "evaluable": True,
            "nuevo_valor": nuevo_valor,
            "nuevo_n": nuevo_n,
            "vigente_valor": vigente_valor,
            "mejora": mejora,
        }

    promueve = all(r["evaluable"] and r["mejora"] for r in resultados.values())

    partes = []
    for modelo in _MODELOS:
        r = resultados[modelo]
        if not r["evaluable"]:
            partes.append(f"{modelo}: no evaluable ({r['motivo']})")
            continue
        vigente_str = f"{r['vigente_valor']:.6f}" if r["vigente_valor"] is not None else "sin baseline previo"
        veredicto = "promovido" if promueve else ("mejora, pero el otro lado no" if r["mejora"] else "rechazado, empeora")
        partes.append(f"{modelo}: {vigente_str} -> {r['nuevo_valor']:.6f} ({veredicto})")
    detalle = "; ".join(partes)

    if promueve:
        reload_artifacts()
        for modelo in _MODELOS:
            r = resultados[modelo]
            history_store.marcar_metrica_no_vigente(modelo)
            history_store.write_metrica_modelo(modelo, r["nuevo_valor"], r["nuevo_n"], es_vigente=True)
        logger.warning("comparar_y_promover: modelo nuevo promovido, hot-swap aplicado (%s)", detalle)
    else:
        for modelo in _MODELOS:
            r = resultados[modelo]
            if r["evaluable"]:
                history_store.write_metrica_modelo(modelo, r["nuevo_valor"], r["nuevo_n"], es_vigente=False)
        logger.info("comparar_y_promover: modelo nuevo rechazado, sin hot-swap (%s)", detalle)

    if reentrenamiento_id is not None:
        history_store.update_variacion_metrica(reentrenamiento_id, detalle)

    return promueve, detalle

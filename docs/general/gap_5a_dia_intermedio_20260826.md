# Gap 5.A — día intermedio vs. último evento del día (medición interrumpida)

Rama `analysis/gap-5a-dia-intermedio`, creada desde `analysis/decisiones-hybrid-service`. Diagnóstico
puro — sin cambios en `agent/`, `api/`, `frontend/`, `scripts/`. **Este documento reporta una medición
interrumpida a pedido explícito del autor** (costo de cómputo mayor al previsto): no hay una fracción
final A/B que reportar todavía. Se deja documentado el trabajo verificado, el motivo del corte, y una
recomendación sobre si vale la pena terminarla.

## Motivo de la sesión

El fix 5.A (`ANCLA_PISO_MINIMO`, `hybrid_service.py:294-304`, rama `feature/piso-ancla-y-xai`) protege
el ancla persistida cuando el piso dispara en el **último evento del día**.
`docs/general/test_5a_evidencia_piso_ancla_20260826.md` ya reconoció por lectura de código que el fix
NO cubre "disparo intermedio + evento normal posterior cierra el día". `docs/general/
diagnostico_decisiones_hybrid_service_20260826.md` (sección 1.2) había estimado analíticamente
(supuesto de independencia ISO/LSTM, sin unir ambos lados evento a evento) que 41-43% de los días con
piso disparado por un solo modelo terminan diluidos por debajo de 70. Esta sesión buscaba reemplazar
esa estimación analítica por una medición real, evento a evento, y separarla en las dos categorías de
arriba.

## Lo que SÍ se verificó (empírico, completo)

1. **Los parquets día/chunk-nivel de 1.2 no alcanzan** para esta pregunta — no tienen orden de evento
   intra-día. Confirmado por inspección de su esquema real (uid, date, risk_score, is_anomaly a nivel
   día o secuencia de 50 eventos, nunca evento individual).
2. **El stream crudo SÍ existe, ya extraído, sin reprocesar `data/clue.json` (14.86GB)**:
   `data/processed/clean_valid_*.parquet` (17 archivos, 8.494.589 filas, entity_category=="valid")
   tiene `uid`, `time`, `type`, `location_country` por evento individual, orden reconstruible.
3. **El código que decide `is_anomaly_iso`/`is_anomaly_lstm_user` evento a evento es puro y reusable
   sin modificar**, confirmado leyendo (no solo asumiendo) `api/app/scoring/features.py`
   (`DailyAggregateAccumulator`, `compute_lstm_event_features`), `isoforest_service.py`
   (`update_daily_aggregate`, `score_isoforest`), `lstm_service.py` (`update_lstm_buffer`,
   `compute_lstm_user_risk`), `coverage.py` (`determine_coverage`), `artifacts.py`
   (`_build_artifacts`). Ninguno de estos módulos fue tocado por el fix 5.A (el diff entre
   `analysis/decisiones-hybrid-service` y `feature/piso-ancla-y-xai` solo toca `hybrid_service.py`,
   `routes.py`, `schemas.py`) — son idénticos en esta rama de análisis, así que la medición no depende
   de mergear la rama del fix.
4. **`data/feature/*.pkl` (scalers, type_encoding) e `isoforest_features.parquet`/`lstm_sequences.npy`
   faltaban en disco** (derivados gitignored) — se regeneraron corriendo la lógica de
   `scripts/Fase3_engineering.ipynb` (celdas 0-11, deterministico, sin reentrenar nada). **Conteos
   resultantes: 908 uids / 61.283 filas de agregado diario ISO, 234 uids / 169.737 secuencias LSTM —
   coincide exacto con `diagnostico_decisiones_hybrid_service_20260826.md`.** Esto ya cumple el sanity
   check de reproducibilidad que el plan pedía antes de construir el replay.
   - Nota de entorno: `jupyter nbconvert --execute` sobre este notebook se cuelga en esta máquina
     (Windows + pyzmq + Proactor event loop — 0% CPU, 20KB de memoria durante 37 minutos, con el
     warning `Proactor event loop does not implement add_reader family of methods required for zmq`
     ya visible al arrancar). Se evitó reimplementando las celdas 0-11 como script plano (mismo
     cálculo, sin pasar por el kernel de Jupyter) — no se tocó el notebook original. Los artefactos de
     `models/score_hibrido/` (`iso_train_reference.pkl`, `lstm_user_mean_error_train_reference.pkl`,
     `config_score_hibrido.json`) ya estaban en disco y no hizo falta re-correr `Fase6_score_hibrido.ipynb`
     para obtenerlos — con eso, `artifacts._build_artifacts()` carga sin faltantes.
5. **Se escribió y se ejecutó (parcialmente) un script de replay evento-a-evento** que reusa
   textualmente esas funciones de producción (nunca las reimplementa), con un adaptador delgado que
   convierte cada fila de `clean_valid_*.parquet` al dict de evento esperado
   (`{"type", "time", "location": {"countryCode": ...}}`). El código completo queda en el Apéndice para
   que una sesión futura lo retome sin re-derivarlo (vive en scratch de esta sesión, no en el repo,
   mismo criterio que `measure_5a_5b.py` de la sesión de 1.2).

## Por qué se cortó sin resultado numérico

El replay arrancó y **estaba efectivamente trabajando** (no colgado): proceso worker con CPU y memoria
creciendo, TensorFlow cargado, y ~8.49M invocaciones reales de `score_isoforest`/
`compute_lstm_user_risk` en curso (confirmado por el volumen de warnings de sklearn generadas,
`X does not have valid feature names...`, una por cada llamada a `scaler_isoforest.transform` sin
nombres de columna — comportamiento heredado de producción, no un bug de este script). A pedido
explícito del autor, se interrumpió antes de terminar por el costo de tiempo: la estimación de
factibilidad original ("minutos de CPU") no contempló el overhead de **169.737 inferencias LSTM
secuenciales sin batchear** (una llamada a Keras por chunk de 50 eventos, no vectorizado) ni el
overhead de nivel objeto-Python por evento (recrear `IsoDayState`/`LstmState` en cada paso) — el costo
real observado apunta a 30-90+ minutos, no unos pocos minutos.

**No hay fracción A/B ni cifra de reemplazo del 41-43% que reportar en este documento.** Cualquier
número acá sería inventado — no corresponde reportarlo sin la corrida completa.

## Recomendación

La medición es técnicamente sólida y factible (confirmado en los puntos 1-5) — el obstáculo es
exclusivamente de tiempo de cómputo en esta sesión interactiva, no de datos faltantes ni de
factibilidad de ingeniería. Antes de decidir si el mecanismo de "máximo del día" amerita la inversión:

1. **Terminar esta medición primero, en una corrida no interactiva** (background/overnight, o un
   proceso separado que no dependa de la sesión de chat) — es el único paso que falta para tener la
   fracción real. Sin eso, no se puede saber si el fix actual cubre "la mayoría" o "una minoría" del
   problema — la pregunta original de esta tarea sigue abierta.
2. **Optimizaciones sugeridas antes de re-lanzar** (no aplicadas todavía, para no gastar más tiempo de
   sesión en esto):
   - Batchear la inferencia LSTM: acumular los chunks completados y correr `autoencoder.predict()`
     sobre un batch en vez de uno a la vez — con 169.737 llamadas individuales, es probablemente el
     mayor costo.
   - Suprimir o evitar el warning de sklearn por llamada (`scaler_isoforest.transform` sin nombres de
     columna) — cosmético en producción (una request a la vez), pero potencialmente costoso repetido
     8.49M veces en este script.
   - Evaluar vectorizar el lado ISO (el agregado diario es acumulable con `cumsum`/`expanding` de
     pandas por grupo uid-día, en vez de reconstruir el objeto `IsoDayState` evento a evento) —
     manteniendo el resultado idéntico a `update_daily_aggregate`.
3. Si terminar la corrida no es prioridad ahora mismo, el hallazgo de scope ya documentado en
   `test_5a_evidencia_piso_ancla_20260826.md` (el fix no cubre disparo intermedio) sigue siendo
   evidencia suficiente para que el autor decida — este documento no cambia esa conclusión cualitativa,
   solo deja pendiente cuantificarla.

## Apéndice — script de replay (para retomar sin re-derivar)

Vive en el scratch de esta sesión (`replay_gap_5a.py`), no en el repo. Se reproduce completo acá para
que una sesión futura pueda retomarlo:

```python
"""Replay evento-a-evento de clean_valid_*.parquet para medir el gap 5.A
(dia intermedio vs. ultimo evento del dia). Diagnostico puro -- no forma
parte del repo, script de scratch de la sesion.

Reusa TAL CUAL las funciones puras de produccion (api/app/scoring/features.py,
isoforest_service.py, lstm_service.py, coverage.py, artifacts.py) -- nunca
reimplementa la logica de scoring. La unica pieza reimplementada es la
condicion de ANCLA_PISO_MINIMO (hybrid_service.py:294-304 en la rama
feature/piso-ancla-y-xai, no presente en esta rama de analisis) porque esa
rama no esta mergeada aca -- se hardcodea el valor documentado (70.0, igual
al piso de "alto") para clasificar A/B sin depender del branch de la fix.
"""
from __future__ import annotations

import glob
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path("G:/pfi/Agente-Aut-nomo-de-Vigilancia-Conductual-y-Mitigaci-n-de-Riesgo-de-Identidad")
sys.path.insert(0, str(REPO_ROOT / "api"))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from app.scoring.artifacts import _build_artifacts  # noqa: E402
from app.scoring.coverage import COBERTURA_COMPLETA, determine_coverage  # noqa: E402
from app.scoring.features import (  # noqa: E402
    compute_lstm_event_features,
    parse_event_time,
)
from app.scoring.isoforest_service import score_isoforest, update_daily_aggregate  # noqa: E402
from app.scoring.lstm_service import compute_lstm_user_risk, update_lstm_buffer  # noqa: E402
from app.scoring.redis_state import IsoDayState, LstmState  # noqa: E402
import _score_common as score_common  # noqa: E402

ANCLA_PISO_MINIMO = 70.0  # documentado en test_5a_evidencia_piso_ancla_20260826.md, == umbrales["alto"][0]

DATA_DIR = REPO_ROOT / "data" / "processed"
OUT_DIR = Path(__file__).resolve().parent


def cargar_eventos_validos() -> pd.DataFrame:
    files = sorted(glob.glob(str(DATA_DIR / "clean_valid_*.parquet")))
    print(f"Cargando {len(files)} archivos clean_valid_*.parquet...")
    dfs = [pd.read_parquet(f, columns=["uid", "time", "type", "uidType", "location_country"]) for f in files]
    df = pd.concat(dfs, ignore_index=True)
    print(f"Total filas: {len(df):,}")
    df = df.sort_values(["uid", "time"], kind="mergesort").reset_index(drop=True)
    return df


def replay(df: pd.DataFrame, artifacts) -> pd.DataFrame:
    """Recorre cada uid en orden cronologico, reproduciendo exactamente el
    camino de hybrid_service._mutate (sin backdating -- no aplica offline,
    los datos ya vienen ordenados) para is_anomaly_iso / is_anomaly_lstm_user
    / coverage / blend por evento. Devuelve un DataFrame evento-a-evento."""
    w_iso = artifacts.config["w_iso"]

    records = []
    uid_col = df["uid"].to_numpy()
    time_col = df["time"].to_numpy()
    type_col = df["type"].to_numpy()
    uidtype_col = df["uidType"].to_numpy()
    country_col = df["location_country"].to_numpy()

    n = len(df)
    start_idx = 0
    n_uids = df["uid"].nunique()
    processed_uids = 0
    t0 = time.time()

    while start_idx < n:
        end_idx = start_idx
        current_uid = uid_col[start_idx]
        while end_idx < n and uid_col[end_idx] == current_uid:
            end_idx += 1

        iso_day = IsoDayState()
        lstm_state = LstmState()
        last_time = None
        last_country = None
        last_type = None
        total_events = 0

        for i in range(start_idx, end_idx):
            ts = pd.Timestamp(time_col[i])
            if ts.tzinfo is None:
                ts = ts.tz_localize("UTC")
            event_type = type_col[i]
            country = country_col[i]
            uid_type = uidtype_col[i]
            event_date = ts.date().isoformat()

            total_events += 1

            event = {
                "type": event_type,
                "time": ts.isoformat(),
                "location": {"countryCode": country},
            }
            iso_day, feature_dict = update_daily_aggregate(iso_day, event, event_date)
            iso_result = score_isoforest(feature_dict, artifacts)

            lstm_features = compute_lstm_event_features(
                ts.to_pydatetime(), event_type, country,
                last_time, last_country, last_type,
                artifacts.type_encoding,
            )
            lstm_state, _chunk = update_lstm_buffer(lstm_state, lstm_features, artifacts)
            last_time, last_country, last_type = ts.to_pydatetime(), country, event_type

            lstm_risk = compute_lstm_user_risk(lstm_state, artifacts)
            coverage = determine_coverage(uid_type, total_events, lstm_state.chunks_completed)

            if coverage == COBERTURA_COMPLETA:
                blend = float(
                    score_common.combine_weighted_average(
                        np.array([iso_result.risk_score_iso]), np.array([lstm_risk.lstm_risk_user]), w_iso
                    )[0]
                )
                is_anom_iso = iso_result.is_anomaly
                is_anom_lstm = lstm_risk.is_anomaly_lstm_user
            else:
                blend = None
                is_anom_iso = None
                is_anom_lstm = None

            records.append((
                current_uid, event_date, ts, coverage, is_anom_iso, is_anom_lstm, blend,
            ))

        start_idx = end_idx
        processed_uids += 1
        if processed_uids % 50 == 0:
            elapsed = time.time() - t0
            print(f"  {processed_uids}/{n_uids} uids procesados ({elapsed:.0f}s)")

    return pd.DataFrame(
        records,
        columns=["uid", "event_date", "event_time", "coverage", "is_anomaly_iso", "is_anomaly_lstm_user", "blend"],
    )


def clasificar_dias(events: pd.DataFrame) -> pd.DataFrame:
    """Por (uid, event_date), solo entre eventos COBERTURA_COMPLETA:
    - day_iso_any / day_lstm_any: disparo de cada modelo en algun evento del dia
    - last_is_anom_iso / last_is_anom_lstm: flags del ULTIMO evento cronologico
      del dia (el que efectivamente sobreescribe last_day_score)
    - last_blend: blend del ultimo evento del dia
    """
    completa = events[events["coverage"] == COBERTURA_COMPLETA].copy()
    completa = completa.sort_values(["uid", "event_date", "event_time"])

    grouped = completa.groupby(["uid", "event_date"])
    day_rows = grouped.agg(
        day_iso_any=("is_anomaly_iso", "any"),
        day_lstm_any=("is_anomaly_lstm_user", "any"),
        last_is_anom_iso=("is_anomaly_iso", "last"),
        last_is_anom_lstm=("is_anomaly_lstm_user", "last"),
        last_blend=("blend", "last"),
        n_eventos_dia=("blend", "size"),
    ).reset_index()

    day_rows["piso_dispara"] = day_rows["day_iso_any"] | day_rows["day_lstm_any"]
    day_rows["ambos_modelos"] = day_rows["day_iso_any"] & day_rows["day_lstm_any"]
    day_rows["last_piso"] = day_rows["last_is_anom_iso"] | day_rows["last_is_anom_lstm"]
    return day_rows


def main():
    artifacts = _build_artifacts()
    df = cargar_eventos_validos()
    events = replay(df, artifacts)
    events.to_parquet(OUT_DIR / "replay_events_full.parquet", index=False)
    print(f"Eventos replayed: {len(events):,}, guardado en replay_events_full.parquet")

    days = clasificar_dias(events)
    days.to_parquet(OUT_DIR / "replay_days_classified.parquet", index=False)

    single_model_days = days[days["piso_dispara"] & ~days["ambos_modelos"]].copy()
    both_days = days[days["ambos_modelos"]].copy()

    print(f"\nTotal uid-dias en COBERTURA_COMPLETA: {len(days):,}")
    print(f"uid-dias con piso disparado por UN SOLO modelo: {len(single_model_days):,}")
    print(f"uid-dias con piso disparado por AMBOS modelos (excluidos del analisis A/B): {len(both_days):,}")

    diluidos = single_model_days[single_model_days["last_blend"] < ANCLA_PISO_MINIMO]
    print(f"\nDe los {len(single_model_days):,} dias de un solo modelo:")
    print(f"  Diluidos (last_blend < {ANCLA_PISO_MINIMO}): {len(diluidos):,} ({100*len(diluidos)/max(len(single_model_days),1):.1f}%)")

    cat_a = diluidos[diluidos["last_piso"]]
    cat_b = diluidos[~diluidos["last_piso"]]
    print(f"\n  Categoria A (ultimo evento SI dispara piso -- fix YA protege): {len(cat_a):,} ({100*len(cat_a)/max(len(diluidos),1):.1f}% de los diluidos)")
    print(f"  Categoria B (ultimo evento NO dispara, intermedio si -- fix NO protege): {len(cat_b):,} ({100*len(cat_b)/max(len(diluidos),1):.1f}% de los diluidos)")

    diluidos.to_parquet(OUT_DIR / "replay_diluidos_clasificados.parquet", index=False)
    print("\nGuardado replay_days_classified.parquet y replay_diluidos_clasificados.parquet")


if __name__ == "__main__":
    main()
```

Para retomar: correr este script sin interacción (ej. `nohup`/tarea programada, o simplemente dejarlo
en un `run_in_background` sin cortar), idealmente después de aplicar las optimizaciones de la sección
"Recomendación" punto 2. La clasificación A/B y el print final ya calculan exactamente lo que esta
tarea pedía — el bloque `main()` deja tres parquets (`replay_events_full`, `replay_days_classified`,
`replay_diluidos_clasificados`) para auditar el resultado sin volver a correr el replay completo.

## Estado final

Sin cambios de código en `agent/`, `api/`, `frontend/`, `scripts/`. Artefactos regenerados en esta
sesión (`data/feature/*.pkl`, `isoforest_features.parquet`, `lstm_sequences.npy`,
`sequence_uid_map.pkl`) quedan en disco (gitignored, no se comitean) — son insumo directo para retomar
la medición sin repetir la regeneración de Fase3. Único archivo nuevo en el repo: este documento.

"""Agregado diario incremental (uid, día) + scoring IsolationForest.

Decisión B: se recalcula el agregado parcial en cada evento, usando
exactamente las mismas 8 features y el mismo orden con que se entrenó
(Fase3 cell 10-11 / Fase4 cell 1). Al cerrarse el día, el acumulado parcial
coincide con el agregado completo offline — ver hybrid_service.py para cómo
esto se combina con el decaimiento sin romper la recursión.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.scoring.artifacts import Artifacts, score_common
from app.scoring.features import DailyAggregateAccumulator, columnas, feature_set_de
from app.scoring.redis_state import IsoDayState


def _to_accumulator(state: IsoDayState) -> DailyAggregateAccumulator:
    return DailyAggregateAccumulator(
        date=state.date,
        n_events=state.n_events,
        distinct_types=set(state.distinct_types),
        distinct_countries=set(state.distinct_countries),
        n_file_events=state.n_file_events,
        n_login_events=state.n_login_events,
        sum_hours=state.sum_hours,
        n_off_hours=state.n_off_hours,
        type_counts=dict(state.type_counts),
        n_share_events=state.n_share_events,
    )


def _from_accumulator(acc: DailyAggregateAccumulator) -> IsoDayState:
    return IsoDayState(
        date=acc.date,
        n_events=acc.n_events,
        distinct_types=sorted(acc.distinct_types),
        distinct_countries=sorted(acc.distinct_countries),
        n_file_events=acc.n_file_events,
        n_login_events=acc.n_login_events,
        sum_hours=acc.sum_hours,
        n_off_hours=acc.n_off_hours,
        type_counts=dict(acc.type_counts),
        n_share_events=acc.n_share_events,
    )


def update_daily_aggregate(
    state: IsoDayState, event: dict, event_date: str, feature_set: str = "v1", tz: str | None = None,
) -> tuple[IsoDayState, dict[str, float]]:
    """Agrega `event` al acumulado del día. Si `event_date` es un día
    calendario nuevo respecto al que traía `state`, arranca un acumulado
    limpio (el día anterior ya fue cerrado por hybrid_service antes de
    llegar acá)."""
    if state.date != event_date:
        acc = DailyAggregateAccumulator(date=event_date)
    else:
        acc = _to_accumulator(state)

    acc.add_event(event, feature_set, tz)
    return _from_accumulator(acc), acc.as_feature_dict(feature_set)


def feature_dict_desde(state: IsoDayState, feature_set: str = "v1") -> dict[str, float]:
    """Reconstruye las 8 features del día ya acumulado, sin agregar eventos.
    Permite a los endpoints de lectura explicar el último score sin volver a
    procesar el evento."""
    return _to_accumulator(state).as_feature_dict(feature_set)


@dataclass
class IsoForestResult:
    decision_function_raw: float
    is_anomaly: bool
    risk_score_iso: float


def score_isoforest(feature_dict: dict[str, float], artifacts: Artifacts) -> IsoForestResult:
    iso_cols, _ = columnas(feature_set_de(artifacts.config))
    raw_vector = np.array([[feature_dict[col] for col in iso_cols]])
    scaled_vector = artifacts.scaler_isoforest.transform(raw_vector)

    decision_function_raw = float(artifacts.isolation_forest.decision_function(scaled_vector)[0])
    is_anomaly = bool(artifacts.isolation_forest.predict(scaled_vector)[0] == -1)
    risk_score_iso = float(
        score_common.to_risk_percentile(
            np.array([decision_function_raw]), artifacts.iso_train_reference, higher_is_riskier=False
        )[0]
    )
    return IsoForestResult(
        decision_function_raw=decision_function_raw, is_anomaly=is_anomaly, risk_score_iso=risk_score_iso
    )

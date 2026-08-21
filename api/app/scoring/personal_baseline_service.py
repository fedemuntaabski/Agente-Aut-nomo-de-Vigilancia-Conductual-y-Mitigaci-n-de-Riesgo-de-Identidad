"""Baseline personal por-uid, Fase 1 (ver
docs/general/diagnostico_baseline_personal_por_usuario.md).

100% aditivo: actualiza estadisticas Welford (n, mean, m2) por feature y por
uid, pero no participa todavia de risk_score_hibrido_dia / nivel_sugerido /
accion_id / regla_piso -- eso queda para una fase futura no implementada
aca. Se congela (no se actualiza NINGUNA de las 16 features) si el evento
fue marcado anomalo por cualquiera de los dos modelos (is_anomaly_iso o
is_anomaly_lstm_user), para evitar que el propio baseline se corra hacia
comportamiento ya senalado como sospechoso.
"""
from __future__ import annotations

from app.scoring.features import ISOFOREST_FEATURE_COLS, LSTM_SEQUENCE_FEATURES
from app.scoring.redis_state import PersonalBaselineState, WelfordStat


def _update_welford(stat: WelfordStat, x: float) -> WelfordStat:
    n = stat.n + 1
    delta = x - stat.mean
    mean = stat.mean + delta / n
    m2 = stat.m2 + delta * (x - mean)
    return WelfordStat(n=n, mean=mean, m2=m2)


def update_personal_baseline(
    state: PersonalBaselineState,
    iso_feature_dict: dict[str, float],
    lstm_feature_dict: dict[str, float] | None,
    is_anomaly_iso: bool,
    is_anomaly_lstm_user: bool,
) -> PersonalBaselineState:
    """lstm_feature_dict es None cuando el tipo de evento no fue visto en
    train (mismo guard que update_lstm_buffer, lstm_service.py) -- en ese
    caso se actualiza solo la mitad IsoForest."""
    if is_anomaly_iso or is_anomaly_lstm_user:
        return state

    new_iso = {c: _update_welford(state.iso[c], iso_feature_dict[c]) for c in ISOFOREST_FEATURE_COLS}
    new_lstm = dict(state.lstm)
    if lstm_feature_dict is not None:
        new_lstm = {c: _update_welford(state.lstm[c], lstm_feature_dict[c]) for c in LSTM_SEQUENCE_FEATURES}
    return PersonalBaselineState(iso=new_iso, lstm=new_lstm)

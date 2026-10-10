"""Baseline personal por-uid, Fase 1 (ver
docs/general/diagnostico_baseline_personal_por_usuario.md).

Actualiza estadisticas Welford (n, mean, m2) por feature y por uid y, desde
Fase 2a (docs/general/fase2a_blend_personal_por_usuario.md), participa del
score: hybrid_service usa personal_risk_percentile y blend_con_personal para
mezclar el riesgo personal con el poblacional antes de
combine_weighted_average. regla_piso no se ve afectada (sigue usando solo los
flags is_anomaly de los modelos poblacionales). Se congela (no se actualiza NINGUNA de las 16 features) si el evento
fue marcado anomalo por cualquiera de los dos modelos (is_anomaly_iso o
is_anomaly_lstm_user), para evitar que el propio baseline se corra hacia
comportamiento ya senalado como sospechoso.
"""
from __future__ import annotations

import math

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
    iso_cols: list[str] = ISOFOREST_FEATURE_COLS,
    lstm_cols: list[str] = LSTM_SEQUENCE_FEATURES,
) -> PersonalBaselineState:
    """lstm_feature_dict es None cuando el tipo de evento no fue visto en
    train (mismo guard que update_lstm_buffer, lstm_service.py) -- en ese
    caso se actualiza solo la mitad IsoForest."""
    if is_anomaly_iso or is_anomaly_lstm_user:
        return state

    new_iso = {c: _update_welford(state.iso.get(c, WelfordStat()), iso_feature_dict[c]) for c in iso_cols}
    new_lstm = dict(state.lstm)
    if lstm_feature_dict is not None:
        new_lstm = {c: _update_welford(state.lstm.get(c, WelfordStat()), lstm_feature_dict[c]) for c in lstm_cols}
    return PersonalBaselineState(
        iso=new_iso, lstm=new_lstm,
        anchor_iso=state.anchor_iso, anchor_lstm=state.anchor_lstm, anchor_date=state.anchor_date,
    )


def _feature_z(stat: WelfordStat, x: float) -> float | None:
    """z-score de x contra el baseline Welford de una feature. None si el
    baseline todavia no tiene suficientes muestras (n<2, varianza
    indefinida) o si la varianza es 0 (feature constante hasta ahora, no
    hay desviacion estandar valida para dividir)."""
    if stat.n < 2:
        return None
    variance = stat.m2 / (stat.n - 1)
    if variance <= 0:
        return None
    return (x - stat.mean) / math.sqrt(variance)


def _rms_percentile(zs: list[float]) -> float:
    """RMS de z-scores -> percentil 0-100 via CDF normal estandar de dos
    colas (Phi(x) = 0.5*(1+erf(x/sqrt(2)))), mismo criterio de escala
    ('mas alto = mas riesgo', 0-100) que score_common.to_risk_percentile,
    pero parametrico: personal_baseline solo guarda Welford por feature (no
    un historial de scores crudo), asi que no hay percentil empirico
    posible como el que usa la referencia poblacional."""
    rms = math.sqrt(sum(z * z for z in zs) / len(zs))
    phi = 0.5 * (1 + math.erf(rms / math.sqrt(2)))
    return max(0.0, min(100.0, 100.0 * (2 * phi - 1)))


def personal_risk_percentile(
    baseline: dict[str, WelfordStat], feature_cols: list[str], feature_dict: dict[str, float]
) -> float | None:
    """Percentil de riesgo (0-100) del evento/dia actual contra el baseline
    personal del uid, agregando el z-score de cada feature que ya tiene
    suficientes muestras. None si ninguna feature califica todavia (uid sin
    historial personal suficiente para esta mitad iso/lstm)."""
    zs = [z for col in feature_cols if (z := _feature_z(baseline.get(col, WelfordStat()), feature_dict[col])) is not None]
    if not zs:
        return None
    return _rms_percentile(zs)


def blend_con_personal(risk_poblacional: float, risk_personal: float | None, w_personal: float) -> float:
    """Fase 2a (ver docs/general/fase2a_blend_personal_por_usuario.md):
    mezcla el riesgo poblacional con el personal, Opcion A del diagnostico.
    Si risk_personal es None (baseline personal aun sin muestras
    suficientes), devuelve risk_poblacional sin tocar -- equivalente a
    w_personal efectivo 0 sin importar cuantos eventos acumulo el uid."""
    if risk_personal is None:
        return risk_poblacional
    return w_personal * risk_personal + (1 - w_personal) * risk_poblacional

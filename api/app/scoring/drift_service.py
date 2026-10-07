"""Drift alert del baseline personal por-uid, Fase 2b (ver
docs/general/diagnostico_baseline_personal_por_usuario.md, punto 6 del
diagnostico original, Opcion 4).

Fase 1 (personal_baseline_service.update_personal_baseline) puede sufrir
"self-poisoning": si un uid comprometido pasa desapercibido (ningun modelo lo
marca anomalo), su comportamiento malicioso se absorbe como "normal" en el
baseline personal. Este modulo NO resuelve ese problema -- solo lo hace
visible via un chequeo reactivo (mismo patron que hybrid_service._fold_in_
closed_day: sin scheduler, dispara al llegar un evento que cruza una
condicion temporal). No toca risk_score_hibrido_dia/nivel_sugerido/accion_id/
regla_piso -- es una capa de auditoria, no de enforcement.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import date

from app.scoring.features import ISOFOREST_FEATURE_COLS, LSTM_SEQUENCE_FEATURES
from app.scoring.redis_state import PersonalBaselineState, WelfordStat

# Fase 2b, sin evidencia empirica propia -- mismo criterio de transparencia
# que w_iso/vida_media_dias/regla_piso/W_PERSONAL_MAX (CLAUDE.md,
# "Configuracion: fija vs runtime"). Periodo entre rotaciones del ancla.
DRIFT_ROTATION_DAYS = 7

# Corrimiento minimo (en desvios estandar del ancla) para considerar drift.
DRIFT_THRESHOLD_STD = 2.0


@dataclass
class DriftFinding:
    lado: str  # "iso" | "lstm"
    feature: str
    corrimiento_std: float


def _shift_std(anchor_stat: WelfordStat, current_mean: float) -> float | None:
    """Corrimiento de la media actual respecto a la del ancla, en desvios
    estandar DEL ANCLA (Bessel, m2/(n-1), mismo criterio que
    personal_baseline_service._feature_z). None si el ancla no tiene
    suficientes muestras (n<2) o varianza 0 -- sin desvio valido para
    dividir."""
    if anchor_stat.n < 2:
        return None
    variance = anchor_stat.m2 / (anchor_stat.n - 1)
    if variance <= 0:
        return None
    return (current_mean - anchor_stat.mean) / math.sqrt(variance)


def _rotar(baseline: PersonalBaselineState, event_date: str) -> PersonalBaselineState:
    return replace(
        baseline,
        anchor_iso=dict(baseline.iso),
        anchor_lstm=dict(baseline.lstm),
        anchor_date=event_date,
    )


def check_and_rotate_anchor(
    baseline: PersonalBaselineState, event_date: str,
    iso_cols: list[str] = ISOFOREST_FEATURE_COLS, lstm_cols: list[str] = LSTM_SEQUENCE_FEATURES,
) -> tuple[PersonalBaselineState, list[DriftFinding]]:
    """Si el ancla no existe todavia (uid nuevo o blob viejo sin este campo),
    la fija sin comparar -- no hay nada contra que comparar todavia. Si
    pasaron >=DRIFT_ROTATION_DAYS dias desde la ultima rotacion, compara la
    media actual de cada feature contra la del ancla y rota. Si no pasaron
    los dias suficientes, no hace nada (mismo estado, sin findings)."""
    if baseline.anchor_date is None:
        return _rotar(baseline, event_date), []

    dias = (date.fromisoformat(event_date) - date.fromisoformat(baseline.anchor_date)).days
    if dias < DRIFT_ROTATION_DAYS:
        return baseline, []

    findings: list[DriftFinding] = []
    for lado, cols, actual, ancla in (
        ("iso", iso_cols, baseline.iso, baseline.anchor_iso),
        ("lstm", lstm_cols, baseline.lstm, baseline.anchor_lstm),
    ):
        for col in cols:
            if col not in ancla or col not in actual:  # feature set cambiado desde la última rotación
                continue
            shift = _shift_std(ancla[col], actual[col].mean)
            if shift is not None and abs(shift) > DRIFT_THRESHOLD_STD:
                findings.append(DriftFinding(lado=lado, feature=col, corrimiento_std=shift))

    return _rotar(baseline, event_date), findings

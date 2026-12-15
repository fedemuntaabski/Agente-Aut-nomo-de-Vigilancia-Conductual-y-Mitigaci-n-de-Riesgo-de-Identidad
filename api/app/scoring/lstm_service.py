"""Buffer de secuencia LSTM (Decisión A: ventana NO solapada, cada 50 eventos)
+ agregación por usuario de `lstm_risk_user`.

Reproduce Fase3 `build_sequences` (chunks de 50, sin solape, desde el evento 0
de cada uid) evento a evento, y Fase6 (`lstm_risk_user` = percentil del error
de reconstrucción MEDIO acumulado por usuario, no del máximo — ver
`_score_common`/notebook Fase6 para el porqué del sesgo del máximo).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.scoring.artifacts import Artifacts, audit_common, score_common
from app.scoring.features import LstmEventFeatures, columnas, feature_set_de
from app.scoring.redis_state import LstmState

SEQUENCE_LENGTH = 50
LSTM_USER_PERCENTIL_PISO = 95.0


@dataclass
class LstmChunkResult:
    completed: bool
    reconstruction_error: float | None = None  # error del chunk que se acaba de cerrar, si hubo uno


def update_lstm_buffer(state: LstmState, event_features: LstmEventFeatures, artifacts: Artifacts) -> tuple[LstmState, LstmChunkResult]:
    """Agrega el evento al buffer si su tipo fue visto en train (type_encoded
    no es None). Al llegar a 50 eventos corre inferencia sobre el chunk y
    reinicia el buffer — no se generan ventanas solapadas."""
    if event_features.type_encoded is None:
        return state, LstmChunkResult(completed=False)

    buffer = state.buffer + [event_features.as_vector(feature_set_de(artifacts.config))]

    if len(buffer) < SEQUENCE_LENGTH:
        new_state = LstmState(buffer=buffer, chunks_completed=state.chunks_completed, error_sum=state.error_sum)
        return new_state, LstmChunkResult(completed=False)

    reconstruction_error = _score_chunk(buffer, artifacts)
    new_state = LstmState(
        buffer=[],
        chunks_completed=state.chunks_completed + 1,
        error_sum=state.error_sum + reconstruction_error,
    )
    return new_state, LstmChunkResult(completed=True, reconstruction_error=reconstruction_error)


def _score_chunk(buffer: list[list[float]], artifacts: Artifacts) -> float:
    _, lstm_cols = columnas(feature_set_de(artifacts.config))
    raw_array = np.array(buffer, dtype=float)  # (50, n), columnas = lstm_cols del feature set
    assert raw_array.shape == (SEQUENCE_LENGTH, len(lstm_cols))

    scaled = artifacts.scaler_lstm.transform(raw_array)
    x_type = np.round(raw_array[:, 0]).astype(int).reshape(1, SEQUENCE_LENGTH)
    x_numeric = scaled[:, 1:].reshape(1, SEQUENCE_LENGTH, len(lstm_cols) - 1)

    error = audit_common.reconstruction_error(artifacts.lstm_autoencoder, artifacts.lstm_get_target, x_type, x_numeric)
    return float(error[0])


@dataclass
class LstmUserRisk:
    lstm_risk_user: float | None
    is_anomaly_lstm_user: bool


def compute_lstm_user_risk(state: LstmState, artifacts: Artifacts) -> LstmUserRisk:
    if state.chunks_completed == 0:
        return LstmUserRisk(lstm_risk_user=None, is_anomaly_lstm_user=False)

    mean_error = state.error_sum / state.chunks_completed
    risk = float(
        score_common.to_risk_percentile(
            np.array([mean_error]), artifacts.lstm_user_mean_error_train_reference, higher_is_riskier=True
        )[0]
    )
    return LstmUserRisk(lstm_risk_user=risk, is_anomaly_lstm_user=risk > LSTM_USER_PERCENTIL_PISO)

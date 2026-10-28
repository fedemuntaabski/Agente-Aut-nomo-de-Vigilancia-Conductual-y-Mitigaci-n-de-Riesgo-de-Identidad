"""Funciones reutilizables para el score híbrido de confianza (Fase 6).

Reúne la normalización percentil validada en Auditoria3_normalizacion_scores.ipynb,
los métodos de combinación IsoForest+LSTM y el decaimiento temporal, para que
Fase6_score_hibrido.ipynb no duplique esta lógica.
"""
import os
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_DIR = SCRIPTS_DIR.parent  # entradas (data/processed, user_profile_entropy.csv): siempre del repo

# Parametrización del pipeline (Fase3-6 + export_train_references.py). Sin
# variables de entorno, todo queda igual que antes: salidas en la raíz del
# repo y feature set "v1". PFI_OUTPUT_ROOT relativo se resuelve contra el repo.
FEATURE_SET = os.environ.get("PFI_FEATURE_SET", "v1")
OUTPUT_ROOT = (REPO_DIR / os.environ.get("PFI_OUTPUT_ROOT", ".")).resolve()

FEATURE_DIR = OUTPUT_ROOT / "data" / "feature"
ISOFOREST_MODEL_DIR = OUTPUT_ROOT / "scripts" / "models"  # artefactos de Fase4/Fase5

OUTPUT_DATA_DIR = OUTPUT_ROOT / "data" / "processed" / "score_hibrido"
OUTPUT_MODEL_DIR = OUTPUT_ROOT / "models" / "score_hibrido"
OUTPUT_REPORT_DIR = OUTPUT_ROOT / "reports" / "score_hibrido"

# Feature set v2 (docs/analysis/modelos_v2_20261008.md). Fuente única: los
# notebooks y api/app/scoring/features.py leen estas constantes.
CORTE_TEMPORAL = "2021-08-02"  # último día de train (p80 de Fase4), inclusive
TZ_DATOS = "Europe/Vienna"     # CLUE-LDS: hora local para avg_hour/off_hours_ratio
FILE_TYPES_V2 = frozenset({
    "file_accessed", "file_copied", "file_created", "file_deleted",
    "file_renamed", "file_updated", "file_written",
})
SHARE_TYPES_V2 = frozenset({
    "shared_email", "shared_group", "shared_link", "shared_user",
    "public_share_accessed", "public_share_expiration_date_changed",
    "public_share_password_changed", "public_share_update_permission",
})
LOGIN_TYPES = frozenset({"login_attempt", "login_successful", "login_failed"})
ISO_COLS_V2 = [
    "n_events", "n_distinct_types", "n_file_events", "n_share_events",
    "n_login_events", "avg_hour", "off_hours_ratio", "type_entropy",
]
LSTM_COLS_V2 = [
    "type_encoded", "hour_sin", "hour_cos", "dow_sin", "dow_cos",
    "time_delta_sec", "type_changed",
]

DEFAULT_THRESHOLDS = {
    "bajo": (0.0, 40.0),
    "medio": (40.0, 70.0),
    "alto": (70.0, 90.0),
    "critico": (90.0, 100.0001),
}

NIVEL_ORDEN = ["bajo", "medio", "alto", "critico"]


def to_risk_percentile(raw_scores: np.ndarray, train_reference: np.ndarray, higher_is_riskier: bool) -> np.ndarray:
    """Percentil empírico (0-100) de cada score dentro de la distribución de train.
    Rank-based, no Min-Max (necesario por la cola extrema del LSTM). Siempre
    devuelve 'más alto = más riesgo', igual criterio que Auditoria3."""
    oriented_ref = np.sort(train_reference if higher_is_riskier else -train_reference)
    oriented_query = raw_scores if higher_is_riskier else -raw_scores
    ranks = np.searchsorted(oriented_ref, oriented_query, side="right")
    return 100.0 * ranks / len(oriented_ref)


def combine_weighted_average(risk_iso: np.ndarray, risk_lstm: np.ndarray, w_iso: float = 0.5) -> np.ndarray:
    return w_iso * risk_iso + (1 - w_iso) * risk_lstm


def combine_max(risk_iso: np.ndarray, risk_lstm: np.ndarray) -> np.ndarray:
    return np.maximum(risk_iso, risk_lstm)


def combine_noisy_or(risk_iso: np.ndarray, risk_lstm: np.ndarray) -> np.ndarray:
    """1-(1-p_iso)(1-p_lstm) tratando risk/100 como pseudo-probabilidad de riesgo."""
    p_iso, p_lstm = risk_iso / 100.0, risk_lstm / 100.0
    return 100.0 * (1 - (1 - p_iso) * (1 - p_lstm))


def apply_temporal_decay(dates: pd.Series, scores: pd.Series, half_life_days: float) -> np.ndarray:
    """score_t = w_t*score_evento_actual + (1-w_t)*score_(t-1), con
    w_t = 1 - 0.5**(delta_dias/vida_media). Generaliza el alpha fijo clásico
    para tolerar huecos irregulares entre días con actividad: si delta_dias
    == vida_media, w_t=0.5 (un solo paso clásico); tras una inactividad larga
    w_t -> 1 y el historial deja de pesar.

    `dates` y `scores` deben venir ordenados cronológicamente y pertenecer a
    un único uid.
    """
    if half_life_days <= 0:
        raise ValueError(f"half_life_days debe ser positivo, recibido {half_life_days}")

    dates = pd.to_datetime(pd.Series(dates).reset_index(drop=True))
    scores = pd.Series(scores).reset_index(drop=True).astype(float)
    decayed = scores.copy()
    for i in range(1, len(decayed)):
        # Evento anterior al ancla (delta < 0): w=0, no aporta ni extrapola fuera de [0, 100].
        delta_days = max((dates.iloc[i] - dates.iloc[i - 1]).days, 0)
        weight = 1 - 0.5 ** (delta_days / half_life_days)
        decayed.iloc[i] = weight * scores.iloc[i] + (1 - weight) * decayed.iloc[i - 1]
    return decayed.to_numpy()


def assign_nivel(score: float, thresholds: dict = DEFAULT_THRESHOLDS) -> str:
    for nivel, (low, high) in thresholds.items():
        if low <= score < high:
            return nivel
    raise ValueError(f"score {score} fuera de rango de thresholds {thresholds}")


def assign_nivel_con_piso(
    score: float,
    is_anomaly_iso: bool,
    is_anomaly_lstm_user: bool,
    thresholds: dict = DEFAULT_THRESHOLDS,
    nivel_piso: str = "alto",
) -> str:
    """Igual que assign_nivel, pero aplica una regla de piso: si IsoForest o
    LSTM ya marcaron is_anomaly de forma independiente, el nivel no puede
    quedar por debajo de `nivel_piso` aunque el promedio ponderado lo diluya.
    No degrada niveles ya superiores al piso (ej. no baja "critico" a "alto")."""
    nivel_base = assign_nivel(score, thresholds)
    if not (is_anomaly_iso or is_anomaly_lstm_user):
        return nivel_base
    if nivel_piso not in thresholds:
        raise ValueError(
            f"nivel_piso {nivel_piso!r} no esta entre los niveles configurados {list(thresholds)}"
        )
    nivel_orden = [nivel for nivel, _ in sorted(thresholds.items(), key=lambda kv: kv[1][0])]
    if nivel_orden.index(nivel_base) < nivel_orden.index(nivel_piso):
        return nivel_piso
    return nivel_base


# Clasificación de usuarios por comportamiento (U-1, docs/revision_modelos_20261028/15b_usuarios_clue.md).
# Fase2 la usa solo con PFI_CLASIFICACION=comportamiento; sin el flag sigue el corte por volumen total.
SERVICE_ACCOUNT_VOLUME_THRESHOLD = 500_000
LOW_ACTIVITY_THRESHOLD = 20


def clasificar_comportamiento(total_events, dias, horas_dia_med, pct_fuera_horario, pct_fin_de_semana,
                              tipo_top_pct) -> str:
    """'low_activity' | 'service_account' (patrón de máquina) | 'valid' (patrón humano).

    Máquina = al menos 30 días activos y alguna de: (a) mediana de horas distintas por día >= 18 (corre todo el día);
    (b) >= 40 % de eventos fuera de horario y >= 20 % en fin de semana, con >= 4 horas por día (una persona que entra
    1 hora de noche no es una tarea); (c) >= 10 horas por día con un único tipo de evento >= 90 % (sincronización o
    polling); (d) >= 90 % fuera de horario (tarea nocturna); (e) >= 1.000 eventos por hora activa (volumen que una
    persona no genera). Umbrales fijados revisando a mano los 32 uids de la frontera y los que cambian de categoría,
    sin mirar scores ni etiquetas."""
    if total_events < LOW_ACTIVITY_THRESHOLD:
        return "low_activity"
    maquina = dias >= 30 and (
        horas_dia_med >= 18
        or (pct_fuera_horario >= 0.4 and pct_fin_de_semana >= 0.2 and horas_dia_med >= 4)
        or (horas_dia_med >= 10 and tipo_top_pct >= 0.9)
        or pct_fuera_horario >= 0.9
        or total_events / dias / max(horas_dia_med, 1) >= 1000
    )
    return "service_account" if maquina else "valid"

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
CORTE_TEMPORAL = os.environ.get("PFI_CORTE_TEMPORAL", "2021-08-02")  # último día de train, inclusive (R-5)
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


def clasificar_por_volumen(total_events) -> str:
    """Regla historica de Fase1/Fase2/Fase6 (default sin PFI_CLASIFICACION)."""
    if total_events > SERVICE_ACCOUNT_VOLUME_THRESHOLD:
        return "service_account"
    if total_events < LOW_ACTIVITY_THRESHOLD:
        return "low_activity"
    return "valid"


def clasificar_usuarios(profile: pd.DataFrame) -> pd.Series:
    """Categoria por uid de `profile` (columnas uid, total_events). Con PFI_CLASIFICACION=comportamiento usa
    clasificar_comportamiento sobre el perfil de PFI_PERFIL_COMPORTAMIENTO; un uid sin perfil cae a la regla por
    volumen. Una sola definicion para Fase2 y Fase6 (antes Fase6 reclasificaba por volumen y chocaba con Fase2)."""
    if os.environ.get("PFI_CLASIFICACION") != "comportamiento":
        return profile["total_events"].map(clasificar_por_volumen)
    ruta = os.environ.get("PFI_PERFIL_COMPORTAMIENTO") or REPO_DIR / "data/sandbox/20261028/f1b/perfil_comportamiento.csv"
    perfil = pd.read_csv(ruta).set_index("uid")

    def una(uid, total):
        if uid not in perfil.index:
            return clasificar_por_volumen(total)
        r = perfil.loc[uid]
        return clasificar_comportamiento(total, r.dias, r.horas_dia_med, r.pct_fuera_horario, r.pct_fin_de_semana,
                                         r.tipo_top_pct)

    return pd.Series([una(u, t) for u, t in zip(profile["uid"], profile["total_events"])], index=profile.index)


# Perfil de identidad por usuario: cadena de Markov en línea (tercer modelo, reemplazo del LSTM detrás de
# SCORING_TERCER_MODELO=markov). Variante elegida en docs/revision_modelos_20261028/15_markov_afinado.md: orden 2
# con backoff a orden 1 y a la distribución poblacional, símbolo = tipo x franja de 6 h (hora local), perfil con los
# días de los últimos 90 (mínimo 3). Score de un día = LLR media por transición, población - usuario (> 0 = el día
# se explica peor con el perfil propio que con el de todos). Una sola definición para el pipeline
# (export_markov_reference.py) y la API (app/scoring/markov_service.py).
MARKOV_ALPHA = 1.0
MARKOV_VENTANA_DIAS = 90
MARKOV_MIN_DIAS = 3
MARKOV_FRANJAS = 4
MARKOV_INICIO = -1  # estado de inicio de día (contexto de las dos primeras transiciones)
MARKOV_OTRO = "__otro__"  # tipo no visto en el entrenamiento


def markov_simbolo(tipo_idx: int, hora_local: int) -> int:
    return tipo_idx * MARKOV_FRANJAS + hora_local * MARKOV_FRANJAS // 24


def markov_conteos(transiciones: dict) -> tuple[dict, dict, dict, dict]:
    """{(a, b, c): n} -> (n2, r2, n1, r1): conteos de orden 2 y 1 y sus totales por contexto."""
    n2, r2, n1, r1 = {}, {}, {}, {}
    for (a, b, c), n in transiciones.items():
        n2[(a, b, c)] = n
        r2[(a, b)] = r2.get((a, b), 0) + n
        n1[(b, c)] = n1.get((b, c), 0) + n
        r1[b] = r1.get(b, 0) + n
    return n2, r2, n1, r1


def markov_logp(conteos: tuple, q: np.ndarray, a: int, b: int, c: int, alpha: float = MARKOV_ALPHA) -> float:
    """log p(c | a, b) con backoff: orden 2 -> orden 1 -> q (distribución poblacional de símbolos)."""
    n2, r2, n1, r1 = conteos
    p1 = (n1.get((b, c), 0) + alpha * q[c]) / (r1.get(b, 0) + alpha)
    return float(np.log((n2.get((a, b, c), 0) + alpha * p1) / (r2.get((a, b), 0) + alpha)))


def markov_calibrar(score_max: np.ndarray | float, nudos: list) -> np.ndarray:
    """Mapea max(percentil ISO, percentil Markov) a la escala 0-100 de los umbrales: los nudos son los cuantiles
    0,80 / 0,95 / 0,99 de ese máximo en días reales de entrenamiento, así medio/alto/crítico = 20 % / 5 % / 1 % de
    los días reales (presupuesto de FPR de 11_protocolo.md)."""
    xp = np.maximum.accumulate(np.array([0.0, *nudos, 100.0]) + np.arange(5) * 1e-9)
    return np.interp(score_max, xp, [0.0, 40.0, 70.0, 90.0, 100.0])


def corte_para(fechas: pd.Series):
    """CORTE_TEMPORAL en el tipo de la columna de fechas (date de Python o Timestamp). Reemplaza el percentil 80
    dinámico de Fase3/4/6 (R-5, docs/revision_modelos_20261028/17_reentrenamiento_corregido.md): con los datos
    actuales el p80 era exactamente 2021-08-02; con datos nuevos el p80 se mueve y el gate rechazaba todo."""
    c = pd.Timestamp(CORTE_TEMPORAL)
    return c if pd.api.types.is_datetime64_any_dtype(fechas) else c.date()

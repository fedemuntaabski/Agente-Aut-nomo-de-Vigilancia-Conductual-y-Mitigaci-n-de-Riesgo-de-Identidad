"""Carga read-only, una sola vez, de los artefactos ya entrenados (Fase 3-6).

No reentrena ni refitea nada: solo joblib.load / load_model / pickle.load
sobre los artefactos que ya existen en el repo. Reusa `_score_common` y
`_audit_common` de scripts/ (agregando scripts/ a sys.path) en vez de duplicar
las fórmulas de normalización/decaimiento/inferencia LSTM.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

if os.environ.get("SCORING_TERCER_MODELO", "").strip().lower() == "lstm":
    import tensorflow  # noqa: F401  (camino v1: en Windows tiene que cargar antes que numpy/pandas)

import joblib
import numpy as np

from app.scoring.paths import REPO_ROOT

SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import _audit_common as audit_common  # noqa: E402 (requiere el sys.path.insert de arriba)
import _score_common as score_common  # noqa: E402 (reexportado para los servicios)

FEATURE_DIR = REPO_ROOT / "data" / "feature"
ISOFOREST_MODEL_DIR = SCRIPTS_DIR / "models"
SCORE_HIBRIDO_MODEL_DIR = REPO_ROOT / "models" / "score_hibrido"

# Paths reales de cada artefacto, para que /health pueda verificar contra el
# filesystem al momento de la consulta (no solo el flag "cargado en memoria").
ARTIFACT_PATHS: dict[str, Path] = {
    "isolation_forest": ISOFOREST_MODEL_DIR / "isolation_forest.joblib",
    "lstm_autoencoder": ISOFOREST_MODEL_DIR / "lstm_autoencoder.keras",
    "scaler_isoforest": FEATURE_DIR / "scaler_isoforest.pkl",
    "scaler_lstm": FEATURE_DIR / "scaler_lstm.pkl",
    "type_encoding": FEATURE_DIR / "type_encoding.pkl",
    "lstm_threshold": ISOFOREST_MODEL_DIR / "lstm_threshold.pkl",
    "config_score_hibrido": SCORE_HIBRIDO_MODEL_DIR / "config_score_hibrido.json",
    "iso_train_reference": SCORE_HIBRIDO_MODEL_DIR / "iso_train_reference.pkl",
    "lstm_user_mean_error_train_reference": SCORE_HIBRIDO_MODEL_DIR / "lstm_user_mean_error_train_reference.pkl",
}


@dataclass
class Artifacts:
    isolation_forest: object
    scaler_isoforest: object
    # lstm_*/scaler_lstm: None salvo con SCORING_TERCER_MODELO=lstm.
    lstm_autoencoder: object
    lstm_get_target: Callable[[np.ndarray, np.ndarray], np.ndarray] | None
    scaler_lstm: object
    type_encoding: dict[str, int]
    lstm_threshold: float | None
    config: dict
    iso_train_reference: np.ndarray
    lstm_user_mean_error_train_reference: np.ndarray | None
    # Referencia del tercer modelo (markov_service.MarkovReferencia), None con SCORING_TERCER_MODELO=lstm.
    # No esta en ARTIFACT_PATHS: si falta el archivo, la carga falla con FileNotFoundError al arrancar.
    markov: object | None = None
    # Nudos de calibracion del camino `iso` (ISO + novedad, sin Markov); None en los otros caminos.
    nudos_iso: list | None = None


_artifacts: Artifacts | None = None


def _build_artifacts() -> Artifacts:
    """Construye un `Artifacts` nuevo desde disco, sin tocar `_artifacts`.
    Toda la carga ocurre en variables locales; el caller decide si y como
    asignar el resultado al global — reusado por `load_artifacts()` (solo
    si todavia no hay nada cargado) y por `reload_artifacts()` (RF-21,
    siempre reconstruye)."""
    isolation_forest = joblib.load(ISOFOREST_MODEL_DIR / "isolation_forest.joblib")
    with open(FEATURE_DIR / "scaler_isoforest.pkl", "rb") as f:
        scaler_isoforest = pickle.load(f)

    from app.scoring import markov_service  # import diferido: markov_service importa este modulo
    con_lstm = not markov_service.tercer_modelo_markov()
    lstm_autoencoder = lstm_get_target = scaler_lstm = lstm_threshold = lstm_user_mean_error_train_reference = None
    if con_lstm:
        lstm_autoencoder = audit_common.load_autoencoder()
        lstm_get_target = audit_common.build_get_target(lstm_autoencoder)
        with open(FEATURE_DIR / "scaler_lstm.pkl", "rb") as f:
            scaler_lstm = pickle.load(f)
    with open(FEATURE_DIR / "type_encoding.pkl", "rb") as f:
        type_encoding = pickle.load(f)
    # lstm_threshold NO participa del calculo de anomalia LSTM (eso lo hace
    # LSTM_USER_PERCENTIL_PISO en lstm_service.py) y son magnitudes distintas:
    # este es un umbral de error de reconstruccion crudo (p95 train, escala
    # ~0.1) mientras que el piso opera sobre un percentil 0-100. Se descarto
    # a proposito en Fase6_score_hibrido.ipynb (comparar la media de error
    # por usuario contra un umbral de secuencia individual no es robusto a
    # outliers). Se sigue cargando solo para el chequeo de presencia en /health.
    if con_lstm:
        with open(ISOFOREST_MODEL_DIR / "lstm_threshold.pkl", "rb") as f:
            lstm_threshold = float(pickle.load(f))

    with open(SCORE_HIBRIDO_MODEL_DIR / "config_score_hibrido.json", encoding="utf-8") as f:
        config = json.load(f)
    with open(SCORE_HIBRIDO_MODEL_DIR / "iso_train_reference.pkl", "rb") as f:
        iso_train_reference = pickle.load(f)
    if con_lstm:
        with open(SCORE_HIBRIDO_MODEL_DIR / "lstm_user_mean_error_train_reference.pkl", "rb") as f:
            lstm_user_mean_error_train_reference = pickle.load(f)

    return Artifacts(
        isolation_forest=isolation_forest,
        scaler_isoforest=scaler_isoforest,
        lstm_autoencoder=lstm_autoencoder,
        lstm_get_target=lstm_get_target,
        scaler_lstm=scaler_lstm,
        type_encoding=type_encoding,
        lstm_threshold=lstm_threshold,
        config=config,
        iso_train_reference=iso_train_reference,
        lstm_user_mean_error_train_reference=lstm_user_mean_error_train_reference,
        markov=markov_service.cargar_referencia() if markov_service.usa_markov() else None,
        nudos_iso=markov_service.cargar_nudos_iso() if markov_service.camino() == "iso" else None,
    )


def load_artifacts() -> Artifacts:
    """Carga todos los artefactos en memoria. Llamar una sola vez desde el
    lifespan de la app; llamadas posteriores devuelven la misma instancia
    (no-op si ya hay algo cargado — para forzar una recarga real usar
    `reload_artifacts()`, RF-21)."""
    global _artifacts
    if _artifacts is not None:
        return _artifacts
    _artifacts = _build_artifacts()
    return _artifacts


def reload_artifacts() -> Artifacts:
    """RF-21: reconstruye todos los artefactos desde disco y reasigna
    `_artifacts`, ignorando el guard de `load_artifacts()`. Llamar
    solamente despues de confirmar (via `metricas_service.comparar_y_promover`)
    que el modelo nuevo iguala o mejora al vigente. Seguro sin lock: cada
    campo se construye en variables locales de `_build_artifacts()` y la
    reasignacion final es un swap de referencia unico (atomico por el GIL
    de CPython) — ningun servicio cachea campos individuales de `Artifacts`
    por fuera del objeto, todos llaman `get_artifacts()` fresco en cada uso
    (confirmado en docs/general/rf21_diagnostico_metricas_hotswap.md)."""
    global _artifacts
    _artifacts = _build_artifacts()
    return _artifacts


def get_artifacts() -> Artifacts:
    if _artifacts is None:
        raise RuntimeError("Artefactos no cargados todavia: llamar a load_artifacts() en el startup de la app.")
    return _artifacts

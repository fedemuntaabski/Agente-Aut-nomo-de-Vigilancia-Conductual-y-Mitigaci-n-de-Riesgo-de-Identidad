"""Utilidades de solo lectura para recargar el pipeline LSTM guardado en Fase 5
(modelo, split de usuarios, secuencias) sin reentrenar. Usado por los notebooks
de auditoría (Auditoria3/4/5) para evitar duplicar la lógica de reconstrucción
de X_type/X_numeric y del target de reconstrucción en cada notebook.
"""
from pathlib import Path
import pickle

import numpy as np

import _score_common as sc

FEATURE_DIR = sc.FEATURE_DIR      # default: <repo>/data/feature (PFI_OUTPUT_ROOT lo mueve)
MODEL_DIR = sc.ISOFOREST_MODEL_DIR  # default: <repo>/scripts/models


def load_lstm_split_arrays() -> dict:
    """Reconstruye X_type/X_numeric por split (train/val/test), igual que Fase5 cells 1-3."""
    X_sequences = np.load(FEATURE_DIR / "lstm_sequences.npy")
    with open(FEATURE_DIR / "sequence_uid_map.pkl", "rb") as f:
        sequence_uid_map = np.array(pickle.load(f))
    with open(FEATURE_DIR / "scaler_lstm.pkl", "rb") as f:
        scaler_lstm = pickle.load(f)
    if sc.FEATURE_SET == "v2":
        # v2: split temporal por secuencia (Fase3), no por usuario
        split_seq = np.load(FEATURE_DIR / "lstm_split_seq.npy", allow_pickle=True)
    else:
        with open(MODEL_DIR / "lstm_split_users.pkl", "rb") as f:
            split_users = pickle.load(f)

    n_seq, seq_len, n_feat = X_sequences.shape
    X_flat_original = scaler_lstm.inverse_transform(X_sequences.reshape(-1, n_feat))
    X_original = X_flat_original.reshape(n_seq, seq_len, n_feat)
    X_type = np.round(X_original[:, :, 0]).astype(int)
    X_numeric = X_sequences[:, :, 1:]

    splits = {}
    masks = ({name: split_seq == name for name in ("train", "val", "test")} if sc.FEATURE_SET == "v2"
             else {name: np.isin(sequence_uid_map, list(uids)) for name, uids in split_users.items()})
    for name, mask in masks.items():
        splits[name] = {
            "X_type": X_type[mask],
            "X_numeric": X_numeric[mask],
            "uids": sequence_uid_map[mask],
            "mask": mask,
        }
    return splits


def load_autoencoder():
    from tensorflow.keras.models import load_model  # diferido: el camino sin LSTM no importa TensorFlow
    return load_model(MODEL_DIR / "lstm_autoencoder.keras")


def build_get_target(autoencoder):
    """Réplica de get_target() de Fase5 cell 5: embedding congelado + numéricas."""
    from tensorflow.keras.models import Model
    embedding_layer = autoencoder.get_layer("type_embedding")
    embedding_extractor = Model(inputs=autoencoder.input[0], outputs=embedding_layer.output)

    def get_target(X_type_data: np.ndarray, X_num_data: np.ndarray) -> np.ndarray:
        emb = embedding_extractor.predict(X_type_data, batch_size=256, verbose=0)
        return np.concatenate([emb, X_num_data], axis=-1)

    return get_target


def reconstruction_error(autoencoder, get_target, X_type: np.ndarray, X_numeric: np.ndarray) -> np.ndarray:
    """Error de reconstrucción por secuencia, igual fórmula que Fase5 cell 8."""
    Y = get_target(X_type, X_numeric)
    Y_pred = autoencoder.predict([X_type, X_numeric], batch_size=256, verbose=0)
    return np.mean(np.square(Y - Y_pred), axis=(1, 2))

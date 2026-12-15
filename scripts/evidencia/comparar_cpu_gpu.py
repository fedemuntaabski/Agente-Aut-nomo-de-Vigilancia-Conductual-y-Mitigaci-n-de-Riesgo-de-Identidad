"""Paridad CPU vs GPU del LSTM vigente: compara los errores de reconstruccion de test guardados por
tiempos_lstm_cpu_gpu.py (data/sandbox/20261023/err_test_{cpu,gpu}.npy) y las predicciones binarias con el umbral vigente."""
import pickle
from pathlib import Path

import numpy as np

R = Path(__file__).resolve().parents[2]
a, b = (np.load(R / f"data/sandbox/20261023/err_test_{m}.npy") for m in ("cpu", "gpu"))
thr = float(pickle.load(open(R / "scripts/models/lstm_threshold.pkl", "rb")))
d = np.abs(a - b)
print(f"n={len(a)} | dif abs max {d.max():.3e} | dif rel max {np.max(d / np.maximum(a, 1e-12)):.3e}")
print(f"anomalias CPU {int((a > thr).sum())} | GPU {int((b > thr).sum())} | predicciones que cambian {int(((a > thr) != (b > thr)).sum())}")

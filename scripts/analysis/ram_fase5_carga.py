"""Pico de RAM de la carga/preparacion de Fase5 (celdas 1-3: np.load + inverse_transform + split), con y sin mmap.
No entrena. python scripts/analysis/ram_fase5_carga.py [mmap|full]  -> imprime pico RSS del proceso (GB)"""
import pickle
import sys
from pathlib import Path

import numpy as np
import psutil

REPO = Path(__file__).resolve().parents[2]
D = REPO / "data" / "feature"
modo = sys.argv[1]
X = np.load(D / "lstm_sequences.npy", mmap_mode="r" if modo == "mmap" else None)
uids = np.array(pickle.load(open(D / "sequence_uid_map.pkl", "rb")))
sc = pickle.load(open(D / "scaler_lstm.pkl", "rb"))
n, L, F = X.shape
Xo = sc.inverse_transform(X.reshape(-1, F)).reshape(n, L, F)
Xt, Xn = np.round(Xo[:, :, 0]).astype(int), X[:, :, 1:]
split = pickle.load(open(REPO / "scripts/models/lstm_split_users.pkl", "rb"))
m = np.isin(uids, list(split["train"]))
a, b = Xt[m], Xn[m]
p = psutil.Process()
print(modo, "pico RSS (peak_wset) GB:", round(p.memory_info().peak_wset / 2**30, 2), "| checksum", float(b.sum()))

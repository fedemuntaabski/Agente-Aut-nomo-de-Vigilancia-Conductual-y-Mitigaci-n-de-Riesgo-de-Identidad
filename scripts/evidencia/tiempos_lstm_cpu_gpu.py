"""Tiempo de 1 epoca y del puntuado del LSTM v1 (copia en memoria del modelo vigente; NO se guarda nada).

    python scripts/evidencia/tiempos_lstm_cpu_gpu.py SALIDA.json [cpu|gpu]
`cpu` oculta la GPU (CUDA_VISIBLE_DEVICES=-1). Guarda tambien los errores de reconstruccion de test para comparar
CPU contra GPU (paridad binaria con el umbral vigente) con --comparar A.npy B.npy.
"""
import json
import os
import pickle
import sys
import time
from pathlib import Path

modo = sys.argv[2] if len(sys.argv) > 2 else "cpu"
if modo == "cpu":
    os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import _audit_common as ac  # noqa: E402

import numpy as np  # noqa: E402
import tensorflow as tf  # noqa: E402

gpus = tf.config.list_physical_devices("GPU")
X = np.load(ac.FEATURE_DIR / "lstm_sequences.npy", mmap_mode="r")
uids = np.array(pickle.load(open(ac.FEATURE_DIR / "sequence_uid_map.pkl", "rb")))
split = pickle.load(open(ac.MODEL_DIR / "lstm_split_users.pkl", "rb"))
sc = pickle.load(open(ac.FEATURE_DIR / "scaler_lstm.pkl", "rb"))
thr = float(pickle.load(open(ac.MODEL_DIR / "lstm_threshold.pkl", "rb")))
m_tr, m_te = (np.isin(uids, list(split[k])) for k in ("train", "test"))
def partes(mask):
    a = np.asarray(X[mask])
    t = np.round(sc.inverse_transform(a.reshape(-1, a.shape[2])).reshape(a.shape)[:, :, 0]).astype(int)
    return t, a[:, :, 1:]
xt_te, xn_te = partes(m_te)
ae = ac.load_autoencoder()
gt = ac.build_get_target(ae)
ac.reconstruction_error(ae, gt, xt_te[:256], xn_te[:256])  # calentamiento
t0 = time.time()
e = ac.reconstruction_error(ae, gt, xt_te, xn_te)
t_punt = time.time() - t0
np.save(REPO / f"data/sandbox/20261023/err_test_{modo}.npy", e)
xt_tr, xn_tr = partes(m_tr)
y_tr = gt(xt_tr, xn_tr)
ae.compile(optimizer="adam", loss="mse")
ae.fit([xt_tr[:2048], xn_tr[:2048]], y_tr[:2048], epochs=1, batch_size=128, verbose=0)  # calentamiento
t0 = time.time()
ae.fit([xt_tr, xn_tr], y_tr, epochs=1, batch_size=128, verbose=0)
t_ep = time.time() - t0
res = {"modo": modo, "gpus_visibles": [g.name for g in gpus], "tf": tf.__version__, "n_train": int(m_tr.sum()), "n_test": int(m_te.sum()),
       "segundos_puntuado_test": round(t_punt, 2), "segundos_1_epoca_train": round(t_ep, 2), "umbral": thr,
       "anomalias_test_umbral_vigente": int((e > thr).sum())}
Path(sys.argv[1]).write_text(json.dumps(res, indent=1))
print(res)

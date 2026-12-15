"""Auditoria de notebooks, punto 3: fuga del StandardScaler del LSTM v1 (Fase3 celda 8: fit_transform sobre TODAS
las secuencias, test incluido) y pertenencia de las victimas HOLDOUT al split del LSTM v1.

Solo lectura de artefactos de produccion. Re-escala las secuencias de test con un scaler ajustado solo sobre train
y mide cuanto cambia el error de reconstruccion con el MISMO autoencoder (medida de sensibilidad: el modelo se
entreno con el scaler "global"). De HOLDOUT solo se mira pertenencia de uid a train/val/test, no metricas.

    python scripts/evidencia/auditoria_fuga_scaler_lstm.py data/sandbox/20261023/fuga_scaler_lstm.json
"""
import json
import pickle
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import _audit_common as ac  # noqa: E402  (importa tensorflow antes que pandas/sklearn)

import numpy as np  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

X = np.load(ac.FEATURE_DIR / "lstm_sequences.npy")
uids = np.array(pickle.load(open(ac.FEATURE_DIR / "sequence_uid_map.pkl", "rb")))
sc_all = pickle.load(open(ac.FEATURE_DIR / "scaler_lstm.pkl", "rb"))
split = pickle.load(open(ac.MODEL_DIR / "lstm_split_users.pkl", "rb"))
thr = float(pickle.load(open(ac.MODEL_DIR / "lstm_threshold.pkl", "rb")))
n, L, F = X.shape
raw = sc_all.inverse_transform(X.reshape(-1, F)).reshape(n, L, F)
del X
m_tr, m_te = (np.isin(uids, list(split[k])) for k in ("train", "test"))
sc_tr = StandardScaler().fit(raw[m_tr].reshape(-1, F))
res = {"secuencias": int(n), "train": int(m_tr.sum()), "test": int(m_te.sum()), "umbral_p95_train": thr,
       "scaler_all_mean": sc_all.mean_.tolist(), "scaler_all_scale": sc_all.scale_.tolist(),
       "scaler_train_mean": sc_tr.mean_.tolist(), "scaler_train_scale": sc_tr.scale_.tolist(),
       "max_dif_rel_scale": float(np.max(np.abs(sc_tr.scale_ / sc_all.scale_ - 1)))}

ae = ac.load_autoencoder()
gt = ac.build_get_target(ae)
rt = raw[m_te]
x_type = np.round(rt[:, :, 0]).astype(int)
def err(sc):  # error con el mismo modelo, columnas numericas re-escaladas
    num = sc.transform(rt.reshape(-1, F)).reshape(rt.shape)[:, :, 1:]
    return ac.reconstruction_error(ae, gt, x_type, num)
e_all, e_tr = err(sc_all), err(sc_tr)
rel = np.abs(e_tr - e_all) / np.maximum(e_all, 1e-12)
res.update({
    "test_err_medio_scaler_all": float(e_all.mean()), "test_err_medio_scaler_train": float(e_tr.mean()),
    "test_err_mediana_scaler_all": float(np.median(e_all)), "test_err_mediana_scaler_train": float(np.median(e_tr)),
    "cambio_rel_mediano": float(np.median(rel)), "cambio_rel_p95": float(np.quantile(rel, .95)),
    "spearman": float(spearmanr(e_all, e_tr)[0]),
    "anom_umbral_vigente_all": int((e_all > thr).sum()), "anom_umbral_vigente_train": int((e_tr > thr).sum()),
    "predicciones_que_cambian": int(((e_all > thr) != (e_tr > thr)).sum()),
    # mismo percentil 95 del propio error de train para cada scaler (comparable)
})
# HOLDOUT: solo pertenencia al split
man = json.load(open(REPO / "data/benchmark/ampliado/manifest.json"))
ho = [u for u in man["holdout"]]
ho = [h["uid"] if isinstance(h, dict) else h for h in ho]
en = {k: sum(1 for u in ho if u in split[k]) for k in ("train", "val", "test")}
res["holdout_total_manifest"] = len(ho)
res["holdout_con_secuencias"] = int(sum(1 for u in ho if u in set(uids)))
res["holdout_en_split_lstm"] = en
res["holdout_in_sample_train_o_val"] = en["train"] + en["val"]
Path(sys.argv[1]).write_text(json.dumps(res, indent=1), encoding="utf-8")
print({k: v for k, v in res.items() if not k.startswith("scaler_")})

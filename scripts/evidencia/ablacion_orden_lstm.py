"""Verificacion B (a), sesion 2026-10-06: ¿el orden de los 50 pasos importa
cuando se saca country_changed del medio?

Sobre TODO el split test del LSTM (usuarios de scripts/models/lstm_split_users.pkl)
compara el error de reconstruccion original contra el de la misma secuencia con
los 50 pasos permutados al azar (misma permutacion para tipo y numericas), en
tres condiciones:
  1. original;
  2. country_changed neutralizado: todos los pasos con el valor escalado de
     "sin cambio", (0 - mean) / scale de scaler_lstm;
  3. solo las secuencias sin ningun cambio de pais.
Reporta Spearman(error original, error permutado) y el cambio del error medio.
Solo lectura: no reentrena ni escribe artefactos.

Uso (desde la raiz del repo): python scripts/evidencia/ablacion_orden_lstm.py
"""
import pickle
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import _audit_common as ac  # noqa: E402  (importa tensorflow antes que pandas/scipy)

import numpy as np  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402

SEED = 42
IDX_COUNTRY = 6  # posicion de country_changed en LSTM_SEQUENCE_FEATURES (features.py)


def permutar(X_type, X_num, rng):
    idx = np.argsort(rng.random(X_type.shape), axis=1)  # una permutacion por secuencia
    return np.take_along_axis(X_type, idx, axis=1), np.take_along_axis(X_num, idx[:, :, None], axis=1)


def main() -> None:
    t0 = time.monotonic()
    test = ac.load_lstm_split_arrays()["test"]
    X_type, X_num = test["X_type"], test["X_numeric"]
    with open(ac.FEATURE_DIR / "scaler_lstm.pkl", "rb") as f:
        scaler = pickle.load(f)
    mean, scale = scaler.mean_[IDX_COUNTRY], scaler.scale_[IDX_COUNTRY]
    sin_cambio = (0.0 - mean) / scale
    j = IDX_COUNTRY - 1  # X_numeric no incluye type_encoded
    cambio_raw = X_num[:, :, j] * scale + mean
    sin_cambio_pais = (cambio_raw < 0.5).all(axis=1)
    print(f"test: {len(X_type)} secuencias, {len(set(test['uids']))} usuarios; "
          f"sin ningun cambio de pais: {sin_cambio_pais.sum()} ({sin_cambio_pais.mean():.1%}); "
          f"valor escalado 'sin cambio' = {sin_cambio:.5f}")

    model = ac.load_autoencoder()
    get_target = ac.build_get_target(model)

    def err(xt, xn):
        return ac.reconstruction_error(model, get_target, xt, xn)

    X_num_neutro = X_num.copy()
    X_num_neutro[:, :, j] = sin_cambio

    filas = []
    for nombre, xt, xn in [("1. original", X_type, X_num), ("2. country_changed neutralizado", X_type, X_num_neutro)]:
        e_orig = err(xt, xn)
        e_perm = err(*permutar(xt, xn, np.random.default_rng(SEED)))
        filas.append((nombre, e_orig, e_perm))
        if nombre.startswith("1."):
            # 3 = subconjunto de 1 (mismas entradas, mismos errores, misma permutacion)
            filas.append(("3. solo secuencias sin cambio de pais", e_orig[sin_cambio_pais], e_perm[sin_cambio_pais]))
        print(f"  {nombre}: listo ({time.monotonic() - t0:.0f}s)", flush=True)

    print("\n| condicion | n | Spearman(orig, perm) | error medio orig | error medio perm | Δ medio | Δ % |"
          " mediana orig | mediana perm |")
    print("|---|---|---|---|---|---|---|---|---|")
    for nombre, a, b in filas:
        rho = spearmanr(a, b).statistic
        print(f"| {nombre} | {len(a)} | {rho:.4f} | {a.mean():.5f} | {b.mean():.5f} | {b.mean() - a.mean():+.5f} | "
              f"{(b.mean() / a.mean() - 1):+.1%} | {np.median(a):.5f} | {np.median(b):.5f} |")
    print(f"\ntiempo total: {time.monotonic() - t0:.0f}s")


if __name__ == "__main__":
    main()

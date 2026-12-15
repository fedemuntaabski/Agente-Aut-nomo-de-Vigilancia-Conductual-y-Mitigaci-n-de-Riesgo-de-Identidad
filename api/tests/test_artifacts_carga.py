"""artifacts.py: carga desde disco, recarga en caliente y error si no se cargo.

Se escriben archivos reales (pickle/joblib/json) en un directorio temporal y se
apuntan las constantes de ruta del modulo ahi; solo se reemplaza la carga del
autoencoder Keras (necesita TensorFlow y el modelo real). No se toca el disco del
repo ni los artefactos productivos.
"""
import json
import os
import pickle
import sys

import joblib
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.scoring import artifacts  # noqa: E402


@pytest.fixture
def dirs_temporales(tmp_path, monkeypatch):
    modelos, feature, hibrido = tmp_path / "models", tmp_path / "feature", tmp_path / "hibrido"
    for d in (modelos, feature, hibrido):
        d.mkdir()
    monkeypatch.setattr(artifacts, "ISOFOREST_MODEL_DIR", modelos)
    monkeypatch.setattr(artifacts, "FEATURE_DIR", feature)
    monkeypatch.setattr(artifacts, "SCORE_HIBRIDO_MODEL_DIR", hibrido)
    monkeypatch.setattr(artifacts.audit_common, "load_autoencoder", lambda: "autoencoder")
    monkeypatch.setattr(artifacts.audit_common, "build_get_target", lambda ae: f"target({ae})")
    monkeypatch.setattr(artifacts, "_artifacts", None)  # se restaura al terminar el test
    return modelos, feature, hibrido


def _escribir(dirs, version="a"):
    modelos, feature, hibrido = dirs
    joblib.dump({"iso": version}, modelos / "isolation_forest.joblib")
    for nombre, valor in (("scaler_isoforest", f"si-{version}"), ("scaler_lstm", f"sl-{version}"),
                          ("type_encoding", {"file_written": 1})):
        with open(feature / f"{nombre}.pkl", "wb") as f:
            pickle.dump(valor, f)
    with open(modelos / "lstm_threshold.pkl", "wb") as f:
        pickle.dump(0.25, f)
    (hibrido / "config_score_hibrido.json").write_text(json.dumps({"w_iso": 0.5, "v": version}), encoding="utf-8")
    for nombre, valor in (("iso_train_reference", [1.0, 2.0]), ("lstm_user_mean_error_train_reference", [3.0])):
        with open(hibrido / f"{nombre}.pkl", "wb") as f:
            pickle.dump(valor, f)


@pytest.mark.usefixtures("camino_v1")
def test_build_arma_cada_campo_desde_su_archivo(dirs_temporales):
    _escribir(dirs_temporales)
    a = artifacts._build_artifacts()
    assert a.isolation_forest == {"iso": "a"}
    assert (a.scaler_isoforest, a.scaler_lstm) == ("si-a", "sl-a")
    assert a.type_encoding == {"file_written": 1}
    assert a.lstm_autoencoder == "autoencoder" and a.lstm_get_target == "target(autoencoder)"
    assert a.lstm_threshold == 0.25 and isinstance(a.lstm_threshold, float)
    assert a.config == {"w_iso": 0.5, "v": "a"}
    assert a.iso_train_reference == [1.0, 2.0] and a.lstm_user_mean_error_train_reference == [3.0]


@pytest.mark.usefixtures("camino_v1")
def test_build_con_un_archivo_faltante_nombra_el_archivo(dirs_temporales):
    _escribir(dirs_temporales)
    (dirs_temporales[1] / "scaler_lstm.pkl").unlink()
    with pytest.raises(FileNotFoundError, match="scaler_lstm.pkl"):
        artifacts._build_artifacts()


def test_load_es_idempotente_y_no_relee_el_disco(dirs_temporales):
    _escribir(dirs_temporales, "a")
    primero = artifacts.load_artifacts()
    _escribir(dirs_temporales, "b")  # cambia el disco: load no debe notarlo
    assert artifacts.load_artifacts() is primero
    assert artifacts.get_artifacts().config["v"] == "a"


def test_reload_reconstruye_y_reemplaza(dirs_temporales):
    _escribir(dirs_temporales, "a")
    viejo = artifacts.load_artifacts()
    _escribir(dirs_temporales, "b")
    nuevo = artifacts.reload_artifacts()
    assert nuevo is not viejo and nuevo.config["v"] == "b"
    assert artifacts.get_artifacts() is nuevo


def test_reload_fallido_conserva_el_set_anterior(dirs_temporales):
    _escribir(dirs_temporales, "a")
    vigente = artifacts.load_artifacts()
    (dirs_temporales[2] / "iso_train_reference.pkl").unlink()
    with pytest.raises(FileNotFoundError):
        artifacts.reload_artifacts()
    assert artifacts.get_artifacts() is vigente


def test_get_sin_cargar_levanta_runtime_error(monkeypatch):
    monkeypatch.setattr(artifacts, "_artifacts", None)
    with pytest.raises(RuntimeError, match="no cargados"):
        artifacts.get_artifacts()

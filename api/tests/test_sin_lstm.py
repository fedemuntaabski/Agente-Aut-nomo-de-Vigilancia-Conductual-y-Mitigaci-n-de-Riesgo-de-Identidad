"""Camino por defecto sin LSTM: no importa TensorFlow y falla claro sin markov_reference.json."""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parents[1]
REF = API_DIR.parent / "models/score_hibrido/markov_reference.json"


def _correr(codigo, **env):
    e = {**os.environ, "SCORING_FAKE_REDIS": "1", "SCORING_TERCER_MODELO": "", **env}
    return subprocess.run([sys.executable, "-c", codigo], cwd=API_DIR, env=e, capture_output=True, text=True, timeout=120)


def test_default_no_importa_tensorflow():
    # sys.modules[...] = None: un import de tensorflow fallaria aunque este instalado
    r = _correr("import sys; sys.modules['tensorflow'] = None\nimport app.scoring.main\nassert sys.modules['tensorflow'] is None")
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(importlib.util.find_spec("tensorflow") is None, reason="sin api/requirements-lstm.txt")
def test_lstm_importa_tensorflow_antes_que_numpy():
    r = _correr("import sys\nfrom app.scoring import artifacts\nassert sys.modules.get('tensorflow') is not None",
                SCORING_TERCER_MODELO="lstm")
    assert r.returncode == 0, r.stderr


@pytest.mark.skipif(not REF.exists(), reason="sin artefactos de modelo")
def test_default_arranca_y_health_no_exige_lstm():
    codigo = (
        "import sys; sys.modules['tensorflow'] = None\n"
        "from fastapi.testclient import TestClient\n"
        "from app.scoring.main import app\n"
        "with TestClient(app) as c:\n"
        "    d = c.get('/health').json()\n"
        "print(d)\n"
        "assert d['artefactos_cargados'] and all(d['detalle'].values()) and 'lstm_autoencoder' not in d['detalle']\n"
    )
    r = _correr(codigo, SCORING_DISABLE_SCHEDULER="1")
    assert r.returncode == 0, r.stdout + r.stderr


def test_sin_referencia_markov_falla_claro(tmp_path):
    from app.scoring import artifacts, markov_service
    with pytest.raises(FileNotFoundError):
        markov_service.cargar_referencia(tmp_path / "no_existe.json")
    assert artifacts.ARTIFACT_PATHS["lstm_autoencoder"].name == "lstm_autoencoder.keras"  # los 9 siguen listados


def test_pipeline_por_defecto_sin_fase5_ni_fase6(monkeypatch, tmp_path):
    from app.scoring import reentrenamiento_scheduler as sched
    monkeypatch.setenv("SCORING_TERCER_MODELO", "")
    cmds = sched.construir_comandos_pipeline(tmp_path)
    texto = " ".join(" ".join(c) for c in cmds)
    assert "Fase4_forest" in texto and "Fase5" not in texto and "Fase6_score" not in texto and "Auditoria2" not in texto
    assert cmds[-4][-1].endswith("fase6_sin_lstm.py") and cmds[-3][-1] == "--solo-iso" and cmds[-2][-1].endswith("export_iso_calibracion.py") and cmds[-1][-1].endswith("export_markov_reference.py")
    monkeypatch.setenv("SCORING_TERCER_MODELO", "lstm")
    texto = " ".join(" ".join(c) for c in sched.construir_comandos_pipeline(tmp_path))
    assert "Fase5" in texto and "fase6_sin_lstm" not in texto and "--solo-iso" not in texto

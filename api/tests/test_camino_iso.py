"""Camino `iso` de SCORING_TERCER_MODELO: ISO + novedad, sin Markov (noveno /goal, 66_markov_retiro.md)."""
import json

import numpy as np

from app.scoring import markov_service as ms
from app.scoring.artifacts import score_common as sc
from app.scoring.hybrid_service import construir_motivo, w_iso_efectivo


class _Art:
    config = {"w_iso": 0.5}

    def __init__(self, nudos):
        self.nudos_iso = nudos


def test_camino_por_valor_de_flag(monkeypatch):
    for v, sin_lstm, markov in (("lstm", False, False), ("markov", True, True), ("iso", True, False), ("ISO ", True, False)):
        monkeypatch.setenv("SCORING_TERCER_MODELO", v)
        assert ms.tercer_modelo_markov() is sin_lstm and ms.usa_markov() is markov


def test_cargar_nudos_iso(tmp_path, monkeypatch):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"nudos": [80.0, 95.0, 99.0]}), encoding="utf-8")
    monkeypatch.setenv("SCORING_ISO_CALIBRACION", str(p))
    assert ms.cargar_nudos_iso() == [80.0, 95.0, 99.0]


def test_nudos_mapean_a_umbrales():
    np.testing.assert_allclose(sc.markov_calibrar(np.array([80.0, 95.0, 99.0]), [80.0, 95.0, 99.0]), [40.0, 70.0, 90.0])


def test_w_iso_y_motivo():
    assert w_iso_efectivo("completa", _Art([1, 2, 3])) == 1.0
    assert w_iso_efectivo("completa", _Art(None)) == 0.5
    assert "ISO calibrado" in construir_motivo(False, 1.0, False, iso_solo=True)
    assert "cobertura parcial" in construir_motivo(False, 1.0, False)

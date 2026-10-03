"""Reglas de scoring puras, sin artefactos de modelo: _score_common y la
validacion de umbrales. Corre en CI sin --ignore.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

# score_common sale de artifacts (ya resuelve scripts/ en sys.path); importarlo antes que
# pandas evita el DLL load failed de TensorFlow en Windows.
from app.scoring.artifacts import score_common as sc  # noqa: E402
from app.scoring.config_store import _validate_umbrales  # noqa: E402


# --- punto 3: techo del ultimo nivel -----------------------------------

def test_techo_100_exacto_se_rechaza():
    umbrales = {"bajo": (0.0, 40.0), "medio": (40.0, 70.0), "alto": (70.0, 100.0)}
    with pytest.raises(ValueError, match="> 100.0"):
        _validate_umbrales(umbrales)


def test_techo_mayor_a_100_se_acepta_y_score_100_cae_en_el_ultimo_nivel():
    _validate_umbrales(sc.DEFAULT_THRESHOLDS)
    assert sc.assign_nivel(100.0, sc.DEFAULT_THRESHOLDS) == "critico"


# --- punto 4: decaimiento con delta negativo ---------------------------

def test_decay_delta_negativo_se_trata_como_cero():
    out = sc.apply_temporal_decay(["2026-01-10", "2026-01-09"], [80.0, 20.0], 3.0)
    assert out[1] == pytest.approx(80.0)  # el evento tardio no aporta (antes: 95.6)


def test_decay_sin_regresion_delta_cero_y_una_vida_media():
    assert sc.apply_temporal_decay(["2026-01-10", "2026-01-10"], [80.0, 20.0], 3.0)[1] == pytest.approx(80.0)
    assert sc.apply_temporal_decay(["2026-01-10", "2026-01-13"], [80.0, 20.0], 3.0)[1] == pytest.approx(50.0)

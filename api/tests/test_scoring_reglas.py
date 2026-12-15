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


# --- punto 6: regla de piso (assign_nivel_con_piso) --------------------

U4 = sc.DEFAULT_THRESHOLDS
U3 = {"bajo": (0.0, 40.0), "alto": (40.0, 80.0), "critico": (80.0, 100.0001)}
U6 = {"n1": (0.0, 20.0), "n2": (20.0, 40.0), "alto": (40.0, 60.0),
      "n4": (60.0, 75.0), "n5": (75.0, 90.0), "n6": (90.0, 100.0001)}


@pytest.mark.parametrize("iso,lstm,esperado", [
    (False, False, "bajo"),   # ningun modelo marca: nivel base
    (True, False, "alto"),    # OR: alcanza con IsoForest
    (False, True, "alto"),    # ... o con LSTM
    (True, True, "alto"),
])
def test_piso_es_un_or_de_los_dos_modelos(iso, lstm, esperado):
    assert sc.assign_nivel_con_piso(10.0, iso, lstm, U4, "alto") == esperado


def test_piso_no_degrada_niveles_superiores():
    assert sc.assign_nivel_con_piso(95.0, True, True, U4, "alto") == "critico"


@pytest.mark.parametrize("umbrales,esperado_con_piso", [(U3, "alto"), (U4, "alto"), (U6, "alto")])
def test_piso_con_3_4_y_6_niveles(umbrales, esperado_con_piso):
    # `alto` queda en 2.a posicion con 3 niveles y en 3.a con 6: el orden sale de los rangos, no del nombre.
    assert sc.assign_nivel_con_piso(5.0, True, False, umbrales, "alto") == esperado_con_piso
    assert sc.assign_nivel_con_piso(5.0, False, False, umbrales, "alto") == next(iter(umbrales))


def test_piso_con_6_niveles_no_degrada_sobre_el_piso():
    assert sc.assign_nivel_con_piso(95.0, True, False, U6, "alto") == "n6"


def test_piso_ausente_de_los_umbrales_levanta():
    sin_alto = {"bajo": (0.0, 40.0), "medio": (40.0, 70.0), "critico": (70.0, 100.0001)}
    with pytest.raises(ValueError, match="nivel_piso"):
        sc.assign_nivel_con_piso(10.0, True, False, sin_alto, "alto")

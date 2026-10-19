"""Baseline personal (Fase 1/2a): Welford, congelamiento, z-score, percentil y blend.

Funciones puras: sin Redis, sin modelos. Las expectativas se calculan a mano o
contra `statistics`, no contra el propio codigo.
"""
import math
import os
import statistics
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.scoring.features import ISOFOREST_FEATURE_COLS, LSTM_SEQUENCE_FEATURES  # noqa: E402
from app.scoring.personal_baseline_service import (  # noqa: E402
    _feature_z, _rms_percentile, _update_welford, blend_con_personal,
    personal_risk_percentile, update_personal_baseline,
)
from app.scoring.redis_state import PersonalBaselineState, WelfordStat  # noqa: E402


def _dict(cols, valor):
    return {c: valor for c in cols}


def test_welford_coincide_con_media_y_varianza_de_statistics():
    xs = [3.0, 7.0, 7.0, 19.0, 4.5]
    stat = WelfordStat()
    for x in xs:
        stat = _update_welford(stat, x)
    assert stat.n == len(xs)
    assert stat.mean == pytest.approx(statistics.mean(xs))
    assert stat.m2 / (stat.n - 1) == pytest.approx(statistics.variance(xs))


def test_update_actualiza_las_16_features_si_no_hay_anomalia():
    st = update_personal_baseline(
        PersonalBaselineState(), _dict(ISOFOREST_FEATURE_COLS, 2.0), _dict(LSTM_SEQUENCE_FEATURES, 5.0),
        is_anomaly_iso=False, is_anomaly_lstm_user=False,
    )
    assert set(st.iso) == set(ISOFOREST_FEATURE_COLS) and set(st.lstm) == set(LSTM_SEQUENCE_FEATURES)
    assert all(w.n == 1 and w.mean == 2.0 for w in st.iso.values())
    assert all(w.n == 1 and w.mean == 5.0 for w in st.lstm.values())


@pytest.mark.parametrize("iso,lstm", [(True, False), (False, True), (True, True)])
def test_congela_todo_si_cualquiera_de_los_modelos_marca_anomalia(iso, lstm):
    previo = PersonalBaselineState()
    st = update_personal_baseline(
        previo, _dict(ISOFOREST_FEATURE_COLS, 2.0), _dict(LSTM_SEQUENCE_FEATURES, 5.0),
        is_anomaly_iso=iso, is_anomaly_lstm_user=lstm,
    )
    assert st is previo
    assert all(w.n == 0 for w in (*st.iso.values(), *st.lstm.values()))


def test_tipo_de_evento_no_visto_actualiza_solo_la_mitad_iso():
    st = update_personal_baseline(
        PersonalBaselineState(), _dict(ISOFOREST_FEATURE_COLS, 1.0), None,
        is_anomaly_iso=False, is_anomaly_lstm_user=False,
    )
    assert all(st.iso[c].n == 1 for c in ISOFOREST_FEATURE_COLS)
    assert all(w.n == 0 for w in st.lstm.values())


def test_actualizar_conserva_el_ancla_de_drift():
    previo = PersonalBaselineState(anchor_date="2026-10-01")
    st = update_personal_baseline(
        previo, _dict(ISOFOREST_FEATURE_COLS, 1.0), _dict(LSTM_SEQUENCE_FEATURES, 1.0), False, False,
    )
    assert st.anchor_date == "2026-10-01"


def test_feature_z_none_con_menos_de_dos_muestras_o_varianza_cero():
    assert _feature_z(WelfordStat(n=1, mean=4.0, m2=0.0), 9.0) is None
    assert _feature_z(WelfordStat(n=5, mean=4.0, m2=0.0), 9.0) is None


def test_feature_z_valor_conocido():
    # muestras [2, 4, 6]: media 4, varianza muestral 4, desvio 2 -> x=8 da z=2
    stat = WelfordStat(n=3, mean=4.0, m2=8.0)
    assert _feature_z(stat, 8.0) == pytest.approx(2.0)
    assert _feature_z(stat, 0.0) == pytest.approx(-2.0)


def test_rms_percentile_valores_conocidos_y_monotonia():
    assert _rms_percentile([0.0, 0.0]) == 0.0
    # rms=1 -> 100*(2*Phi(1)-1) = 68.27 (regla 68-95-99.7)
    assert _rms_percentile([1.0, -1.0]) == pytest.approx(68.2689, abs=1e-3)
    assert _rms_percentile([1.0]) < _rms_percentile([2.0]) < _rms_percentile([6.0]) <= 100.0
    # el signo no importa: usa el cuadrado
    assert _rms_percentile([-2.0]) == _rms_percentile([2.0])


def test_percentil_personal_none_si_ninguna_feature_califica():
    assert personal_risk_percentile({}, ISOFOREST_FEATURE_COLS, _dict(ISOFOREST_FEATURE_COLS, 1.0)) is None


def test_percentil_personal_agrega_solo_las_features_que_califican():
    col_ok, col_nueva = ISOFOREST_FEATURE_COLS[0], ISOFOREST_FEATURE_COLS[1]
    base = {col_ok: WelfordStat(n=3, mean=4.0, m2=8.0)}  # z=2 para x=8; la otra no tiene baseline
    p = personal_risk_percentile(base, [col_ok, col_nueva], {col_ok: 8.0, col_nueva: 100.0})
    assert p == pytest.approx(_rms_percentile([2.0]))
    assert p == pytest.approx(100 * math.erf(2 / math.sqrt(2)))


def test_blend_extremos_y_caso_sin_personal():
    assert blend_con_personal(80.0, None, 0.7) == 80.0
    assert blend_con_personal(80.0, 20.0, 0.0) == 80.0
    assert blend_con_personal(80.0, 20.0, 1.0) == 20.0
    assert blend_con_personal(80.0, 20.0, 0.5) == pytest.approx(50.0)

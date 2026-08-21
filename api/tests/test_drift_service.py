"""Tests unitarios standalone de drift_service.check_and_rotate_anchor.

Funcion pura, sin I/O -- no requiere Redis/Postgres reales ni levanta la
cadena de imports de TensorFlow (drift_service.py solo importa math,
dataclasses, datetime, app.scoring.features y app.scoring.redis_state).
Mismo patron de sys.path que scripts/run_regression_test.py para poder
importar app.scoring.* sin depender de un pytest.ini/pythonpath.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import math

from app.scoring.drift_service import (
    DRIFT_ROTATION_DAYS,
    DRIFT_THRESHOLD_STD,
    check_and_rotate_anchor,
)
from app.scoring.features import ISOFOREST_FEATURE_COLS, LSTM_SEQUENCE_FEATURES
from app.scoring.redis_state import PersonalBaselineState, WelfordStat

FEATURE = ISOFOREST_FEATURE_COLS[0]  # "n_events" -- feature bajo prueba en todos los casos
EVENT_DATE = "2026-01-15"


def _state(
    anchor_date: str | None,
    iso_current: dict[str, WelfordStat] | None = None,
    anchor_iso: dict[str, WelfordStat] | None = None,
) -> PersonalBaselineState:
    """Arma un PersonalBaselineState con WelfordStat() neutros (n=0) en toda
    feature no pasada explicita -- con n<2 _shift_std las descarta, asi que
    no aportan ruido al caso bajo prueba."""
    iso = {c: WelfordStat() for c in ISOFOREST_FEATURE_COLS}
    lstm = {c: WelfordStat() for c in LSTM_SEQUENCE_FEATURES}
    anchor_iso_full = {c: WelfordStat() for c in ISOFOREST_FEATURE_COLS}
    anchor_lstm_full = {c: WelfordStat() for c in LSTM_SEQUENCE_FEATURES}
    if iso_current:
        iso.update(iso_current)
    if anchor_iso:
        anchor_iso_full.update(anchor_iso)
    return PersonalBaselineState(
        iso=iso,
        lstm=lstm,
        anchor_iso=anchor_iso_full,
        anchor_lstm=anchor_lstm_full,
        anchor_date=anchor_date,
    )


def test_caso_a_sin_ancla_la_fija_sin_comparar():
    baseline = _state(anchor_date=None, iso_current={FEATURE: WelfordStat(n=10, mean=5.0, m2=90.0)})

    nuevo, findings = check_and_rotate_anchor(baseline, EVENT_DATE)

    assert findings == []
    assert nuevo.anchor_date == EVENT_DATE
    assert nuevo.anchor_iso[FEATURE].mean == baseline.iso[FEATURE].mean
    assert nuevo.anchor_iso[FEATURE].n == baseline.iso[FEATURE].n
    assert nuevo.anchor_iso[FEATURE].m2 == baseline.iso[FEATURE].m2


def test_caso_b_menos_de_rotation_days_no_hace_nada():
    dias_previos = DRIFT_ROTATION_DAYS - 1
    anchor_date = "2026-01-11"  # EVENT_DATE - 4 dias (< 7)
    assert (
        __import__("datetime").date.fromisoformat(EVENT_DATE)
        - __import__("datetime").date.fromisoformat(anchor_date)
    ).days == 4
    baseline = _state(
        anchor_date=anchor_date,
        iso_current={FEATURE: WelfordStat(n=10, mean=50.0, m2=90.0)},
        anchor_iso={FEATURE: WelfordStat(n=10, mean=5.0, m2=90.0)},
    )

    nuevo, findings = check_and_rotate_anchor(baseline, EVENT_DATE)

    assert findings == []
    assert nuevo == baseline
    assert dias_previos < DRIFT_ROTATION_DAYS


def test_caso_c_corrimiento_dentro_de_umbral_rota_sin_findings():
    anchor_date = "2026-01-08"  # EVENT_DATE - 7 dias (== DRIFT_ROTATION_DAYS)
    ancla = WelfordStat(n=10, mean=5.0, m2=90.0)  # std = sqrt(90/9) = 3.1623
    std = math.sqrt(ancla.m2 / (ancla.n - 1))
    media_actual = ancla.mean + 1.0 * std  # shift = 1.0, dentro de DRIFT_THRESHOLD_STD=2.0
    baseline = _state(
        anchor_date=anchor_date,
        iso_current={FEATURE: WelfordStat(n=15, mean=media_actual, m2=50.0)},
        anchor_iso={FEATURE: ancla},
    )

    nuevo, findings = check_and_rotate_anchor(baseline, EVENT_DATE)

    assert findings == []
    assert nuevo.anchor_date == EVENT_DATE
    assert nuevo.anchor_iso[FEATURE].mean == media_actual
    assert nuevo.anchor_iso[FEATURE].n == 15


def test_caso_d_corrimiento_sobre_umbral_genera_finding_y_rota():
    anchor_date = "2026-01-08"  # EVENT_DATE - 7 dias
    ancla = WelfordStat(n=10, mean=5.0, m2=90.0)  # std = 3.1623
    std = math.sqrt(ancla.m2 / (ancla.n - 1))
    media_actual = ancla.mean + 5.0 * std  # shift = 5.0, > DRIFT_THRESHOLD_STD=2.0
    baseline = _state(
        anchor_date=anchor_date,
        iso_current={FEATURE: WelfordStat(n=15, mean=media_actual, m2=50.0)},
        anchor_iso={FEATURE: ancla},
    )

    nuevo, findings = check_and_rotate_anchor(baseline, EVENT_DATE)

    assert len(findings) == 1
    finding = findings[0]
    assert finding.lado == "iso"
    assert finding.feature == FEATURE
    assert math.isclose(finding.corrimiento_std, 5.0, rel_tol=1e-9)
    assert nuevo.anchor_date == EVENT_DATE
    assert nuevo.anchor_iso[FEATURE].mean == media_actual


def test_boundary_exactamente_dos_std_no_genera_finding():
    """_shift_std usa '>', no '>=' -- un corrimiento de exactamente
    DRIFT_THRESHOLD_STD no debe contar como drift. m2/n elegidos para que
    std=2.0 sea exacto en float (evita ruido de sqrt en la comparacion)."""
    anchor_date = "2026-01-08"
    ancla = WelfordStat(n=5, mean=10.0, m2=16.0)  # std = sqrt(16/4) = 2.0 exacto
    std = math.sqrt(ancla.m2 / (ancla.n - 1))
    assert std == 2.0
    media_actual = ancla.mean + DRIFT_THRESHOLD_STD * std  # shift = 4.0/2.0 = 2.0 exacto
    baseline = _state(
        anchor_date=anchor_date,
        iso_current={FEATURE: WelfordStat(n=15, mean=media_actual, m2=50.0)},
        anchor_iso={FEATURE: ancla},
    )

    _, findings = check_and_rotate_anchor(baseline, EVENT_DATE)

    assert findings == []

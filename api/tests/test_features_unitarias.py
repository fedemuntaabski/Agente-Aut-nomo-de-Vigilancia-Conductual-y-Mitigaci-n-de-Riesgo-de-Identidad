"""features.py: helpers de feature set, features LSTM por evento y agregado diario.

Funciones puras, sin Redis ni modelos. Los eventos son los minimos que necesita
cada funcion y las expectativas se derivan a mano (fecha de referencia:
2026-10-05 es lunes).
"""
import math
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.scoring import features as F  # noqa: E402


def _ev(tipo, hora_z, pais=None, dia="2026-10-05"):
    ev = {"type": tipo, "time": f"{dia}T{hora_z}Z"}
    if pais:
        ev["location"] = {"countryCode": pais}
    return ev


# --- helpers de feature set ---------------------------------------------------

def test_feature_set_sin_clave_es_v1_y_con_clave_se_respeta():
    assert F.feature_set_de({}) == "v1"
    assert F.feature_set_de({"feature_set": "v2"}) == "v2"


def test_columnas_por_feature_set():
    iso1, lstm1 = F.columnas("v1")
    iso2, lstm2 = F.columnas("v2")
    assert "n_distinct_countries" in iso1 and "country_changed" in lstm1
    assert "n_share_events" in iso2 and "country_changed" not in lstm2
    with pytest.raises(KeyError):
        F.columnas("v3")


def test_zona_horaria_default_y_override(monkeypatch):
    monkeypatch.delenv("SCORING_ZONA_HORARIA", raising=False)
    assert F.zona_horaria() == "America/Argentina/Buenos_Aires"
    monkeypatch.setenv("SCORING_ZONA_HORARIA", "Europe/Vienna")
    assert F.zona_horaria() == "Europe/Vienna"


def test_location_country():
    assert F.location_country({"location": {"countryCode": "AT"}}) == "AT"
    assert F.location_country({"location": {}}) == "unknown"
    assert F.location_country({"location": None}) == "unknown"
    assert F.location_country({}) == "unknown"


def test_parse_event_time_normaliza_a_utc():
    assert F.parse_event_time({"time": "2026-10-05T10:00:00Z"}) == datetime(2026, 10, 5, 10, tzinfo=timezone.utc)
    t = F.parse_event_time({"time": "2026-10-05T10:00:00-03:00"})
    assert t == datetime(2026, 10, 5, 13, tzinfo=timezone.utc) and t.utcoffset() == timedelta(0)


# --- features LSTM por evento -------------------------------------------------

ENC = {"file_written": 3, "login_failed": 7}
LUNES_6 = datetime(2026, 10, 5, 6, tzinfo=timezone.utc)


def test_primer_evento_del_uid():
    f = F.compute_lstm_event_features(LUNES_6, "file_written", "AT", None, None, None, ENC)
    assert f.type_encoded == 3
    assert f.hour_sin == pytest.approx(1.0) and f.hour_cos == pytest.approx(0.0, abs=1e-12)
    assert f.dow_sin == 0.0 and f.dow_cos == 1.0  # lunes
    assert f.time_delta_sec == 0.0
    assert f.country_changed == 0  # sin evento previo no cuenta
    assert f.type_changed == 1  # replica pandas: type != NaN es True


def test_evento_siguiente_delta_y_cambios():
    previo = LUNES_6 - timedelta(seconds=90)
    f = F.compute_lstm_event_features(LUNES_6, "login_failed", "DE", previo, "AT", "file_written", ENC)
    assert f.time_delta_sec == 90.0
    assert f.country_changed == 1 and f.type_changed == 1
    g = F.compute_lstm_event_features(LUNES_6, "file_written", "AT", previo, "AT", "file_written", ENC)
    assert g.country_changed == 0 and g.type_changed == 0


def test_tipo_nunca_visto_en_train_da_type_encoded_none():
    f = F.compute_lstm_event_features(LUNES_6, "tipo_nuevo", "AT", None, None, None, ENC)
    assert f.type_encoded is None


def test_v2_delta_log1p_y_recorte_de_backdated():
    previo = LUNES_6 - timedelta(seconds=99)
    f = F.compute_lstm_event_features(LUNES_6, "file_written", "AT", previo, "AT", "x", ENC, feature_set="v2")
    assert f.time_delta_sec == pytest.approx(math.log1p(99.0))
    futuro = LUNES_6 + timedelta(seconds=50)  # el evento previo es posterior: delta negativo
    g = F.compute_lstm_event_features(LUNES_6, "file_written", "AT", futuro, "AT", "x", ENC, feature_set="v2")
    assert g.time_delta_sec == 0.0


def test_as_vector_v1_tiene_8_y_v2_omite_country_changed():
    f = F.compute_lstm_event_features(
        LUNES_6, "login_failed", "DE", LUNES_6 - timedelta(seconds=10), "AT", "file_written", ENC)
    v1, v2 = f.as_vector(), f.as_vector("v2")
    assert len(v1) == len(F.LSTM_SEQUENCE_FEATURES) == 8
    assert len(v2) == len(F.LSTM_SEQUENCE_FEATURES_V2) == 7
    assert v1[6] == 1.0 and v1[7] == 1.0  # country_changed, type_changed
    assert v2[6] == 1.0 and v2[:6] == v1[:6]


# --- agregado diario IsoForest ------------------------------------------------

def _acc_v1():
    acc = F.DailyAggregateAccumulator(date="2026-10-05")
    acc.add_event(_ev("file_written", "10:00:00", "AT"))
    acc.add_event(_ev("login_failed", "22:00:00", "AT"))   # fuera de horario (>20)
    acc.add_event(_ev("file_accessed", "05:00:00"))        # fuera de horario (<7), sin pais
    return acc


def test_agregado_v1_contadores_y_features():
    d = _acc_v1().as_feature_dict()
    assert list(d) == F.ISOFOREST_FEATURE_COLS
    assert d["n_events"] == 3.0
    assert d["n_distinct_types"] == 3.0
    assert d["n_distinct_countries"] == 2.0  # AT y unknown
    assert d["n_file_events"] == 2.0 and d["n_login_events"] == 1.0
    assert d["avg_hour"] == pytest.approx((10 + 22 + 5) / 3)
    assert d["off_hours_ratio"] == pytest.approx(2 / 3)
    assert d["type_entropy"] == pytest.approx(math.log2(3))


def test_agregado_vacio_da_ceros():
    d = F.DailyAggregateAccumulator(date="2026-10-05").as_feature_dict()
    assert d["n_events"] == 0.0 and d["avg_hour"] == 0.0 and d["off_hours_ratio"] == 0.0
    assert d["type_entropy"] == 0.0
    assert F.DailyAggregateAccumulator(date="x").type_entropy("v2") == 0.0


def test_agregado_v2_cuenta_share_y_usa_la_zona_horaria():
    acc = F.DailyAggregateAccumulator(date="2026-10-05")
    # 23:00Z = 20:00 en Buenos Aires: no es fuera de horario alla (hora > 20 es falso)
    acc.add_event(_ev("file_updated", "23:00:00"), feature_set="v2", tz="America/Argentina/Buenos_Aires")
    acc.add_event(_ev("file_updated", "23:00:00"), feature_set="v2", tz="America/Argentina/Buenos_Aires")
    acc.add_event(_ev("shared_link", "23:00:00"), feature_set="v2", tz="America/Argentina/Buenos_Aires")
    d = acc.as_feature_dict("v2")
    assert list(d) == F.ISOFOREST_FEATURE_COLS_V2
    assert d["n_file_events"] == 2.0  # file_updated solo cuenta en v2
    assert d["n_share_events"] == 1.0
    assert d["avg_hour"] == 20.0 and d["off_hours_ratio"] == 0.0
    esperado = -(2 / 3 * math.log2(2 / 3) + 1 / 3 * math.log2(1 / 3))
    assert d["type_entropy"] == pytest.approx(esperado)


def test_agregado_v1c_es_v1_mas_share_en_utc():
    # v1 sin cambios + n_share_events al final, hora UTC
    acc, acc1 = F.DailyAggregateAccumulator(date="2026-10-05"), F.DailyAggregateAccumulator(date="2026-10-05")
    for e in (_ev("file_updated", "23:00:00"), _ev("shared_link", "23:00:00"), _ev("shared_email", "10:00:00"),
              _ev("public_share_accessed", "11:00:00")):  # la conexion de red del agente no cuenta
        acc.add_event(e, feature_set="v1c")
        acc1.add_event(e)
    d = acc.as_feature_dict("v1c")
    assert list(d) == F.columnas("v1c")[0] == [*F.ISOFOREST_FEATURE_COLS, "n_share_events"]
    assert d["n_share_events"] == 2.0
    assert {k: v for k, v in d.items() if k != "n_share_events"} == acc1.as_feature_dict()
    assert F.columnas("v1c")[1] == F.columnas("v1")[1]
    pytest.importorskip("psutil")  # el job de la API en CI no instala las dependencias del agente
    from agent.collectors import NETWORK_CONNECTION
    assert F.NETWORK_SHARE_TYPE == NETWORK_CONNECTION


def test_misma_hora_en_utc_si_es_fuera_de_horario():
    acc = F.DailyAggregateAccumulator(date="2026-10-05")
    acc.add_event(_ev("file_updated", "23:00:00"), feature_set="v2", tz="UTC")
    assert acc.as_feature_dict("v2")["off_hours_ratio"] == 1.0


def test_v1_no_cuenta_file_updated_como_archivo():
    acc = F.DailyAggregateAccumulator(date="2026-10-05")
    acc.add_event(_ev("file_updated", "10:00:00"))
    assert acc.n_file_events == 0 and acc.n_share_events == 0

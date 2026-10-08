"""Piezas puras del scoring que no necesitan los modelos entrenados: features
por evento (LSTM) y agregado diario (IsoForest), percentil y explicacion del
IsoForest con scaler/modelo falsos, baseline personal Welford + blend, y
deduplicacion de eventos. Corre igual con y sin artefactos (CI)."""
import math
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
import pytest  # noqa: E402

from app.scoring import dedup_service, explainability, isoforest_service  # noqa: E402
from app.scoring import personal_baseline_service as pb  # noqa: E402
from app.scoring.features import (  # noqa: E402
    ISOFOREST_FEATURE_COLS, LSTM_SEQUENCE_FEATURES, DailyAggregateAccumulator, compute_lstm_event_features,
)
from app.scoring.redis_state import IsoDayState, PersonalBaselineState, WelfordStat  # noqa: E402

LUNES_10 = datetime(2026, 10, 5, 10, 0, tzinfo=timezone.utc)


def _ev(tipo, hora=10, pais="AT", minuto=0):
    t = LUNES_10.replace(hour=hora, minute=minuto)
    return {"time": t.isoformat(), "type": tipo, "location": {"countryCode": pais}}


# ---------- features LSTM ----------

def test_lstm_primer_evento_del_uid():
    f = compute_lstm_event_features(LUNES_10, "file_written", "AT", None, None, None, {"file_written": 4})
    assert f.type_encoded == 4
    assert f.time_delta_sec == 0.0
    assert f.country_changed == 0  # sin evento previo no hay cambio de pais
    assert f.type_changed == 1     # replica Fase3: prev_type NaN cuenta como cambio
    assert f.hour_sin == pytest.approx(math.sin(2 * math.pi * 10 / 24))
    assert f.dow_sin == pytest.approx(0.0) and f.dow_cos == pytest.approx(1.0)  # lunes = 0
    assert f.as_vector("v1") == [4.0, f.hour_sin, f.hour_cos, f.dow_sin, f.dow_cos, 0.0, 0.0, 1.0]


def test_lstm_evento_siguiente_cambio_de_pais_y_tipo_no_visto():
    previo = LUNES_10 - timedelta(seconds=90)
    f = compute_lstm_event_features(LUNES_10, "tipo_nuevo", "AR", previo, "AT", "tipo_nuevo", {})
    assert f.time_delta_sec == 90.0
    assert f.country_changed == 1 and f.type_changed == 0
    assert f.type_encoded is None  # update_lstm_buffer lo descarta antes de vectorizar


def test_lstm_v2_log1p_y_backdated_recortado():
    previo = LUNES_10 - timedelta(seconds=99)
    f = compute_lstm_event_features(LUNES_10, "x", "AT", previo, "AT", "x", {"x": 0}, feature_set="v2")
    assert f.time_delta_sec == pytest.approx(math.log1p(99))
    atrasado = compute_lstm_event_features(LUNES_10, "x", "AT", LUNES_10 + timedelta(hours=1), "AT", "x", {"x": 0},
                                           feature_set="v2")
    assert atrasado.time_delta_sec == 0.0
    assert len(f.as_vector("v2")) == 7  # v2 sin country_changed


# ---------- agregado diario IsoForest ----------

def test_agregado_diario_conteos_horario_y_entropia():
    acc = DailyAggregateAccumulator(date="2026-10-05")
    for ev in [_ev("file_written", 6), _ev("file_written", 7), _ev("login_failed", 20, "AR"), _ev("app_enabled", 21)]:
        acc.add_event(ev)
    d = acc.as_feature_dict()
    assert list(d) == ISOFOREST_FEATURE_COLS
    assert d["n_events"] == 4 and d["n_distinct_types"] == 3 and d["n_distinct_countries"] == 2
    assert d["n_file_events"] == 2 and d["n_login_events"] == 1
    assert d["avg_hour"] == pytest.approx((6 + 7 + 20 + 21) / 4)
    assert d["off_hours_ratio"] == 0.5  # 6 y 21 fuera de horario; 7 y 20 dentro
    assert d["type_entropy"] == pytest.approx(1.5)  # p = 1/2, 1/4, 1/4


def test_agregado_vacio_y_entropia_de_un_tipo():
    vacio = DailyAggregateAccumulator(date="2026-10-05")
    assert vacio.as_feature_dict()["avg_hour"] == 0.0 and vacio.type_entropy() == 0.0
    assert vacio.type_entropy("v2") == 0.0
    acc = DailyAggregateAccumulator(date="2026-10-05")
    acc.add_event(_ev("x"))
    acc.add_event(_ev("x"))
    assert acc.type_entropy() == 0.0


def test_agregado_v2_compartidos_archivos_y_zona_horaria():
    acc = DailyAggregateAccumulator(date="2026-10-05")
    for ev in [_ev("file_deleted", 23), _ev("shared_link", 12), _ev("file_written", 12)]:
        acc.add_event(ev, "v2", tz="America/Argentina/Buenos_Aires")
    d = acc.as_feature_dict("v2")
    assert d["n_file_events"] == 2  # file_deleted cuenta en v2, no en v1
    assert d["n_share_events"] == 1
    assert "n_distinct_countries" not in d
    assert d["avg_hour"] == pytest.approx((20 + 9 + 9) / 3)  # UTC-3
    assert d["type_entropy"] == pytest.approx(math.log2(3))


def test_update_daily_aggregate_reinicia_al_cambiar_de_dia():
    estado, d1 = isoforest_service.update_daily_aggregate(IsoDayState(), _ev("file_written"), "2026-10-05")
    estado, d2 = isoforest_service.update_daily_aggregate(estado, _ev("login_failed"), "2026-10-05")
    assert d2["n_events"] == 2 and estado.distinct_types == ["file_written", "login_failed"]
    assert isoforest_service.feature_dict_desde(estado) == d2
    estado, d3 = isoforest_service.update_daily_aggregate(estado, _ev("app_enabled"), "2026-10-06")
    assert estado.date == "2026-10-06" and d3["n_events"] == 1


def _art_iso(decision, prediccion, z):
    return SimpleNamespace(
        config={},
        scaler_isoforest=SimpleNamespace(transform=lambda x: np.array([z])),
        isolation_forest=SimpleNamespace(decision_function=lambda x: np.array([decision]),
                                         predict=lambda x: np.array([prediccion])),
        iso_train_reference=np.linspace(-0.5, 0.5, 101),
    )


def test_score_isoforest_percentil_invertido_y_anomalia():
    feats = {c: 1.0 for c in ISOFOREST_FEATURE_COLS}
    normal = isoforest_service.score_isoforest(feats, _art_iso(0.4, 1, [0.0] * 8))
    raro = isoforest_service.score_isoforest(feats, _art_iso(-0.45, -1, [0.0] * 8))
    assert normal.is_anomaly is False and raro.is_anomaly is True
    assert raro.risk_score_iso > 90 > 15 > normal.risk_score_iso  # decision baja = mas riesgo


def test_explicar_features_top3_por_magnitud_sobre_un_sigma():
    z = [0.5, -3.0, 1.2, 0.99, 2.0, -1.0, 4.4, 0.0]
    expl = explainability.explicar_features({c: 0.0 for c in ISOFOREST_FEATURE_COLS}, _art_iso(0, 1, z))
    assert [(c.feature, c.z_score, c.direccion) for c in expl] == [
        ("off_hours_ratio", 4.4, "por_encima"),
        ("n_distinct_types", -3.0, "por_debajo"),
        ("n_login_events", 2.0, "por_encima"),
    ]
    assert explainability.explicar_features({c: 0.0 for c in ISOFOREST_FEATURE_COLS}, _art_iso(0, 1, [0.5] * 8)) == []


# ---------- baseline personal ----------

def test_welford_coincide_con_numpy():
    xs = [3.0, 7.0, 1.5, 9.25, 4.0]
    stat = WelfordStat()
    for x in xs:
        stat = pb._update_welford(stat, x)
    assert stat.n == 5 and stat.mean == pytest.approx(np.mean(xs))
    assert stat.m2 / (stat.n - 1) == pytest.approx(np.var(xs, ddof=1))


def _dicts(v):
    return {c: v for c in ISOFOREST_FEATURE_COLS}, {c: v for c in LSTM_SEQUENCE_FEATURES}


def test_baseline_se_congela_ante_anomalia():
    estado = PersonalBaselineState()
    iso, lstm = _dicts(1.0)
    assert pb.update_personal_baseline(estado, iso, lstm, True, False) is estado
    assert pb.update_personal_baseline(estado, iso, lstm, False, True) is estado


def test_baseline_sin_features_lstm_actualiza_solo_iso():
    iso, _ = _dicts(2.0)
    nuevo = pb.update_personal_baseline(PersonalBaselineState(), iso, None, False, False)
    assert all(nuevo.iso[c].n == 1 and nuevo.iso[c].mean == 2.0 for c in ISOFOREST_FEATURE_COLS)
    assert all(s.n == 0 for s in nuevo.lstm.values())  # mitad LSTM intacta


def test_feature_z_y_percentil_personal():
    assert pb._feature_z(WelfordStat(n=1, mean=1.0, m2=0.0), 5.0) is None   # n<2
    assert pb._feature_z(WelfordStat(n=5, mean=1.0, m2=0.0), 5.0) is None   # varianza 0
    assert pb._feature_z(WelfordStat(n=5, mean=1.0, m2=4.0), 3.0) == pytest.approx(2.0)
    cols = ["a", "b"]
    assert pb.personal_risk_percentile({}, cols, {"a": 1.0, "b": 1.0}) is None
    base = {"a": WelfordStat(n=5, mean=0.0, m2=4.0), "b": WelfordStat(n=5, mean=0.0, m2=4.0)}
    assert pb.personal_risk_percentile(base, cols, {"a": 0.0, "b": 0.0}) == 0.0
    assert pb.personal_risk_percentile(base, cols, {"a": 1.96, "b": -1.96}) == pytest.approx(95.0, abs=0.01)


def test_blend_con_personal():
    assert pb.blend_con_personal(40.0, None, 0.7) == 40.0
    assert pb.blend_con_personal(40.0, 90.0, 0.7) == pytest.approx(0.7 * 90 + 0.3 * 40)
    assert pb.blend_con_personal(40.0, 90.0, 0.0) == 40.0


# ---------- deduplicacion ----------

def test_hash_ignora_id_y_uidtype_pero_no_params():
    base = {"uid": "u", "time": "2026-10-05T10:00:00+00:00", "type": "file_written", "params": {"file": "a"}}
    h = dedup_service.compute_event_hash(base)
    assert dedup_service.compute_event_hash({**base, "id": 99, "uidType": "name"}) == h
    assert dedup_service.compute_event_hash({**base, "params": {"file": "b"}}) != h


def test_respuesta_cacheada_y_vencida(monkeypatch):
    h = uuid.uuid4().hex
    assert dedup_service.get_cached_response(h) is None
    dedup_service.store_response(h, {"nivel_sugerido": "alto"})
    assert dedup_service.get_cached_response(h) == {"nivel_sugerido": "alto"}
    ahora = dedup_service.time.time()
    monkeypatch.setattr(dedup_service.time, "time", lambda: ahora + dedup_service.DEDUP_TTL_SECONDS + 1)
    assert dedup_service.get_cached_response(h) is None

"""Logica de decision sin modelos reales: clasificacion de cobertura, buffer y
riesgo LSTM (chunk de 50, piso del percentil 95), motivo del score, detalle del
evento, metricas de latencia y el camino sin_score de process_event. El modelo
LSTM se reemplaza por un error de reconstruccion fijo: lo que se verifica es la
logica que lo rodea, no la red."""
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
import pytest  # noqa: E402

from app.scoring import hybrid_service, lstm_service  # noqa: E402
from app.scoring.artifacts import ARTIFACT_PATHS  # noqa: E402
from app.scoring.coverage import (  # noqa: E402
    COBERTURA_COMPLETA, COBERTURA_PARCIAL, COBERTURA_SIN_SCORE, SERVICE_ACCOUNT_VOLUME_THRESHOLD, determine_coverage,
)
from app.scoring.features import LstmEventFeatures  # noqa: E402
from app.scoring.redis_state import LstmState, load_state  # noqa: E402


@pytest.mark.parametrize("uid_type, total, chunks, esperado", [
    ("ipaddress", 10, 3, COBERTURA_SIN_SCORE),
    ("username", SERVICE_ACCOUNT_VOLUME_THRESHOLD + 1, 3, COBERTURA_SIN_SCORE),
    ("username", SERVICE_ACCOUNT_VOLUME_THRESHOLD, 1, COBERTURA_COMPLETA),  # el umbral es estricto (>)
    ("username", 120, 0, COBERTURA_PARCIAL),
    ("username", 49, 0, COBERTURA_PARCIAL),
])
def test_determine_coverage(uid_type, total, chunks, esperado):
    assert determine_coverage(uid_type, total, chunks) == esperado


# ---------- LSTM ----------

def _feat(tipo=3):
    return LstmEventFeatures(type_encoded=tipo, hour_sin=0.1, hour_cos=0.9, dow_sin=0.2, dow_cos=0.8,
                             time_delta_sec=5.0, country_changed=0, type_changed=1)


@pytest.fixture
def artefactos_lstm(monkeypatch):
    """Scaler identidad y error de reconstruccion fijo; registra la forma de la entrada."""
    entradas = []

    def _error(modelo, get_target, x_type, x_numeric):
        entradas.append((x_type.shape, x_numeric.shape))
        return np.array([0.25])
    monkeypatch.setattr(lstm_service, "audit_common", SimpleNamespace(reconstruction_error=_error))
    art = SimpleNamespace(
        config={}, scaler_lstm=SimpleNamespace(transform=lambda a: a), lstm_autoencoder=None, lstm_get_target=None,
        lstm_user_mean_error_train_reference=np.linspace(0.0, 1.0, 101),
    )
    return art, entradas


def test_tipo_no_visto_en_train_no_entra_al_buffer(artefactos_lstm):
    art, _ = artefactos_lstm
    estado = LstmState(buffer=[[0.0] * 8])
    nuevo, res = lstm_service.update_lstm_buffer(estado, _feat(tipo=None), art)
    assert nuevo is estado and res.completed is False


def test_buffer_acumula_hasta_50_y_cierra_un_chunk_sin_solape(artefactos_lstm):
    art, entradas = artefactos_lstm
    estado = LstmState()
    for _ in range(49):
        estado, res = lstm_service.update_lstm_buffer(estado, _feat(), art)
        assert res.completed is False
    assert len(estado.buffer) == 49 and entradas == []
    estado, res = lstm_service.update_lstm_buffer(estado, _feat(), art)
    assert res.completed is True and res.reconstruction_error == 0.25
    assert estado.buffer == [] and estado.chunks_completed == 1 and estado.error_sum == 0.25
    assert entradas == [((1, 50), (1, 50, 7))]  # tipo aparte, 7 numericas (v1)


def test_riesgo_usuario_sin_chunks_es_none(artefactos_lstm):
    art, _ = artefactos_lstm
    r = lstm_service.compute_lstm_user_risk(LstmState(), art)
    assert r.lstm_risk_user is None and r.is_anomaly_lstm_user is False


@pytest.mark.parametrize("error_sum, chunks, anomalo", [
    (0.50, 1, False),   # media 0.50 -> percentil ~51
    (1.90, 2, False),   # media 0.95 -> percentil 95.0: el piso es estricto (>95)
    (1.94, 2, True),    # media 0.97 -> percentil ~98
])
def test_riesgo_usuario_media_acumulada_y_piso(artefactos_lstm, error_sum, chunks, anomalo):
    art, _ = artefactos_lstm
    r = lstm_service.compute_lstm_user_risk(LstmState(chunks_completed=chunks, error_sum=error_sum), art)
    esperado = 100.0 * np.searchsorted(art.lstm_user_mean_error_train_reference, error_sum / chunks, side="right") / 101
    assert r.lstm_risk_user == pytest.approx(esperado)
    assert r.is_anomaly_lstm_user is anomalo


# ---------- hybrid_service: piezas puras ----------

@pytest.mark.parametrize("piso, w_iso, atenuada, esperado", [
    (False, 0.5, False, "Score combinado ISO/LSTM."),
    (True, 1.0, False, "Piso aplicado. Score ajustado 100% a ISO por cobertura parcial."),
    (True, 0.5, True, "Piso aplicado. Score combinado ISO/LSTM. Usuario en período de aprendizaje (acción ablandada)."),
])
def test_construir_motivo(piso, w_iso, atenuada, esperado):
    assert hybrid_service.construir_motivo(piso, w_iso, atenuada) == esperado


@pytest.mark.parametrize("evento, esperado", [
    ({"type": "file_written", "params": {"file": "plan.xlsx"}}, "plan.xlsx"),
    ({"type": "app_enabled", "params": {"process": "rclone.exe"}}, "rclone.exe"),
    ({"type": "public_share_accessed", "params": {"ip_remota": "1.2.3.4", "puerto_remoto": 443}}, "1.2.3.4:443"),
    ({"type": "public_share_accessed", "params": {}}, None),
    ({"type": "login", "params": None}, None),
])
def test_derivar_detalle(evento, esperado):
    assert hybrid_service._derivar_detalle(evento) == esperado


def test_metricas_latencia_scoring(monkeypatch):
    from collections import deque
    monkeypatch.setattr(hybrid_service, "_LATENCIA_SCORING_MS", deque(maxlen=100))
    hybrid_service._registrar_latencia_scoring(10.0)
    assert hybrid_service.obtener_metricas_latencia_scoring() == {"muestras": 1, "promedio_ms": None, "p95_ms": None}
    for ms in range(1, 20):
        hybrid_service._registrar_latencia_scoring(float(ms * 10))
    m = hybrid_service.obtener_metricas_latencia_scoring()
    assert m["muestras"] == 20
    assert m["promedio_ms"] == pytest.approx((10 + sum(ms * 10 for ms in range(1, 20))) / 20)
    assert m["p95_ms"] == 180.0  # ceil(0.95*20)-1 = 18 -> 19.a muestra ordenada


def test_process_event_ip_anonima_no_puntua():
    """uidType=ipaddress: sin_score, sin nivel ni accion, sin tocar modelos (los
    artefactos solo traen config)."""
    with open(ARTIFACT_PATHS["config_score_hibrido"], encoding="utf-8") as f:
        art = SimpleNamespace(config=json.load(f))
    uid = f"ip-{uuid.uuid4().hex[:8]}"
    evento = {"id": 1, "time": datetime.now(timezone.utc).isoformat(), "uid": uid, "uidType": "ipaddress",
              "type": "public_share_accessed", "params": {}}
    r1 = hybrid_service.process_event(uid, evento, art)
    r2 = hybrid_service.process_event(uid, {**evento, "id": 2}, art)
    assert r1["risk_score_hibrido"] is None and r1["nivel_sugerido"] is None
    assert r1["cobertura"] == COBERTURA_SIN_SCORE
    assert r2["total_events"] == 2
    assert load_state(uid).total_events == 2

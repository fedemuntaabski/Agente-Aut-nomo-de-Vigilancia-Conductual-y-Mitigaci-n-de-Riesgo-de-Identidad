"""Evidencia positiva y directa del fix 5.A (ver docs/general/diagnostico_
decisiones_hybrid_service_20260826.md seccion 1 y docs/general/
feature_piso_ancla_y_xai_20260826.md): la regresion completa (scripts/
run_regression_test.py) corrio 0/1923 uid-dias con diferencia con/sin el
fix -- el propio doc de la sesion admite que el fixture no ejercita el caso
decisivo (el piso disparando en el ULTIMO evento del dia, unico caso donde
5.A cambia lo que efectivamente se persiste en `state.hybrid_anchor`, ya
que `state.last_day_score` se sobreescribe en cada evento sin memoria de
eventos anteriores del mismo dia).

Aislado a proposito de: modelos reales (.joblib/.keras), data/feature/,
data/processed/score_hibrido/, Redis real, Postgres real y FastAPI/
TestClient. Se llama `hybrid_service.process_event` (la funcion real, no
una reimplementacion) con un `Artifacts` armado a mano y los unicos
colaboradores que tocarian modelos reales (`score_isoforest`,
`compute_lstm_user_risk`, `update_lstm_buffer`, `explicar_features`)
monkeypatcheados en el namespace de hybrid_service -- _mutate/
_fold_in_closed_day corren sin modificar.

Sensibilidad del test: se corre el mismo escenario dos veces, parcheando
unicamente el VALOR de `ANCLA_PISO_MINIMO` (70.0 real vs. -inf, que vuelve
el `max(...)` inerte y reproduce exactamente la rama pre-5.A
`state.last_day_score = float(risk_score_hibrido_dia)`), nunca el codigo
de _mutate en si -- confirma que el test distingue con/sin el fix
corriendo siempre la misma funcion real.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"

from app.scoring import hybrid_service  # noqa: E402
from app.scoring.artifacts import Artifacts  # noqa: E402
from app.scoring.isoforest_service import IsoForestResult  # noqa: E402
from app.scoring.lstm_service import LstmChunkResult, LstmUserRisk  # noqa: E402
from app.scoring.redis_state import LstmState, load_state, reset_state  # noqa: E402

UID = "test-5a-ancla-piso-uid"


def _event(id_: int, time_iso: str) -> dict:
    return {
        "id": id_,
        "time": time_iso,
        "uid": UID,
        "uidType": "username",
        "type": "file_created",
        "params": {"file": "confidencial/doc.txt"},
    }


def _fake_artifacts() -> Artifacts:
    """Solo `config`/`type_encoding` son reales -- el resto nunca se lee
    porque score_isoforest/compute_lstm_user_risk/update_lstm_buffer/
    explicar_features estan monkeypatcheados en cada corrida."""
    return Artifacts(
        isolation_forest=None,
        scaler_isoforest=None,
        lstm_autoencoder=None,
        lstm_get_target=lambda *a, **k: None,
        scaler_lstm=None,
        type_encoding={},
        lstm_threshold=0.0,
        config={
            "vida_media_dias": 3.0,
            "w_iso": 0.5,
            "regla_piso": {"nivel_minimo": "alto"},
            "umbrales": {
                "bajo": [0.0, 40.0],
                "medio": [40.0, 70.0],
                "alto": [70.0, 90.0],
                "critico": [90.0, 100.0001],
            },
        },
        iso_train_reference=None,
        lstm_user_mean_error_train_reference=None,
    )


def _run_escenario(monkeypatch, floor_activo: bool):
    """3 eventos en COBERTURA_COMPLETA (chunks_completed forzado a 1 desde
    el evento 1 via el mock de update_lstm_buffer):
      1) dia D 09:00 -- normal, blend 50.0 (abre el dia).
      2) dia D 18:00 -- ULTIMO evento de D, is_anomaly_iso=True, blend
         crudo 35.0 (dispara el piso).
      3) dia D+1 09:00 -- cierra D en _mutate, plegando el last_day_score
         de (2) en hybrid_anchor via _fold_in_closed_day.
    """
    reset_state(UID)
    monkeypatch.setattr(
        hybrid_service, "ANCLA_PISO_MINIMO", 70.0 if floor_activo else float("-inf")
    )

    iso_queue = iter(
        [
            IsoForestResult(decision_function_raw=0.0, is_anomaly=False, risk_score_iso=50.0),
            IsoForestResult(decision_function_raw=0.0, is_anomaly=True, risk_score_iso=20.0),
            IsoForestResult(decision_function_raw=0.0, is_anomaly=False, risk_score_iso=50.0),
        ]
    )
    monkeypatch.setattr(hybrid_service, "score_isoforest", lambda feature_dict, artifacts: next(iso_queue))

    lstm_queue = iter(
        [
            LstmUserRisk(lstm_risk_user=50.0, is_anomaly_lstm_user=False),
            LstmUserRisk(lstm_risk_user=50.0, is_anomaly_lstm_user=False),
            LstmUserRisk(lstm_risk_user=50.0, is_anomaly_lstm_user=False),
        ]
    )
    monkeypatch.setattr(hybrid_service, "compute_lstm_user_risk", lambda state, artifacts: next(lstm_queue))

    def _fake_update_lstm_buffer(state, event_features, artifacts):
        return LstmState(buffer=[], chunks_completed=1, error_sum=0.0), LstmChunkResult(completed=False)

    monkeypatch.setattr(hybrid_service, "update_lstm_buffer", _fake_update_lstm_buffer)
    monkeypatch.setattr(hybrid_service, "explicar_features", lambda feature_dict, artifacts: [])

    artifacts = _fake_artifacts()
    hybrid_service.process_event(UID, _event(1, "2026-02-10T09:00:00Z"), artifacts)
    hybrid_service.process_event(UID, _event(2, "2026-02-10T18:00:00Z"), artifacts)
    last_day_score_evento2 = load_state(UID).last_day_score

    hybrid_service.process_event(UID, _event(3, "2026-02-11T09:00:00Z"), artifacts)
    hybrid_anchor = load_state(UID).hybrid_anchor

    return last_day_score_evento2, hybrid_anchor


def test_con_fix_el_ancla_no_queda_por_debajo_de_alto(monkeypatch):
    last_day_score, anchor = _run_escenario(monkeypatch, floor_activo=True)

    assert last_day_score == 70.0
    assert anchor.date == "2026-02-10"
    assert anchor.score == 70.0
    assert anchor.score >= 70.0


def test_sin_fix_el_ancla_queda_diluida_por_debajo_de_alto(monkeypatch):
    last_day_score, anchor = _run_escenario(monkeypatch, floor_activo=False)

    assert last_day_score == 35.0
    assert anchor.date == "2026-02-10"
    assert anchor.score == 35.0
    assert anchor.score < 70.0

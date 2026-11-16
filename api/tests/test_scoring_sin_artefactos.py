"""Cobertura, agregado diario, score ISO y explicación sin artefactos reales (M7, docs/mejora_modelos/).

El IsolationForest y el scaler se ajustan sobre datos de juguete: solo test del código (que las funciones
lean las columnas del feature set del config, en orden, y respeten el contrato). No es evidencia de modelo.
"""
import os
import sys

import numpy as np
import pytest
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.scoring import features as F  # noqa: E402
from app.scoring.artifacts import Artifacts  # noqa: E402
from app.scoring.coverage import (COBERTURA_COMPLETA, COBERTURA_PARCIAL, COBERTURA_SIN_SCORE,  # noqa: E402
                                  SERVICE_ACCOUNT_VOLUME_THRESHOLD, determine_coverage)
from app.scoring.explainability import explicar_features  # noqa: E402
from app.scoring.isoforest_service import feature_dict_desde, score_isoforest, update_daily_aggregate  # noqa: E402
from app.scoring.redis_state import IsoDayState  # noqa: E402


def test_determine_coverage_todas_las_ramas():
    assert determine_coverage("ipaddress", 10, 5) == COBERTURA_SIN_SCORE
    assert determine_coverage("name", SERVICE_ACCOUNT_VOLUME_THRESHOLD + 1, 5) == COBERTURA_SIN_SCORE
    assert determine_coverage("name", 100, 1) == COBERTURA_COMPLETA
    assert determine_coverage("name", 100, 0) == COBERTURA_PARCIAL


def _ev(tipo, hora):
    return {"type": tipo, "time": f"2026-10-05T{hora}Z"}


def test_update_daily_aggregate_acumula_y_reinicia_al_cambiar_de_dia():
    s, d = update_daily_aggregate(IsoDayState(), _ev("file_written", "10:00:00"), "2026-10-05", "v1c")
    s, d = update_daily_aggregate(s, _ev("shared_link", "11:00:00"), "2026-10-05", "v1c")
    assert s.date == "2026-10-05" and d["n_events"] == 2.0 and d["n_share_events"] == 1.0
    assert feature_dict_desde(s, "v1c") == d  # reconstruye sin agregar eventos
    s2, d2 = update_daily_aggregate(s, {"type": "login_successful", "time": "2026-10-06T09:00:00Z"}, "2026-10-06")
    assert s2.date == "2026-10-06" and d2["n_events"] == 1.0 and "n_share_events" not in d2


@pytest.fixture(scope="module")
def artefactos_juguete():
    cols = F.columnas("v1c")[0]
    rng = np.random.default_rng(0)
    x = rng.normal(size=(300, len(cols)))
    scaler = StandardScaler().fit(x)
    modelo = IsolationForest(n_estimators=20, random_state=0).fit(scaler.transform(x))
    ref = modelo.decision_function(scaler.transform(x))
    return cols, Artifacts(isolation_forest=modelo, scaler_isoforest=scaler, lstm_autoencoder=None, lstm_get_target=None,
                           scaler_lstm=None, type_encoding={}, lstm_threshold=None, config={"feature_set": "v1c"},
                           iso_train_reference=ref, lstm_user_mean_error_train_reference=None)


def test_score_isoforest_y_explicacion_con_las_columnas_del_config(artefactos_juguete):
    cols, a = artefactos_juguete
    normal = dict.fromkeys(cols, 0.0)
    raro = {**dict.fromkeys(cols, 6.0), "n_share_events": 9.0}  # lejos en todas, mas en la 9.ª
    r_n, r_r = score_isoforest(normal, a), score_isoforest(raro, a)
    assert 0.0 <= r_n.risk_score_iso <= 100.0 and r_r.risk_score_iso > r_n.risk_score_iso
    assert r_r.is_anomaly and not r_n.is_anomaly
    assert explicar_features(normal, a) == []
    exp = explicar_features(raro, a)
    assert exp[0].feature == "n_share_events" and exp[0].z_score > 0 and len(exp) <= 3
    with pytest.raises(KeyError):  # falta la 9.ª columna: el contrato del feature set se exige
        score_isoforest({k: v for k, v in normal.items() if k != "n_share_events"}, a)

"""Test del guard de evento backdated en hybrid_service._mutate (fix 1.1, ver
docs/api/hallazgos_api_7.md y docs/general/opciones_fix_1_1_1_2_y_cierre_1_4.md,
opcion (a)). No hay nada similar en api/tests/ para extender --
test_drift_service.py es un test unitario puro de otro modulo, sin I/O.

Mismo patron de sys.path/env que scripts/run_regression_test.py: SCORING_FAKE_REDIS=1
(stand-in en memoria, sin Redis real) y SCORING_API_KEY/SCORING_ADMIN_KEY seteadas a
string vacio ANTES de importar app.scoring.main, para que auth.py quede en fail-open
sin que python-dotenv pise el valor con una key real del .env de la raiz (TestClient
nunca manda header X-API-Key)."""
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import load_state, reset_state  # noqa: E402

UID = "test-hybrid-backdated-uid"


def _event(id_: int, time_iso: str) -> dict:
    return {
        "id": id_,
        "time": time_iso,
        "uid": UID,
        "uidType": "username",
        "type": "file_created",
        "params": {"file": "confidencial/doc.txt"},
    }


def test_evento_backdated_no_corrompe_iso_day_ni_hybrid_anchor_y_sigue_scoreando(caplog):
    reset_state(UID)
    caplog.set_level("WARNING", logger="app.scoring.hybrid_service")

    now = datetime.now(timezone.utc)
    day_d = (now - timedelta(days=2)).date().isoformat()
    day_d1 = (now - timedelta(days=1)).date().isoformat()

    with TestClient(app) as client:
        resp1 = client.post("/eventos", json=_event(1, f"{day_d}T09:00:00Z"))
        assert resp1.status_code == 200

        # dia D+1: fuerza el cierre normal de D (caso NO backdated, sin cambios de comportamiento)
        resp2 = client.post("/eventos", json=_event(2, f"{day_d1}T09:00:00Z"))
        assert resp2.status_code == 200

        state_after_close = load_state(UID)
        assert state_after_close.iso_day.date == day_d1
        anchor_before = state_after_close.hybrid_anchor

        # evento backdated, fechado D otra vez -- no debe reabrir ni corromper nada
        resp3 = client.post("/eventos", json=_event(3, f"{day_d}T15:00:00Z"))
        assert resp3.status_code == 200
        data3 = resp3.json()

    # (a) el evento backdated sigue generando una decision real de enforcement
    assert data3["nivel_sugerido"] is not None
    assert data3["accion_id"] is not None
    assert data3["risk_score_hibrido"] is not None

    # (b) iso_day/hybrid_anchor no se corrompen: siguen apuntando al dia D+1 en curso
    state_after_backdated = load_state(UID)
    assert state_after_backdated.iso_day.date == day_d1
    assert state_after_backdated.hybrid_anchor.date == anchor_before.date
    assert state_after_backdated.hybrid_anchor.score == anchor_before.score

    # (c) queda logueado un WARNING visible
    warnings = [r for r in caplog.records if r.levelname == "WARNING"]
    assert any("backdated" in r.getMessage().lower() for r in warnings)

"""GET /usuarios marca `sin_reportar` cuando el ultimo evento recibido es viejo."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring import routes  # noqa: E402
from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import UserScoringState, reset_state, save_state  # noqa: E402

pytestmark = pytest.mark.usefixtures("artefactos_stub")


def test_sin_reportar_segun_antiguedad_del_ultimo_evento():
    ahora = time.time()
    casos = {
        "sr-reciente": ahora - 10,
        "sr-viejo": ahora - routes.SIN_REPORTAR_SEGUNDOS - 60,
        "sr-sin-dato": None,  # estado anterior al campo: no se acusa sin evidencia
    }
    for uid, epoch in casos.items():
        save_state(uid, UserScoringState(last_event_epoch=epoch))
    try:
        with TestClient(app) as client:
            items = {i["uid"]: i for i in client.get("/usuarios?limit=200").json()["items"]}
    finally:
        for uid in casos:
            reset_state(uid)
    assert items["sr-reciente"]["sin_reportar"] is False
    assert items["sr-viejo"]["sin_reportar"] is True
    assert items["sr-viejo"]["segundos_sin_eventos"] >= routes.SIN_REPORTAR_SEGUNDOS
    assert items["sr-sin-dato"]["sin_reportar"] is False
    assert items["sr-sin-dato"]["segundos_sin_eventos"] is None

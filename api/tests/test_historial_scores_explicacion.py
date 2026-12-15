"""HU-15: valida que el cierre de dia (closed_day, hybrid_service.process_event)
persiste explicacion/motivo TAL COMO ERAN al momento del ultimo evento del dia
que cierra -- no recalculados despues. Mismo patron de sys.path/env que
test_hybrid_service_backdated.py (SCORING_FAKE_REDIS=1, sin Redis/Postgres
reales). write_closed_day se monkeypatchea porque SUPABASE_DB_URL no esta
configurada en este entorno de test -- get_engine() levantaria RuntimeError,
que write_closed_day ya traga silenciosamente (comportamiento best-effort
correcto), pero eso impide inspeccionar lo que se hubiera persistido."""
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402

import app.scoring.hybrid_service as hybrid_service  # noqa: E402
from app.scoring.main import app  # noqa: E402
from app.scoring.redis_state import load_state, reset_state  # noqa: E402

UID = "test-hu15-explicacion-uid"


def _event(id_: int, time_iso: str) -> dict:
    return {
        "id": id_,
        "time": time_iso,
        "uid": UID,
        "uidType": "username",
        "type": "file_created",
        "params": {"file": "confidencial/doc.txt"},
    }


def test_closed_day_persiste_explicacion_y_motivo_del_ultimo_evento_del_dia_que_cierra(monkeypatch):
    reset_state(UID)

    now = datetime.now(timezone.utc)
    day_d = (now - timedelta(days=2)).date().isoformat()
    day_d1 = (now - timedelta(days=1)).date().isoformat()

    captured: list[dict] = []
    original_write_closed_day = hybrid_service.write_closed_day

    def _spy_write_closed_day(**kwargs):
        captured.append(kwargs)
        return original_write_closed_day(**kwargs)

    monkeypatch.setattr(hybrid_service, "write_closed_day", _spy_write_closed_day)

    with TestClient(app) as client:
        # dia D: dos eventos, el ultimo es el que debe sobrevivir en closed_day
        # (fechas recientes -- EventoIn.time rechaza timestamps de mas de 90
        # dias de antiguedad respecto de "hoy").
        resp1 = client.post("/eventos", json=_event(1, f"{day_d}T09:00:00Z"))
        assert resp1.status_code == 200
        resp2 = client.post("/eventos", json=_event(2, f"{day_d}T15:00:00Z"))
        assert resp2.status_code == 200
        data2 = resp2.json()

        state_dia_d = load_state(UID)
        assert state_dia_d.last_explicacion == data2["explicacion"]
        assert state_dia_d.last_motivo == data2["motivo"]

        # dia D+1: fuerza el cierre de D -- closed_day debe llevar la
        # explicacion/motivo que dejo el evento 2 (ultimo de D), no un
        # recalculo contra el evento 3 (que ya pertenece a D+1).
        resp3 = client.post("/eventos", json=_event(3, f"{day_d1}T09:00:00Z"))
        assert resp3.status_code == 200

    assert len(captured) == 1
    closed_day_kwargs = captured[0]
    assert closed_day_kwargs["fecha"] == day_d
    assert closed_day_kwargs["explicacion"] == data2["explicacion"]
    assert closed_day_kwargs["motivo"] == data2["motivo"]

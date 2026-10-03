"""HU-05 c2: cada evento reciente trae la explicacion (top-3 features) de su
score. El test de POST /eventos necesita los artefactos de modelo no
versionados (se saltea sin ellos, como test_cu04_aprendizaje.py); el de
compatibilidad con entradas viejas de Redis no.
"""
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.scoring.main import app  # noqa: E402
from app.scoring.paths import REPO_ROOT  # noqa: E402
from app.scoring.redis_state import reset_state  # noqa: E402
from app.scoring.schemas import EventoRecienteItem  # noqa: E402

UID = "test-eventos-recientes-explicacion"
_ARTEFACTOS = [
    REPO_ROOT / "scripts" / "models" / nombre
    for nombre in ("isolation_forest.joblib", "lstm_autoencoder.keras", "lstm_threshold.pkl", "lstm_split_users.pkl")
]


@pytest.fixture(autouse=True)
def _limpio():
    reset_state(UID)
    yield
    reset_state(UID)


@pytest.mark.skipif(
    not all(p.exists() for p in _ARTEFACTOS),
    reason="faltan artefactos de modelo no versionados (scripts/models)",
)
def test_cada_evento_reciente_trae_su_explicacion():
    esperadas = []  # explicacion que devolvio cada POST, en orden de envio
    with TestClient(app) as client:
        for n, tipo in enumerate(("file_created", "app_enabled"), start=1):
            evento = {
                "id": n,
                "time": datetime.now(timezone.utc).isoformat(),
                "uid": UID,
                "uidType": "username",
                "type": tipo,
                "params": {"file": f"doc{n}.txt", "process": f"proc{n}.exe"},
            }
            resp = client.post("/eventos", json=evento)
            assert resp.status_code == 200
            esperadas.append(resp.json()["explicacion"] or None)

        items = client.get(f"/usuarios/{UID}/eventos-recientes").json()["items"]

    # El mas reciente primero; cada entrada guarda la explicacion de SU evento
    # (puede ser None si ninguna feature supera Z_SCORE_MINIMO).
    assert [i["explicacion"] for i in items] == esperadas[::-1]
    con_explicacion = [e for e in esperadas if e]
    assert con_explicacion, "ningun evento produjo explicacion; el test no ejercita nada"
    assert len(con_explicacion[0]) <= 3
    assert {"feature", "z_score", "direccion"} <= con_explicacion[0][0].keys()


def test_entrada_vieja_sin_explicacion_no_rompe_el_schema():
    vieja = {
        "timestamp": "2026-10-01T10:00:00+00:00",
        "tipo": "file_created",
        "risk_score_hibrido": 10.0,
        "nivel_sugerido": "bajo",
        "accion_id": "alertar",
    }
    assert EventoRecienteItem(**vieja).explicacion is None

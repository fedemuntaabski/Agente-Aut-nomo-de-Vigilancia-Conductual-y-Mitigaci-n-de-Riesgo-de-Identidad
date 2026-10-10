"""E2E in-process del ciclo PDP->PEP: el guion de scripts/ensayo_demo_pep.py
como prueba repetible. Captura con EventFactory real, decisión con la API real
(modelos reales, ventana de tiempo de EventoIn activa), acción con
agent.main.handle_signal + Enforcer real con efectos de SO falsos, y
confirmación expuesta en GET /usuarios/{uid}/score.

Necesita los artefactos de modelo no versionados; se saltea sin ellos (mismo
criterio que test_score_confirmacion.py). Importa el agente dentro del test
porque en el job `api` del CI psutil todavía no está instalado.
"""
import importlib.util
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import pytest  # noqa: E402

from conftest import _artefactos_reales  # noqa: E402

pytestmark = pytest.mark.skipif(
    not _artefactos_reales(),
    reason="faltan artefactos de modelo no versionados (ARTIFACT_PATHS)",
)

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "ensayo_demo_pep.py"


@pytest.fixture(scope="module")
def ensayo():
    spec = importlib.util.spec_from_file_location("ensayo_demo_pep", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # @dataclass lo busca en sys.modules
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def client(ensayo, monkeypatch):
    # La ventana -90 d / +5 min de EventoIn queda activa: el guion tiene que caer dentro.
    monkeypatch.delenv("SCORING_DISABLE_TIME_WINDOW", raising=False)
    from fastapi.testclient import TestClient

    with TestClient(ensayo.app) as c:
        yield c


def test_ciclo_pdp_pep_completo(ensayo, client):
    ahora = datetime.now(timezone.utc)
    base = ensayo.base_en_ventana(ensayo.col.base_simulada(ensayo.HORA_SIMULADA_DEMO, ahora), 46, ahora)

    res = ensayo.ejecutar_ensayo(client, base)

    assert ensayo.verificar(res) == []
    assert len(res.filas) == 46
    assert res.hitos["alto"] < res.hitos["critico"]
    # Decisión -> acción: el primer 'critico' pide terminar_y_denegar y el PEP
    # ejecuta ambas; la denegación no se repite en los 'critico' siguientes.
    primer_critico = res.filas[res.hitos["critico"] - 1]
    assert primer_critico["accion_id"] == "terminar_y_denegar"
    assert primer_critico["efectos"] == ["terminar", "denegar"]
    assert res.efectos.count("denegar") == 1
    # Antes de 'critico' (mapeo vigente: bajo/medio/alto -> alertar) no hay efectos.
    assert all(not f["efectos"] for f in res.filas[: res.hitos["critico"] - 1])
    # Confirmación: una por veredicto confirmable, la última visible en GET /score.
    assert len(res.confirmaciones) == sum(f["accion_id"] == "terminar_y_denegar" for f in res.filas)
    assert res.confirmaciones[0]["detalle"] == [
        "proceso terminado demo_exfil (simulado)", "acceso denegado a " + str(
            Path(ensayo.tempfile.gettempdir()) / "ensayo_demo_pep" / "confidencial")]
    assert res.score_final["last_confirmacion_accion_id"] == "terminar_y_denegar"
    assert res.score_final["last_confirmacion_estado"] == "ejecutado"


def test_ventana_de_tiempo_sigue_rechazando_eventos_futuros(ensayo, client):
    """El ensayo cae dentro de la ventana sin debilitarla: un evento 10 min en
    el futuro sigue dando 422."""
    evento = {
        "id": 1, "time": (datetime.now(timezone.utc) + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "uid": ensayo.UID_ENSAYO, "uidType": "name", "type": "file_written", "params": {},
        "location": {"countryCode": "AR"}, "role": None, "isLocalIP": True,
    }
    assert client.post("/eventos", json=evento).status_code == 422

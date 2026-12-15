"""Regla explícita de ubicación (ubicacion_service) y explicación sin variables que el modelo no usa."""
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["SCORING_FAKE_REDIS"] = "1"
os.environ["SCORING_API_KEY"] = ""
os.environ["SCORING_ADMIN_KEY"] = ""

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from sklearn.ensemble import IsolationForest  # noqa: E402

from app.scoring import ubicacion_service as us  # noqa: E402
from app.scoring.explainability import columnas_usadas  # noqa: E402

UMBRALES = {"bajo": (0, 40), "medio": (40, 70), "alto": (70, 90), "critico": (90, 100.0001)}


def test_nivel_configurable(monkeypatch):
    monkeypatch.delenv("SCORING_PAIS_NUEVO_NIVEL", raising=False)
    assert us.nivel_pais_nuevo() == "critico"
    monkeypatch.setenv("SCORING_PAIS_NUEVO_NIVEL", "alto")
    assert us.nivel_pais_nuevo() == "alto"
    monkeypatch.setenv("SCORING_PAIS_NUEVO_NIVEL", "0")
    assert us.nivel_pais_nuevo() is None


def test_pais_nuevo_con_historia_dispara_y_dura_el_dia():
    e, p = us.actualizar({"paises": {}, "alerta": None}, "AR", "2026-01-01", con_historia=True)
    assert p == "AR"  # primer pais conocido con historia (dias previos sin pais): nuevo
    e, p = us.actualizar(e, "unknown", "2026-01-01", True)
    assert p == "AR"  # el piso vale el resto del dia aunque el evento no traiga pais
    e, p = us.actualizar(e, "AR", "2026-01-02", True)
    assert p is None  # ya visto
    e, p = us.actualizar(e, "RU", "2026-01-02", True)
    assert p == "RU"
    e, p = us.actualizar(e, None, "2026-01-03", True)
    assert p is None and e["alerta"] is None  # al dia siguiente se apaga


def test_blob_sin_estado_de_ubicacion_no_dispara():
    # uid con historia anterior a la regla (state.ubicacion None): su pais de siempre no es "nuevo" (m1_criticos_sin_causa.md)
    e, p = us.actualizar(None, "AR", "2026-01-01", con_historia=True)
    assert p is None and e["paises"] == {"AR": "2026-01-01"}
    e, p = us.actualizar(e, "RU", "2026-01-01", con_historia=True)
    assert p == "RU"  # un cambio real de pais si dispara


def test_sin_historia_registra_pero_no_dispara():
    e, p = us.actualizar(None, "AR", "2026-01-01", con_historia=False)
    assert p is None and e["paises"] == {"AR": "2026-01-01"}  # primer pais de un uid nuevo
    e, p = us.actualizar(e, "AR", "2026-01-05", True)
    assert p is None  # ya era conocido antes de tener historia


def test_cambio_de_pais_sin_historia_dispara():
    e, _ = us.actualizar(None, "AR", "2026-01-01", con_historia=False)
    e, p = us.actualizar(e, "RU", "2026-01-01", con_historia=False)
    assert p == "RU"  # el guion de un solo dia (ensayo_demo_pep): AR y despues RU


def test_ventana_de_90_dias():
    e, _ = us.actualizar(None, "AR", "2026-01-01", True)
    e, p = us.actualizar(e, "AR", "2026-03-31", True)  # 89 dias
    assert p is None
    e, p = us.actualizar(e, "AR", "2026-07-01", True)  # 92 dias desde la ultima vez
    assert p == "AR"


def test_aplicar_piso():
    assert us.aplicar_piso("bajo", "critico", UMBRALES) == "critico"
    assert us.aplicar_piso("critico", "alto", UMBRALES) == "critico"  # no baja
    assert us.aplicar_piso("medio", "inexistente", UMBRALES) == "medio"  # nivel no configurado: no toca


def test_columnas_usadas_omite_variable_constante():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(500, 4))
    x[:, 2] = -0.097  # como n_distinct_countries en el modelo sin pais
    modelo = IsolationForest(n_estimators=50, random_state=0).fit(x)
    assert columnas_usadas(modelo) == frozenset({0, 1, 3})
    assert columnas_usadas(object()) is None  # dobles de prueba sin arboles: todas cuentan


def _evento(uid, t, pais=None):
    return {"id": int(t.timestamp()), "time": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "uid": uid, "uidType": "name",
            "type": "file_accessed", "params": {"path": "/doc/a.txt"},
            "location": {"countryCode": pais} if pais else None}


def test_post_eventos_pais_nuevo_fija_el_nivel(requiere_artefactos_reales, monkeypatch):
    monkeypatch.setenv("SCORING_DISABLE_TIME_WINDOW", "1")
    monkeypatch.delenv("SCORING_PAIS_NUEVO_NIVEL", raising=False)
    from fastapi.testclient import TestClient

    from app.scoring.main import app

    uid = "test-ubicacion-pais-nuevo"
    base = datetime(2026, 1, 5, 12, tzinfo=timezone.utc)
    with TestClient(app) as c:
        c.post(f"/usuarios/{uid}/reset")
        for d in range(4):  # 4 dias de historia sin pais
            for m in range(3):
                assert c.post("/eventos", json=_evento(uid, base + timedelta(days=d, minutes=m))).status_code == 200
        r = c.post("/eventos", json=_evento(uid, base + timedelta(days=4), "RU")).json()
        assert r["nivel_sugerido"] == "critico"
        assert "ubicacion nueva (RU)" in r["motivo"]
        assert any(e["feature"] == "ubicación nueva: RU" for e in r["explicacion"])
        r = c.post("/eventos", json=_evento(uid, base + timedelta(days=4, minutes=5))).json()
        assert r["nivel_sugerido"] == "critico"  # resto del dia
        r = c.post("/eventos", json=_evento(uid, base + timedelta(days=5), "RU")).json()
        assert "ubicacion nueva" not in r["motivo"]  # ya conocido


def test_get_score_conserva_motivo_y_explicacion_de_la_regla(requiere_artefactos_reales, monkeypatch):
    # el panel lee GET /usuarios/{uid}/score: recalcular motivo/explicacion perdia la regla (m1_criticos_sin_causa.md)
    monkeypatch.setenv("SCORING_DISABLE_TIME_WINDOW", "1")
    monkeypatch.delenv("SCORING_PAIS_NUEVO_NIVEL", raising=False)
    from fastapi.testclient import TestClient

    from app.scoring.main import app

    uid = "test-ubicacion-get-score"
    base = datetime(2026, 1, 5, 12, tzinfo=timezone.utc)
    with TestClient(app) as c:
        c.post(f"/usuarios/{uid}/reset")
        for d in range(4):
            c.post("/eventos", json=_evento(uid, base + timedelta(days=d)))
        r = c.post("/eventos", json=_evento(uid, base + timedelta(days=4), "RU")).json()
        g = c.get(f"/usuarios/{uid}/score").json()
        assert g["nivel_sugerido"] == "critico" and g["motivo"] == r["motivo"]
        assert any(e["feature"] == "ubicación nueva: RU" for e in g["explicacion"])


def test_post_eventos_regla_apagada(requiere_artefactos_reales, monkeypatch):
    monkeypatch.setenv("SCORING_DISABLE_TIME_WINDOW", "1")
    monkeypatch.setenv("SCORING_PAIS_NUEVO_NIVEL", "0")
    from fastapi.testclient import TestClient

    from app.scoring.main import app

    uid = "test-ubicacion-apagada"
    base = datetime(2026, 1, 5, 12, tzinfo=timezone.utc)
    with TestClient(app) as c:
        c.post(f"/usuarios/{uid}/reset")
        for d in range(4):
            c.post("/eventos", json=_evento(uid, base + timedelta(days=d)))
        r = c.post("/eventos", json=_evento(uid, base + timedelta(days=4), "RU")).json()
        assert "ubicacion nueva" not in r["motivo"]

"""D1 (puerta de línea base propia) y D5 (percentil con rango medio): funciones de _score_common, flag y
parámetros, y el camino completo por POST /eventos (con artefactos reales)."""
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

from app.scoring.artifacts import score_common as sc  # noqa: E402
from app.scoring import linea_base_service as lbs  # noqa: E402

P = {"factor": 2.0, "ventana_dias": 30, "min_dias": 5}


# --- D5 -------------------------------------------------------------------------------------------------------------

def test_percentil_rango_medio_en_empates():
    ref = np.array([1.0, 2.0, 2.0, 2.0, 3.0])
    # 2.0 esta empatado con 3 referencias: rango medio (1 + 4) / 2 = 2.5 -> 50 %, no 80 % (lado derecho)
    assert sc.to_risk_percentile(np.array([2.0]), ref, True)[0] == pytest.approx(50.0)
    # un bit de diferencia (plataformas) cae en el mismo bloque
    assert sc.to_risk_percentile(np.array([2.0 + 1e-15, 2.0 - 1e-15]), ref, True) == pytest.approx([50.0, 50.0])
    # sin empate, igual que antes
    assert sc.to_risk_percentile(np.array([2.5, 0.0, 9.0]), ref, True) == pytest.approx([80.0, 0.0, 100.0])


def test_percentil_rango_medio_orientacion_inversa():
    ref = np.array([-0.1, 0.18, 0.18, 0.3])  # decision_function: mas bajo = mas riesgo
    r = sc.to_risk_percentile(np.array([0.18, 0.5, -0.5]), ref, higher_is_riskier=False)
    assert r == pytest.approx([50.0, 0.0, 100.0])


# --- D1: estado y puerta --------------------------------------------------------------------------------------------

def test_grupos_linea_base():
    assert sc.grupos_linea_base("file_accessed") == ["n_events", "lecturas"]
    assert sc.grupos_linea_base("public_share_accessed") == ["n_events", "comparticion"]
    assert sc.grupos_linea_base("login_failed") == ["n_events", "login_failed"]
    assert sc.grupos_linea_base("login_successful") == ["n_events"]


def _historia(dias, por_dia=1, tipo="file_accessed"):
    e = None
    for i in range(dias):
        e = sc.linea_base_sumar(e, tipo, f"2026-01-{i + 1:02d}", 30, por_dia)
    return e


def test_sumar_cierra_dia_ventana_y_maximo():
    e = _historia(3, por_dia=2)
    assert e["dias"] == 2 and e["fecha"] == "2026-01-03" and e["hoy"] == {"n_events": 2, "lecturas": 2}
    e = sc.linea_base_sumar(e, "file_deleted", "2026-01-04", 30)
    assert e["maximos"]["n_events"] == 2 and e["maximos"]["borrados"] == 0 and len(e["historia"]) == 3
    e2 = _historia(40)
    assert len(e2["historia"]) == 30 and e2["dias"] == 39  # ventana de 30 dias activos


def test_sumar_no_muta_el_estado_de_entrada():
    e = _historia(6)
    copia = {"hoy": dict(e["hoy"]), "n": len(e["historia"])}
    sc.linea_base_sumar(e, "file_accessed", "2026-01-07", 30)
    assert e["hoy"] == copia["hoy"] and len(e["historia"]) == copia["n"]


def test_motivo_dentro_y_fuera_de_la_linea_base():
    e = _historia(7)  # 6 dias previos de 1 lectura, hoy 1 lectura
    assert sc.linea_base_motivo(e, P) is not None  # igual a su p90 y a su maximo: dentro
    assert sc.linea_base_motivo(sc.linea_base_sumar(e, "file_accessed", "2026-01-07", 30), P) is None  # 2 > max 1: record
    assert sc.linea_base_motivo(sc.linea_base_sumar(e, "login_failed", "2026-01-07", 30), P) is None  # grupo nuevo: record
    assert sc.linea_base_motivo(_historia(5), P) is None  # 4 dias previos < 5: no aplica
    assert sc.linea_base_motivo(_historia(6), P) is not None  # 5 dias previos: aplica
    assert sc.linea_base_motivo(None, P) is None


def test_motivo_factor_por_encima_del_p90_sin_record():
    e = None
    for i, n in enumerate([10, 1, 1, 1, 1, 1]):  # p90 de [10,1,1,1,1,1] = 5.5, maximo 10
        e = sc.linea_base_sumar(e, "file_accessed", f"2026-01-{i + 1:02d}", 30, n)
    e = sc.linea_base_sumar(e, "file_accessed", "2026-01-07", 30, 10)  # 10 <= 2 x 5.5 y no supera 10
    assert sc.linea_base_motivo(e, P) is not None
    e = sc.linea_base_sumar(e, "file_accessed", "2026-01-07", 30, 2)  # 12 > 11
    assert sc.linea_base_motivo(e, P) is None


def test_aplicar_puerta_solo_baja_alto_y_critico():
    m = "dentro"
    assert [sc.aplicar_puerta_linea_base(n, m) for n in ("bajo", "medio", "alto", "critico")] == ["bajo", "medio", "medio", "medio"]
    assert sc.aplicar_puerta_linea_base("critico", None) == "critico"


def test_flag_y_parametros(monkeypatch):
    monkeypatch.delenv("SCORING_PUERTA_LINEA_BASE", raising=False)
    assert lbs.puerta_activa()
    monkeypatch.setenv("SCORING_PUERTA_LINEA_BASE", "0")
    assert not lbs.puerta_activa()
    monkeypatch.setenv("SCORING_PUERTA_LINEA_BASE", "1")
    assert lbs.puerta_activa()
    assert lbs.parametros({}) == P
    assert lbs.parametros({"puerta_linea_base": {"factor": 3, "evidencia": "x"}}) == dict(P, factor=3)


def test_regla_piso_aplicada_no_cuenta_la_puerta():
    from app.scoring.hybrid_service import regla_piso_aplicada
    u = sc.DEFAULT_THRESHOLDS
    assert regla_piso_aplicada(50.0, "alto", u)  # piso subio de medio a alto
    assert not regla_piso_aplicada(80.0, "medio", u)  # la puerta bajo de alto a medio: no es piso
    assert not regla_piso_aplicada(80.0, "alto", u)


# --- D1 por POST /eventos -------------------------------------------------------------------------------------------

UID = "test-linea-base-uid"


@pytest.fixture
def cliente(requiere_artefactos_reales, monkeypatch):
    from fastapi.testclient import TestClient

    from app.scoring import hybrid_service
    from app.scoring.isoforest_service import IsoForestResult
    from app.scoring.main import app
    from app.scoring.redis_state import reset_state

    monkeypatch.setenv("SCORING_DISABLE_TIME_WINDOW", "1")
    # todo evento es anomalo para el IF: la regla de piso deja el nivel en alto y la puerta decide
    monkeypatch.setattr(hybrid_service, "score_isoforest", lambda f, a: IsoForestResult(0.0, True, 50.0))
    reset_state(UID)
    with TestClient(app) as c:
        yield c
    reset_state(UID)


def _post(c, i, dia):
    r = c.post("/eventos", json={"id": i, "time": f"{dia}T10:00:{i % 60:02d}Z", "uid": UID, "uidType": "username",
                                 "type": "file_accessed", "params": {}})
    assert r.status_code == 200
    return r.json()


def _dias(n):
    hoy = datetime.now(timezone.utc).date()
    return [(hoy - timedelta(days=n - i)).isoformat() for i in range(n)]


def test_puerta_por_post_eventos(cliente, monkeypatch):
    monkeypatch.delenv("SCORING_PUERTA_LINEA_BASE", raising=False)
    dias = _dias(6)
    for i, d in enumerate(dias[:5]):
        r = _post(cliente, i, d)
        assert r["nivel_sugerido"] == "alto", (i, r)  # menos de 5 dias previos: la puerta no aplica
    r = _post(cliente, 100, dias[5])  # 5 dias previos de 1 lectura; hoy 1: dentro de la linea base
    assert r["nivel_sugerido"] == "medio"
    assert "Nivel bajado a medio: dentro de su línea base propia" in r["motivo"]  # el piso subio a alto y la puerta bajo
    assert any(e["feature"] == "dentro de su línea base propia" for e in r["explicacion"])
    r = _post(cliente, 101, dias[5])  # 2 lecturas: record
    assert r["nivel_sugerido"] == "alto" and "línea base" not in r["motivo"]


def test_puerta_apagada_por_flag(cliente, monkeypatch):
    monkeypatch.setenv("SCORING_PUERTA_LINEA_BASE", "0")
    dias = _dias(7)
    for i, d in enumerate(dias):
        r = _post(cliente, i, d)
    assert r["nivel_sugerido"] == "alto" and "línea base" not in r["motivo"]

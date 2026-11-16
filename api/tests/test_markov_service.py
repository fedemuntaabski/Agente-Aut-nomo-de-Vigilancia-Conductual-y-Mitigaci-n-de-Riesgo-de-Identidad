"""Tercer modelo (markov_service.py, SCORING_TERCER_MODELO=markov).

Unitarios sin artefactos: estado, actualizacion en linea, ventana de 90 dias, congelamiento, blob viejo y paridad
exacta con el exportador del pipeline (scripts/export_markov_reference.py). Integracion con artefactos reales
(se saltea sin ellos): flag apagado = el LSTM corre y el Markov no se toca; flag prendido = cobertura por dias de
historia, LSTM sin tocar y explicacion de secuencia."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "api"), str(RAIZ / "scripts")]
os.environ.setdefault("SCORING_FAKE_REDIS", "1")

import _score_common as sc  # noqa: E402
import export_markov_reference as exportador  # noqa: E402
from app.scoring import markov_service as ms  # noqa: E402
from app.scoring.redis_state import UserScoringState, _deserialize  # noqa: E402

TIPOS = ["file_accessed", "login_successful", "file_written", sc.MARKOV_OTRO]


def _ref(pop_dias):
    """Referencia chica: q uniforme, poblacion = transiciones de `pop_dias` (listas de simbolos)."""
    K = len(TIPOS) * sc.MARKOV_FRANJAS
    t = {}
    for seq in pop_dias:
        exportador.sumar(t, exportador.transiciones(seq))
    return ms.MarkovReferencia(tipos={x: i for i, x in enumerate(TIPOS)}, q=np.ones(K) / K,
                               pop=sc.markov_conteos(t), llr_ref=np.linspace(-2, 2, 101), nudos=[80.0, 95.0, 99.0])


def _t(dia, hora=10, minuto=0):
    return datetime(2026, 1, 1, hora, minuto, tzinfo=timezone.utc) + timedelta(days=dia)


def _dia(e, ref, dia, tipos, hora=10):
    r = None
    for i, tipo in enumerate(tipos):
        e, r = ms.actualizar(e, tipo, _t(dia, hora, i), ref)
    return e, r


HABITUAL = ["login_successful", "file_accessed", "file_accessed", "file_written"]
RARO = ["file_written", "file_written", "login_successful", "login_successful"]


def test_sin_historia_no_hay_score_y_desde_el_cuarto_dia_si():
    ref = _ref([[4, 0, 0, 8], [8, 8, 4, 4]])
    e = None
    for d in range(3):
        e, r = _dia(e, ref, d, HABITUAL)
        assert r.risk_markov is None and not r.is_anomaly
    e, r = _dia(e, ref, 3, HABITUAL)
    assert r.risk_markov is not None and len(e["dias"]) == 3


def test_dia_raro_puntua_mas_alto_que_habitual():
    ref = _ref([[4, 0, 0, 8], [8, 8, 4, 4]])
    e = None
    for d in range(5):
        e, _ = _dia(e, ref, d, HABITUAL)
    _, habitual = _dia(json.loads(json.dumps(e)), ref, 5, HABITUAL)
    _, raro = _dia(json.loads(json.dumps(e)), ref, 5, RARO)
    assert raro.llr > habitual.llr
    assert raro.explicacion and raro.explicacion[0][1] > 0
    assert "->" in raro.explicacion[0][0] and "@" in raro.explicacion[0][0]


def test_la_franja_horaria_cambia_el_simbolo():
    ref = _ref([])
    e, _ = ms.actualizar(None, "file_accessed", _t(0, 3), ref)
    e2, _ = ms.actualizar(None, "file_accessed", _t(0, 15), ref)
    assert e["prev1"] != e2["prev1"]
    e3, _ = ms.actualizar(None, "tipo_nunca_visto", _t(0, 3), ref)
    assert e3["prev1"] == sc.markov_simbolo(TIPOS.index(sc.MARKOV_OTRO), 3)


def test_ventana_de_90_dias_descarta_dias_viejos():
    ref = _ref([])
    e = None
    for d in (0, 1, 2, 50, 95):
        e, _ = _dia(e, ref, d, HABITUAL)
    fechas = [f for f, _ in e["dias"]]
    assert _t(0).date().isoformat() not in fechas and _t(1).date().isoformat() not in fechas
    assert _t(50).date().isoformat() in fechas


def test_congelar_saca_la_transicion_del_perfil():
    ref = _ref([])
    e, _ = ms.actualizar(None, "file_accessed", _t(0), ref)
    e, _ = ms.actualizar(e, "file_written", _t(0, 10, 1), ref)
    antes = dict(e["hoy"])
    ms.congelar(e)
    assert sum(e["hoy"].values()) == sum(antes.values()) - 1
    e, _ = ms.actualizar(e, "file_accessed", _t(1), ref)  # cierra el dia: la transicion congelada no queda
    assert sum(n for _, filas in e["dias"] for *_, n in filas) == 1


def test_backdated_no_reabre_un_dia_cerrado():
    ref = _ref([])
    e, _ = _dia(None, ref, 5, HABITUAL)
    antes = json.dumps(e)
    e, r = ms.actualizar(e, "file_accessed", _t(2), ref)
    assert r.risk_markov is None and json.dumps(e) == antes


def test_fin_del_dia_igual_al_exportador_del_pipeline():
    """La media parcial del ultimo evento del dia es exactamente la LLR del dia que usa el pipeline."""
    rng = np.random.default_rng(0)
    dias = [rng.integers(0, 3, rng.integers(3, 12)).tolist() for _ in range(8)]
    ref = _ref([rng.integers(0, 3, 10).tolist() for _ in range(5)])
    e, perfil = None, {}
    for d, tipos_idx in enumerate(dias):
        e, r = _dia(e, ref, d, [TIPOS[i] for i in tipos_idx])
        seq = [sc.markov_simbolo(i, 10) for i in tipos_idx]
        if d >= sc.MARKOV_MIN_DIAS:
            esperado = exportador.llr_dia(seq, sc.markov_conteos(perfil), ref.pop, ref.q)
            assert abs(r.llr - esperado) < 1e-12
        exportador.sumar(perfil, exportador.transiciones(seq))


def test_blob_viejo_sin_markov_y_roundtrip():
    viejo = json.loads(json.dumps(UserScoringState().__dict__, default=lambda o: o.__dict__))
    viejo.pop("markov")
    assert _deserialize(json.dumps(viejo)).markov is None
    ref = _ref([])
    e, _ = _dia(None, ref, 0, HABITUAL)
    viejo["markov"] = e
    assert _deserialize(json.dumps(viejo)).markov == e


def test_markov_es_el_default_y_lstm_vuelve_a_v1(monkeypatch):
    monkeypatch.delenv("SCORING_TERCER_MODELO", raising=False)
    assert ms.tercer_modelo_markov() and not ms.usa_markov()
    for v in ("", "markov"):
        monkeypatch.setenv("SCORING_TERCER_MODELO", v)
        assert ms.tercer_modelo_markov()
    for v in ("lstm", " LSTM "):
        monkeypatch.setenv("SCORING_TERCER_MODELO", v)
        assert not ms.tercer_modelo_markov()


def test_calibracion_monotona_y_en_rango():
    x = np.linspace(0, 100, 201)
    y = sc.markov_calibrar(x, [89.0, 97.0, 99.5])
    assert np.all(np.diff(y) >= 0) and y[0] == 0 and abs(y[-1] - 100) < 1e-6
    assert abs(float(sc.markov_calibrar(97.0, [89.0, 97.0, 99.5])) - 70) < 1e-6


# --- integracion con artefactos reales -------------------------------------------------------------------------
from conftest import _artefactos_reales  # noqa: E402

REF_SANDBOX = RAIZ / "data" / "sandbox" / "20261028" / "f2" / "models" / "score_hibrido" / "markov_reference.json"
reales = pytest.mark.skipif(not _artefactos_reales(), reason="sin artefactos de modelo")


def _tr(dia, hora=9, minuto=0):
    """Fecha reciente (la API rechaza eventos de mas de 90 dias): hace 10 dias + `dia`."""
    base = datetime.now(timezone.utc).replace(hour=hora, minute=minuto, second=0, microsecond=0)
    return base - timedelta(days=10 - dia)


def _evento(uid, i, t, tipo="file_accessed"):
    return {"id": i, "time": t.isoformat().replace("+00:00", "Z"), "uid": uid, "uidType": "username", "type": tipo,
            "params": {}}


@reales
@pytest.mark.usefixtures("camino_v1")
def test_flag_apagado_el_lstm_corre_y_markov_no_se_toca(monkeypatch):
    os.environ["SCORING_API_KEY"] = ""
    os.environ["SCORING_ADMIN_KEY"] = ""
    monkeypatch.setenv("SCORING_TERCER_MODELO", "lstm")
    from fastapi.testclient import TestClient
    from app.scoring.main import app
    from app.scoring.redis_state import load_state, reset_state

    monkeypatch.setattr(ms, "actualizar", lambda *a, **k: (_ for _ in ()).throw(AssertionError("markov con flag apagado")))
    uid = "test-markov-flag-off"
    reset_state(uid)
    with TestClient(app) as client:
        from app.scoring.artifacts import get_artifacts
        assert get_artifacts().markov is None
        for i in range(55):
            assert client.post("/eventos", json=_evento(uid, i, _tr(0, 9, i % 60))).status_code == 200
    s = load_state(uid)
    assert s.markov is None and s.lstm.chunks_completed == 1


@reales
@pytest.mark.skipif(not REF_SANDBOX.exists(), reason="sin markov_reference.json de sandbox (export_markov_reference.py)")
@pytest.mark.usefixtures("camino_v1")
def test_flag_prendido_markov_reemplaza_al_lstm(monkeypatch):
    os.environ["SCORING_API_KEY"] = ""
    os.environ["SCORING_ADMIN_KEY"] = ""
    from fastapi.testclient import TestClient
    from app.scoring.main import app
    from app.scoring.redis_state import load_state, reset_state
    from app.scoring.artifacts import get_artifacts

    uid = "test-markov-flag-on"
    reset_state(uid)
    with TestClient(app) as client:
        monkeypatch.setattr(get_artifacts(), "markov", ms.cargar_referencia(REF_SANDBOX))
        coberturas = []
        for d in range(5):
            tipos = ["login_successful", "file_accessed", "file_accessed"] if d < 4 else ["admin_settings_changed"] * 3
            for i, tipo in enumerate(tipos):
                r = client.post("/eventos", json=_evento(uid, d * 10 + i, _tr(d, 9, i), tipo)).json()
            coberturas.append(r["cobertura"])
    assert coberturas == ["parcial", "parcial", "parcial", "completa", "completa"]
    assert any(c["feature"].startswith("secuencia:") for c in r["explicacion"])
    assert "Markov" in r["motivo"]
    s = load_state(uid)
    assert s.lstm.chunks_completed == 0 and not s.lstm.buffer and len(s.markov["dias"]) == 4


def test_piso_markov_flag(monkeypatch):
    monkeypatch.setenv("SCORING_TERCER_MODELO", "markov")
    monkeypatch.delenv("SCORING_PISO_MARKOV", raising=False)
    assert ms.piso_markov()
    monkeypatch.setenv("SCORING_PISO_MARKOV", "0")
    assert not ms.piso_markov()
    monkeypatch.setenv("SCORING_TERCER_MODELO", "lstm")  # v1 no cambia
    assert ms.piso_markov()


@reales
@pytest.mark.parametrize("flag,visto", [("", True), ("0", False)])
@pytest.mark.usefixtures("camino_v1")
def test_sin_piso_markov_la_regla_no_recibe_su_anomalia(monkeypatch, flag, visto):
    os.environ["SCORING_API_KEY"] = ""
    os.environ["SCORING_ADMIN_KEY"] = ""
    monkeypatch.setenv("SCORING_TERCER_MODELO", "markov")  # conftest fija lstm
    monkeypatch.setenv("SCORING_PISO_MARKOV", flag)
    from dataclasses import replace
    from fastapi.testclient import TestClient
    from app.scoring import hybrid_service as hs
    from app.scoring.artifacts import get_artifacts
    from app.scoring.main import app
    from app.scoring.redis_state import reset_state

    real, piso = ms.actualizar, hs.score_common.assign_nivel_con_piso
    llamadas = []
    monkeypatch.setattr(ms, "actualizar", lambda *a, **k: (lambda e, r: (e, replace(r, is_anomaly=True, risk_markov=99.0)))(*real(*a, **k)))
    monkeypatch.setattr(hs.score_common, "assign_nivel_con_piso", lambda s, i, l, **k: llamadas.append(l) or piso(s, i, l, **k))
    uid = f"test-piso-markov-{flag or 'on'}"
    reset_state(uid)
    with TestClient(app) as client:
        if get_artifacts().markov is None:
            monkeypatch.setattr(get_artifacts(), "markov", ms.cargar_referencia(REF_SANDBOX))
        assert client.post("/eventos", json=_evento(uid, 1, _tr(0))).status_code == 200
    assert llamadas == [visto]


def test_cache_del_perfil_da_el_mismo_score(monkeypatch):
    """Con y sin cache, mismo score exacto; el cache se invalida al cerrar el dia."""
    ref = _ref([HABITUAL, RARO])
    secuencia = [(d, HABITUAL if d % 3 else RARO) for d in range(8)]

    def correr():
        e, salida = None, []
        for d, tipos in secuencia:
            for i, tipo in enumerate(tipos):
                e, r = ms.actualizar(e, tipo, _t(d, 10, i), ref)
                salida.append((r.risk_markov, r.llr))
        return salida

    monkeypatch.setattr(ms, "CACHE_MAX", 0)
    sin = correr()
    monkeypatch.setattr(ms, "CACHE_MAX", 4096)
    ms._cache.clear()
    con = correr()
    assert sin == con and any(x[0] is not None for x in con)
    assert len(ms._cache) == 8 - sc.MARKOV_MIN_DIAS


@reales
@pytest.mark.skipif(not REF_SANDBOX.exists(), reason="sin markov_reference.json de sandbox (export_markov_reference.py)")
@pytest.mark.usefixtures("camino_v1")
def test_la_anomalia_del_markov_no_congela_su_propio_perfil(monkeypatch):
    """Congelar por la anomalia del propio Markov se realimentaba (FPR 11,3 % vs 4,5 %).
    Solo la anomalia de ISO congela."""
    os.environ["SCORING_API_KEY"] = ""
    os.environ["SCORING_ADMIN_KEY"] = ""
    from fastapi.testclient import TestClient
    from app.scoring import hybrid_service as hs
    from app.scoring.main import app
    from app.scoring.redis_state import reset_state
    from app.scoring.artifacts import get_artifacts

    real = ms.actualizar
    monkeypatch.setattr(ms, "actualizar", lambda *a, **k: (lambda e, r: (e, ms.ResultadoMarkov(99.0, True, 9.0, [])))(*real(*a, **k)))
    congeladas = []
    monkeypatch.setattr(ms, "congelar", lambda e: congeladas.append(1) or e)
    iso = {"anomalo": False}
    real_iso = hs.score_isoforest
    monkeypatch.setattr(hs, "score_isoforest", lambda f, a: real_iso(f, a).__class__(
        **{**real_iso(f, a).__dict__, "is_anomaly": iso["anomalo"]}))
    uid = "test-markov-congelar"
    reset_state(uid)
    with TestClient(app) as client:
        monkeypatch.setattr(get_artifacts(), "markov", ms.cargar_referencia(REF_SANDBOX))
        client.post("/eventos", json=_evento(uid, 1, _tr(0, 9, 0)))
        assert congeladas == []  # Markov anomalo, ISO normal: no congela
        iso["anomalo"] = True
        client.post("/eventos", json=_evento(uid, 2, _tr(0, 9, 1)))
        assert congeladas == [1]  # ISO anomalo: congela

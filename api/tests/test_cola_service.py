"""Cola por cuenta (P-88): ventana de 7 dias, >= 2 clases, sin efecto con el flag apagado."""
from app.scoring import cola_service as cs
from app.scoring.redis_state import UserScoringState, _deserialize


def test_flag_apagado_por_defecto(monkeypatch):
    monkeypatch.delenv("SCORING_COLA_CUENTA", raising=False)
    assert not cs.cola_activa()
    monkeypatch.setenv("SCORING_COLA_CUENTA", "1")
    assert cs.cola_activa()


def test_clases():
    assert cs.clases("alto", None, []) == ["iso"]
    assert cs.clases("critico", "destino:1.1.1.1", []) == ["iso", "novedad_destino"]
    assert cs.clases("bajo", "proceso:x", ["carpeta_vigilada:conf"]) == ["novedad_proceso", "novedad_carpeta"]
    assert cs.clases("medio", None, ["padre_hijo:a->b"]) == []


def test_exige_dos_clases_en_siete_dias():
    c = cs.actualizar(None, ["iso"], "2026-01-01")
    assert cs.resumen(c, "2026-01-01") == (["iso"], False)
    c = cs.actualizar(c, ["novedad_destino"], "2026-01-07")
    assert cs.resumen(c, "2026-01-07") == (["iso", "novedad_destino"], True)
    assert cs.resumen(c, "2026-01-08") == (["novedad_destino"], False)  # iso cumplio 7 dias


def test_misma_clase_no_cuenta_doble_y_backdated_no_retrocede():
    c = cs.actualizar(None, ["iso"], "2026-01-05")
    c = cs.actualizar(c, ["iso"], "2026-01-03")
    assert c == {"iso": "2026-01-05"} and not cs.resumen(c, "2026-01-05")[1]


def test_sin_estado():
    assert cs.resumen(None, "2026-01-01") == ([], False) and cs.resumen({"iso": "2026-01-01"}, None) == ([], False)
    assert cs.actualizar(None, [], "2026-01-01") == {}


def test_blob_viejo_sin_cola():
    assert UserScoringState().cola is None and _deserialize(None).cola is None

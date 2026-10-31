"""Camino `iso` de SCORING_TERCER_MODELO: ISO + novedad, sin Markov (noveno /goal, 66_markov_retiro.md)."""
import json

import numpy as np

from app.scoring import markov_service as ms
from app.scoring.artifacts import score_common as sc
from app.scoring.hybrid_service import construir_motivo, w_iso_efectivo


class _Art:
    config = {"w_iso": 0.5}

    def __init__(self, nudos):
        self.nudos_iso = nudos


def test_camino_por_valor_de_flag(monkeypatch):
    for v, sin_lstm, markov in (("lstm", False, False), ("markov", True, True), ("iso", True, False), ("ISO ", True, False)):
        monkeypatch.setenv("SCORING_TERCER_MODELO", v)
        assert ms.tercer_modelo_markov() is sin_lstm and ms.usa_markov() is markov


def test_default_es_iso(monkeypatch):
    monkeypatch.delenv("SCORING_TERCER_MODELO", raising=False)
    assert ms.camino() == "iso"


def test_cargar_nudos_iso(tmp_path, monkeypatch):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"nudos": [80.0, 95.0, 99.0]}), encoding="utf-8")
    monkeypatch.setenv("SCORING_ISO_CALIBRACION", str(p))
    assert ms.cargar_nudos_iso() == [80.0, 95.0, 99.0]


def test_historia_iso():
    d, h = ms.historia_iso([], "2026-01-01")
    assert not h
    for f in ("2026-01-02", "2026-01-03"):
        d, h = ms.historia_iso(d, f)
        assert not h
    d, h = ms.historia_iso(d, "2026-01-04")
    assert h and ms.historia_iso(d, "2026-01-04")[1]  # mismo dia
    assert not ms.historia_iso(d, "2026-06-01")[1]  # historia fuera de la ventana
    assert len(ms.historia_iso(d, "2026-01-05")[0]) == 4


def test_nudos_mapean_a_umbrales():
    np.testing.assert_allclose(sc.markov_calibrar(np.array([80.0, 95.0, 99.0]), [80.0, 95.0, 99.0]), [40.0, 70.0, 90.0])


def _con_historia():
    from app.scoring import novedad_service as ns
    e = ns.estado_vacio()
    e.update(dias=["2026-01-01", "2026-01-02", "2026-01-03"], fecha="2026-01-04")
    return ns, e


def test_informativos_no_cuentan_para_nivel_ni_cuantil():
    ns, e = _con_historia()
    ev = {"type": "file_created", "params": {"file": "a.txt", "carpeta": "confidencial"}}
    assert ns.informativos(e, ev, "2026-01-04") == ["carpeta_vigilada:confidencial"]
    assert e["nuevos"] == [] and ns.informativos(e, ev, "2026-01-04") == []
    ev = {"type": "public_share_accessed", "params": {"ip_remota": "1.1.1.1", "process": "Curl.exe"}}
    assert ns.informativos(e, ev, "2026-01-04") == ["proceso_destino:curl.exe->1.1.1.1"]
    ev = {"type": "app_enabled", "params": {"process": "CMD.exe", "padre": "Word.exe"}}
    assert ns.informativos(e, ev, "2026-01-04") == ["padre_hijo:word.exe->cmd.exe"]


def test_sin_params_opcionales_el_estado_no_cambia():
    ns, e = _con_historia()
    antes = json.dumps(e, sort_keys=True)
    for ev in ({"type": "file_created", "params": {"file": "a.txt"}}, {"type": "public_share_accessed", "params": {"ip_remota": "1.1.1.1"}},
               {"type": "app_enabled", "params": {"process": "cmd.exe"}}, {"type": "login_successful"}):
        assert ns.informativos(e, ev, "2026-01-04") == []
    assert json.dumps(e, sort_keys=True) == antes


def test_informativos_sin_historia_y_backdated():
    ns, e = _con_historia()
    ev = {"type": "file_created", "params": {"carpeta": "x"}}
    assert ns.informativos(e, ev, "2026-01-01") == [] and "info" not in e  # backdated
    e["dias"] = []
    assert ns.informativos(e, ev, "2026-01-04") == [] and "carpeta_vigilada:x" in e["info"]  # aprende, no informa


def test_info_expira_con_la_ventana():
    ns, e = _con_historia()
    e["info"] = {"carpeta_vigilada:x": "2025-01-01"}
    e, _ = ns.actualizar(e, {"type": "login_successful"}, "2026-01-05")
    assert e["info"] == {}


def test_dedup_y_hash_incluyen_params_opcionales():
    from app.scoring.dedup_service import compute_event_hash
    base = {"uid": "u", "time": "t", "type": "app_enabled", "params": {"process": "cmd.exe"}}
    assert compute_event_hash(base) != compute_event_hash({**base, "params": {"process": "cmd.exe", "padre": "w.exe"}})


def test_w_iso_y_motivo():
    assert w_iso_efectivo("completa", _Art([1, 2, 3])) == 1.0
    assert w_iso_efectivo("completa", _Art(None)) == 0.5
    assert "ISO calibrado" in construir_motivo(False, 1.0, False, iso_solo=True)
    assert "menos de 3 dias" in construir_motivo(False, 1.0, False, iso_solo=True, con_historia=False)
    assert "cobertura parcial" in construir_motivo(False, 1.0, False)

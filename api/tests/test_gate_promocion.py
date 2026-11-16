"""RF-21, gate de promocion sobre dias reales DEV (metricas_service).
Mocks: no corre puntuar.py, no carga artefactos, no toca Postgres."""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import pytest  # noqa: E402

from app.scoring import metricas_service as ms  # noqa: E402
from app.scoring import reentrenamiento_scheduler as sched  # noqa: E402


def _m(fpr, p90):
    return {"fpr_alto": fpr, "fpr_alto_semana_p90": p90, "n_neg": 100}


VIG = _m(0.050, 0.080)


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    """Manifiesto con usuarios DEV, candidato con corte correcto, puntuado OK y
    metricas fijas por tag (cand se ajusta en cada test)."""
    bench = tmp_path / "bench"
    bench.mkdir()
    (bench / "manifest.json").write_text(json.dumps({"dev": ["u"], "holdout": ["h"]}), encoding="utf-8")
    cand = tmp_path / "cand"
    (cand / "scripts" / "models").mkdir(parents=True)
    pd.DataFrame({"date": ["2021-08-03", "2021-09-01"]}).to_parquet(cand / "scripts/models/isoforest_test_results.parquet")
    monkeypatch.setattr(ms, "BENCH_DIR", bench)
    llamadas = []

    async def puntuar_ok(comandos):
        llamadas.append(comandos)
        return True, "ok"
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento", puntuar_ok)
    metricas = {"gate_vigente": VIG, "gate_candidato": VIG}
    monkeypatch.setattr(ms, "metricas_benchmark", lambda tag: metricas[tag])
    return {"bench": bench, "cand": cand, "metricas": metricas, "llamadas": llamadas, "tmp": tmp_path}


def _gate(e):
    return asyncio.run(ms.evaluar_gate(e["cand"], e["tmp"] / "vig"))


@pytest.mark.usefixtures("camino_v1")
def test_vigente_contra_si_mismo_promueve(entorno):
    r = _gate(entorno)
    assert r["pasa"] and r["motivo"].startswith("promueve")
    tags = [c[-1] for c in entorno["llamadas"][0]]
    assert tags == ["gate_candidato", "gate_vigente"]


@pytest.mark.parametrize("cand,pasa,falla", [
    (_m(0.059, 0.089), True, None),     # dentro de los margenes
    (_m(0.060, 0.090), True, None),     # en el borde
    (_m(0.065, 0.080), False, "(1)"),   # FPR fuera de margen
    (_m(0.050, 0.095), False, "(2)"),   # inestable por semana
])
def test_decidir(cand, pasa, falla):
    ok, motivo = ms.decidir(cand, VIG)
    assert ok is pasa and motivo.startswith("promueve" if pasa else "rechaza")
    if falla:
        assert motivo.split(falla)[1].split(";")[0].endswith("NO")


def test_failsafe_falta_manifiesto_no_puntua(entorno):
    (entorno["bench"] / "manifest.json").unlink()
    r = _gate(entorno)
    assert not r["pasa"] and "usuarios DEV" in r["motivo"] and "fail-safe" in r["motivo"]
    assert entorno["llamadas"] == []


@pytest.mark.usefixtures("camino_v1")
def test_failsafe_corte_distinto(entorno):
    pd.DataFrame({"date": ["2021-09-10"]}).to_parquet(entorno["cand"] / "scripts/models/isoforest_test_results.parquet")
    r = _gate(entorno)
    assert not r["pasa"] and "corte temporal" in r["motivo"] and entorno["llamadas"] == []


def test_failsafe_precondicion_levanta(entorno, monkeypatch):
    def rompe(_cand):
        raise ValueError("parquet corrupto")
    monkeypatch.setattr(ms, "precondicion", rompe)
    r = _gate(entorno)
    assert not r["pasa"] and "precondiciones" in r["motivo"] and entorno["llamadas"] == []


@pytest.mark.usefixtures("camino_v1")
def test_failsafe_puntuado_falla(entorno, monkeypatch):
    async def puntuar_falla(_comandos):
        return False, "fallo en paso 'python' (returncode=1)"
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento", puntuar_falla)
    r = _gate(entorno)
    assert not r["pasa"] and "fallo el puntuado" in r["motivo"] and r["candidato"] is None


@pytest.mark.usefixtures("camino_v1")
def test_failsafe_metricas_levantan(entorno, monkeypatch):
    def rompe(_tag):
        raise FileNotFoundError("scores_gate_candidato.parquet")
    monkeypatch.setattr(ms, "metricas_benchmark", rompe)
    r = _gate(entorno)
    assert not r["pasa"] and "fallo el puntuado" in r["motivo"]


def test_metricas_benchmark_solo_dias_dev(tmp_path, monkeypatch):
    s = pd.DataFrame({"uid": ["u"] * 4 + ["h"], "date": ["2021-09-01", "2021-09-02", "2021-09-08", "2021-09-09", "2021-09-01"],
                      "dev": [True] * 4 + [False],
                      "nivel_decay": ["bajo", "alto", "bajo", "bajo", "critico"]})  # HOLDOUT/otros: no cuentan
    s.to_parquet(tmp_path / "scores_t.parquet")
    monkeypatch.setattr(ms, "BENCH_DIR", tmp_path)
    m = ms.metricas_benchmark("t")
    assert m["fpr_alto"] == pytest.approx(0.25) and m["n_neg"] == 4 and m["n_usuarios"] == 1
    assert m["n_semanas"] == 2 and m["fpr_alto_semana_p90"] == pytest.approx(0.45)  # semanas 0,5 y 0


@pytest.mark.parametrize("pasa", [True, False])
@pytest.mark.usefixtures("camino_v1")
def test_comparar_y_promover_hot_swap_y_registro(entorno, monkeypatch, pasa):
    entorno["metricas"]["gate_candidato"] = _m(0.05, 0.08) if pasa else _m(0.09, 0.08)
    recargas, filas, variacion, desmarcas = [], [], [], []
    monkeypatch.setattr(ms, "REPO_ROOT", entorno["cand"])
    monkeypatch.setattr(ms, "reload_artifacts", lambda: recargas.append(1))
    monkeypatch.setattr(ms.history_store, "write_metrica_modelo", lambda *a, **kw: filas.append((a, kw)))
    monkeypatch.setattr(ms.history_store, "marcar_metrica_no_vigente", lambda m: desmarcas.append(m))
    monkeypatch.setattr(ms.history_store, "update_variacion_metrica", lambda i, d: variacion.append((i, d)))

    promovio, detalle = asyncio.run(ms.comparar_y_promover(7, entorno["tmp"] / "respaldo"))

    assert promovio is pasa and len(recargas) == (1 if pasa else 0)
    assert desmarcas == ["benchmark_dev"]
    assert [(kw["rol"], a[3]) for a, kw in filas] == [("candidato", pasa), ("vigente", not pasa)]
    assert filas[0][0][1] == entorno["metricas"]["gate_candidato"]["fpr_alto"]  # metrica_valor = FPR
    assert variacion == [(7, detalle)] and detalle.startswith("promueve" if pasa else "rechaza")


def test_comparar_y_promover_failsafe_registra_solo_motivo(entorno, monkeypatch):
    (entorno["bench"] / "manifest.json").unlink()
    filas, recargas = [], []
    monkeypatch.setattr(ms, "REPO_ROOT", entorno["cand"])
    monkeypatch.setattr(ms, "reload_artifacts", lambda: recargas.append(1))
    monkeypatch.setattr(ms.history_store, "write_metrica_modelo", lambda *a, **kw: filas.append((a, kw)))
    monkeypatch.setattr(ms.history_store, "marcar_metrica_no_vigente", lambda m: pytest.fail("no debe desmarcar"))
    monkeypatch.setattr(ms.history_store, "update_variacion_metrica", lambda i, d: None)

    promovio, detalle = asyncio.run(ms.comparar_y_promover(None, entorno["tmp"] / "respaldo"))

    assert not promovio and recargas == [] and "usuarios DEV" in detalle
    (a, kw), = filas
    assert a[1] is None and kw["rol"] == "candidato" and "usuarios DEV" in kw["motivo"]


@pytest.mark.usefixtures("camino_v1")
def test_hashes_artefactos_en_las_metricas(entorno):
    raiz = entorno["tmp"] / "raiz"
    rel = ms.ARTIFACT_PATHS["config_score_hibrido"].relative_to(ms._RAIZ_ARTEFACTOS)
    (raiz / rel).parent.mkdir(parents=True)
    (raiz / rel).write_bytes(b"{}")
    h = ms.hashes_artefactos(raiz)
    assert h["config_score_hibrido"] == "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"
    assert h["isolation_forest"] is None and "markov_reference" in h
    entorno["metricas"]["gate_candidato"] = dict(VIG)
    entorno["metricas"]["gate_vigente"] = dict(VIG)
    r = _gate(entorno)
    assert set(r["candidato"]["sha256"]) == set(h) and set(r["vigente"]["sha256"]) == set(h)


def test_camino_markov_exige_referencia_del_candidato(entorno, monkeypatch):
    monkeypatch.setenv("SCORING_TERCER_MODELO", "lstm")
    assert _gate(entorno)["camino"] == "v1"  # camino v1: igual que antes
    monkeypatch.setenv("SCORING_TERCER_MODELO", "markov")
    r = _gate(entorno)
    assert not r["pasa"] and "markov_reference.json" in r["motivo"] and r["camino"] == "markov"
    ref = entorno["cand"] / "models/score_hibrido/markov_reference.json"
    ref.parent.mkdir(parents=True)
    ref.write_text("{}")
    assert _gate(entorno)["pasa"]


def test_camino_iso_exige_calibracion_del_candidato(entorno, monkeypatch):
    monkeypatch.delenv("SCORING_TERCER_MODELO", raising=False)  # default
    r = _gate(entorno)
    assert not r["pasa"] and "iso_calibracion.json" in r["motivo"] and r["camino"] == "iso"
    ref = entorno["cand"] / "models/score_hibrido/iso_calibracion.json"
    ref.parent.mkdir(parents=True)
    ref.write_text("{}")
    assert _gate(entorno)["pasa"]

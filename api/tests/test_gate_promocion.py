"""RF-21, gate de promocion sobre el benchmark DEV (metricas_service).
Mocks: no corre puntuar.py, no carga artefactos, no toca Postgres."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import pytest  # noqa: E402

from app.scoring import metricas_service as ms  # noqa: E402
from app.scoring import reentrenamiento_scheduler as sched  # noqa: E402

VIG = {"auc_media": 0.80, "fpr_alto": 0.050, "n_neg": 100}


def _m(auc, fpr):
    return {"auc_media": auc, "fpr_alto": fpr, "n_neg": 100}


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    """Benchmark con mundos, candidato con corte correcto, puntuado OK y
    metricas fijas por tag (cand se ajusta en cada test)."""
    bench = tmp_path / "bench"
    bench.mkdir()
    (bench / "mundos.parquet").write_bytes(b"x")
    (bench / "escenarios.parquet").write_bytes(b"x")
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


def test_pasa_dentro_de_los_margenes(entorno):
    entorno["metricas"]["gate_candidato"] = _m(0.785, 0.059)  # -0,015 AUC, +0,009 FPR
    r = _gate(entorno)
    assert r["pasa"] and r["motivo"].startswith("promueve")
    tags = [c[-1] for c in entorno["llamadas"][0]]
    assert tags == ["gate_candidato", "gate_vigente"]


def test_no_pasa_por_auc(entorno):
    entorno["metricas"]["gate_candidato"] = _m(0.775, 0.040)
    r = _gate(entorno)
    assert not r["pasa"] and "(a)" in r["motivo"] and ": NO;" in r["motivo"]


def test_no_pasa_por_fpr(entorno):
    entorno["metricas"]["gate_candidato"] = _m(0.95, 0.065)
    r = _gate(entorno)
    assert not r["pasa"] and r["motivo"].endswith(": NO")


def test_decidir_en_el_borde_pasa():
    assert ms.decidir(_m(0.78, 0.06), VIG)[0]


def test_failsafe_faltan_mundos_no_puntua(entorno):
    (entorno["bench"] / "mundos.parquet").unlink()
    r = _gate(entorno)
    assert not r["pasa"] and "faltan los mundos" in r["motivo"] and "fail-safe" in r["motivo"]
    assert entorno["llamadas"] == []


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


def test_failsafe_puntuado_falla(entorno, monkeypatch):
    async def puntuar_falla(_comandos):
        return False, "fallo en paso 'python' (returncode=1)"
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento", puntuar_falla)
    r = _gate(entorno)
    assert not r["pasa"] and "fallo el puntuado" in r["motivo"] and r["candidato"] is None


def test_failsafe_metricas_levantan(entorno, monkeypatch):
    def rompe(_tag):
        raise FileNotFoundError("scores_gate_candidato.parquet")
    monkeypatch.setattr(ms, "metricas_benchmark", rompe)
    r = _gate(entorno)
    assert not r["pasa"] and "fallo el puntuado" in r["motivo"]


def test_metricas_benchmark_sobre_scores_sinteticos(tmp_path, monkeypatch):
    neg = pd.DataFrame({"uid": "v", "world_id": -1, "victima": True, "escenario": "original", "pais": "original",
                        "hibrido_decay": [10.0, 20.0, 30.0, 80.0], "nivel_decay": ["bajo", "bajo", "bajo", "alto"]})
    otro = neg.assign(uid="no_victima", victima=False, nivel_decay="critico")  # poblacion: no cuenta
    pos = pd.concat([pd.DataFrame({"uid": "v", "world_id": 0, "victima": True, "escenario": e, "pais": p,
                                   "hibrido_decay": [90.0, 25.0], "nivel_decay": "alto"})
                     for e in ms.PRIMARIOS for p in ("sin_pais", "con_pais")])
    pd.concat([neg, otro, pos]).to_parquet(tmp_path / "scores_t.parquet")
    monkeypatch.setattr(ms, "BENCH_DIR", tmp_path)
    m = ms.metricas_benchmark("t")
    # 90 supera a los 4 negativos, 25 solo a 2 de 4: AUC = (4 + 2) / 8
    assert m["auc_media"] == pytest.approx(0.75) and m["fpr_alto"] == pytest.approx(0.25)
    assert m["n_neg"] == 4 and m["n_victimas"] == 1


@pytest.mark.parametrize("pasa", [True, False])
def test_comparar_y_promover_hot_swap_y_registro(entorno, monkeypatch, pasa):
    entorno["metricas"]["gate_candidato"] = _m(0.81, 0.05) if pasa else _m(0.70, 0.05)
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
    assert variacion == [(7, detalle)] and detalle.startswith("promueve" if pasa else "rechaza")


def test_comparar_y_promover_failsafe_registra_solo_motivo(entorno, monkeypatch):
    (entorno["bench"] / "escenarios.parquet").unlink()
    filas, recargas = [], []
    monkeypatch.setattr(ms, "REPO_ROOT", entorno["cand"])
    monkeypatch.setattr(ms, "reload_artifacts", lambda: recargas.append(1))
    monkeypatch.setattr(ms.history_store, "write_metrica_modelo", lambda *a, **kw: filas.append((a, kw)))
    monkeypatch.setattr(ms.history_store, "marcar_metrica_no_vigente", lambda m: pytest.fail("no debe desmarcar"))
    monkeypatch.setattr(ms.history_store, "update_variacion_metrica", lambda i, d: None)

    promovio, detalle = asyncio.run(ms.comparar_y_promover(None, entorno["tmp"] / "respaldo"))

    assert not promovio and recargas == [] and "faltan los mundos" in detalle
    (a, kw), = filas
    assert a[1] is None and kw["rol"] == "candidato" and "faltan los mundos" in kw["motivo"]


# --- R-4 (SCORING_GATE=real) y R-10 (hashes), docs/revision_modelos_20261028/17_reentrenamiento_corregido.md ---

def _r(s1, fpr, sens):
    return {"auc_media_s1": s1, "fpr_alto": fpr, "auc_media": sens, "n_neg": 100}


VIG_R = _r(0.60, 0.050, 0.78)


@pytest.mark.parametrize("cand,pasa,falla", [
    (_r(0.585, 0.059, 0.735), True, None),        # dentro de los tres margenes
    (_r(0.575, 0.040, 0.90), False, "(1)"),       # pierde identidad (S1) aunque gane S2/S3
    (_r(0.70, 0.065, 0.90), False, "(2)"),        # FPR real fuera de margen
    (_r(0.70, 0.040, 0.72), False, "(3)"),        # regresion de sensibilidad > 0,05
])
def test_decidir_real(cand, pasa, falla):
    ok, motivo = ms.decidir_real(cand, VIG_R)
    assert ok is pasa and motivo.startswith("promueve" if pasa else "rechaza") and "[gate real]" in motivo
    if falla:
        assert f"{falla} " in motivo and motivo.split(falla)[1].split(";")[0].endswith("NO")


def test_gate_real_solo_con_flag(entorno, monkeypatch):
    entorno["metricas"]["gate_vigente"] = {**VIG, **VIG_R}
    entorno["metricas"]["gate_candidato"] = {**VIG, **_r(0.50, 0.050, 0.80)}  # S1 cae 0,10, S2/S3 igual
    monkeypatch.delenv("SCORING_GATE", raising=False)
    assert _gate(entorno)["pasa"]  # el gate de RF-21 no mira S1
    monkeypatch.setenv("SCORING_GATE", "real")
    r = _gate(entorno)
    assert not r["pasa"] and "[gate real]" in r["motivo"]


def test_hashes_artefactos_en_las_metricas(entorno, monkeypatch):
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


def test_gate_real_sin_s1_es_fail_safe():
    ok, motivo = ms.decidir_real({**VIG_R, "auc_media_s1": None}, VIG_R)
    assert not ok and "no trae S1" in motivo


# --- SCORING_GATE=solo_real (tercer /goal, H1, docs/revision_modelos_20261028/36_revision_escenarios.md) ---

def _sr(fpr, p90):
    return {"auc_media": 0.5, "fpr_alto": fpr, "fpr_alto_semana_p90": p90, "n_neg": 100}


@pytest.mark.parametrize("cand,pasa,falla", [
    (_sr(0.059, 0.089), True, None),
    (_sr(0.065, 0.080), False, "(1)"),
    (_sr(0.050, 0.095), False, "(2)"),
])
def test_decidir_solo_real(cand, pasa, falla):
    ok, motivo = ms.decidir_solo_real(cand, _sr(0.050, 0.080))
    assert ok is pasa and "[gate solo_real]" in motivo
    if falla:
        assert motivo.split(falla)[1].split(";")[0].endswith("NO")


def test_gate_solo_real_solo_con_flag(entorno, monkeypatch):
    entorno["metricas"]["gate_vigente"] = {**VIG, "fpr_alto_semana_p90": 0.08}
    entorno["metricas"]["gate_candidato"] = {**VIG, "auc_media": 0.50, "fpr_alto_semana_p90": 0.08}  # S2/S3 caen, FPR igual
    monkeypatch.delenv("SCORING_GATE", raising=False)
    assert not _gate(entorno)["pasa"]  # el gate de RF-21 rechaza por (a)
    monkeypatch.setenv("SCORING_GATE", "solo_real")
    r = _gate(entorno)
    assert r["pasa"] and "[gate solo_real]" in r["motivo"]


def _scores_bench(tmp_path):
    s = pd.DataFrame({"uid": ["v"] * 4 + ["v"], "date": ["2021-09-01", "2021-09-02", "2021-09-08", "2021-09-09", "2021-09-01"],
                      "world_id": [-1, -1, -1, -1, 0], "victima": [True] * 5,
                      "escenario": [None] * 4 + ["S2_k2"], "pais": [None] * 4 + ["sin_pais"],
                      "hibrido_decay": [10.0, 80.0, 10.0, 10.0, 90.0], "nivel_decay": ["bajo", "alto", "bajo", "bajo", "critico"]})
    for e in ("S2_k5", "S2_k10", "S3"):
        s = pd.concat([s, s.iloc[[4]].assign(escenario=e)], ignore_index=True)
    s.to_parquet(tmp_path / "scores_t.parquet")


def test_metricas_benchmark_flag_apagado_identico(tmp_path, monkeypatch):
    _scores_bench(tmp_path)
    monkeypatch.setattr(ms, "BENCH_DIR", tmp_path)
    monkeypatch.delenv("SCORING_GATE", raising=False)
    apagado = ms.metricas_benchmark("t")
    assert "fpr_alto_semana_p90" not in apagado and apagado["fpr_alto"] == 0.25
    monkeypatch.setenv("SCORING_GATE", "solo_real")
    encendido = ms.metricas_benchmark("t")
    assert {k: v for k, v in encendido.items() if k in apagado} == apagado
    assert encendido["n_semanas"] == 2 and encendido["fpr_alto_semana_p90"] == pytest.approx(0.45)  # semanas 0,5 y 0

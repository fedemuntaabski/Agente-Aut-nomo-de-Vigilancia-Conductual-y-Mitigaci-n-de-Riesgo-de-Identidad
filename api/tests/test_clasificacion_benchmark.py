"""Evaluacion controlada (scripts/benchmark): metricas, integridad de artefactos, determinismo
y aislamiento del entrenamiento. No carga modelos ni datos reales."""
import math
import random
import sys
from pathlib import Path

import pandas as pd
import pytest

BENCH = Path(__file__).resolve().parents[2] / "scripts" / "benchmark"
sys.path.insert(0, str(BENCH))

import clasificacion as cl  # noqa: E402
import generar_controlados as gc  # noqa: E402
import integridad_artefactos as ia  # noqa: E402


def test_confusion_y_tasas_a_mano():
    c = cl.confusion([1, 1, 0, 0, 0], [1, 0, 1, 0, 0])
    assert c == {"tp": 1, "fp": 1, "tn": 2, "fn": 1}
    t = cl.tasas(c)
    assert (t["precision"], t["recall"], t["f1"], t["accuracy"]) == (0.5, 0.5, 0.5, 0.6)
    assert t["especificidad"] == pytest.approx(2 / 3)
    assert t["balanced_accuracy"] == pytest.approx((0.5 + 2 / 3) / 2)
    assert sum(c.values()) == 5


def test_denominador_cero_es_nan_no_cero():
    t = cl.tasas(cl.confusion([0, 0], [0, 0]))
    assert math.isnan(t["precision"]) and math.isnan(t["recall"]) and math.isnan(t["f1"])
    assert t["especificidad"] == 1.0


def test_auc_perfecto_y_una_sola_clase():
    assert cl.calcular([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9], [0, 0, 1, 1])["roc_auc"] == 1.0
    assert math.isnan(cl.calcular([0, 0], [0.1, 0.2], [0, 0])["roc_auc"])


def test_integridad_detecta_artefacto_modificado(tmp_path):
    rutas = {"a": tmp_path / "a.bin", "b": tmp_path / "b.bin"}
    for p in rutas.values():
        p.write_bytes(b"modelo")
    antes = ia.hashes(rutas)
    assert ia.verificar(antes, rutas, tmp_path / "i.json") == antes
    rutas["b"].write_bytes(b"modelo reentrenado")
    with pytest.raises(SystemExit, match="b"):
        ia.verificar(antes, rutas)


def _ventana():
    t = pd.date_range("2021-08-03 08:00", periods=6, freq="h", tz="UTC").append(
        pd.date_range("2021-08-04 09:00", periods=4, freq="h", tz="UTC"))
    tipos = ["file_accessed", "login", "file_written", "shared_link", "file_accessed", "login",
             "file_accessed", "file_written", "login", "file_copied"]
    return pd.DataFrame({"uid": "u", "time": t, "type": tipos, "uidType": "t", "location_country": "AT"})


def test_s4_conserva_tiempos_conteos_y_pais_y_es_determinista():
    w = _ventana()
    a = gc.s4_secuencia(w, gc.semilla(42, "u", 0, "S4_secuencia"))
    b = gc.s4_secuencia(w, gc.semilla(42, "u", 0, "S4_secuencia"))
    assert a.equals(b)
    assert list(a["time"]) == list(w["time"]) and list(a["location_country"]) == list(w["location_country"])
    for _, g in a.groupby(a["time"].dt.normalize()):
        assert sorted(g["type"]) == sorted(w.loc[w["time"].dt.normalize() == g["time"].dt.normalize().iloc[0], "type"])
    assert (a["modificado"] == (a["type"].to_numpy() != w["type"].to_numpy())).all()


def test_s5_rafaga_corta_y_s7_benigno_sin_etiqueta_positiva():
    w = _ventana()
    T = w["time"].min().normalize()
    base = {"uid": "u", "uidType": "t"}
    p = gc.s5_pico(base, w, w, T, 5, "AT", gc.semilla(1, "u", 0, "S5"))
    iny = p[p["modificado"]]
    assert len(iny) == 2 * gc.K_PICO * 5
    for _, g in iny.groupby(iny["time"].dt.normalize()):
        assert (g["time"].max() - g["time"].min()).total_seconds() <= gc.MAX_RAFAGA_SEG
    b = gc.s7_benigno(w, gc.semilla(1, "u", 0, "S7"))
    assert not b["modificado"].any() and len(b) == len(w) + round(0.1 * len(w))


def test_semilla_distinta_por_mundo():
    assert gc.semilla(42, "u", 0, "S4").random() != gc.semilla(42, "u", 1, "S4").random()
    assert gc.semilla(42, "u", 0, "S4").random() == gc.semilla(42, "u", 0, "S4").random()
    assert random.Random("42|u|0|S4").random() == gc.semilla(42, "u", 0, "S4").random()


def test_la_etiqueta_no_viaja_en_las_columnas_de_eventos():
    assert not {"etiqueta", "label", "escenario"} & set(gc.COLS_OUT)


@pytest.mark.parametrize("modulo", ["generar_controlados.py", "clasificacion.py", "integridad_artefactos.py"])
def test_aislamiento_del_entrenamiento(modulo):
    src = (BENCH / modulo).read_text(encoding="utf-8")
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    for prohibido in (".fit(", ".fit_transform(", "joblib.dump", "pickle.dump", ".save(", "Fase1", "Fase4", "Fase5",
                      "export_clue_combinado", "reentrenamiento"):
        assert prohibido not in code, f"{modulo} usa {prohibido}"


# ---- auditoria posterior (2026-10-19): metricas, bootstrap y regresion S6 / paridad ISO ----
import numpy as np  # noqa: E402

RUN = BENCH.parents[1] / "data" / "benchmark" / "controlado"
OFFLINE_ISO = BENCH.parents[1] / "data" / "processed" / "score_hibrido" / "isoforest_risk_full.parquet"
hay_scores = pytest.mark.skipif(not (RUN / "scores_vigente.parquet").exists(), reason="sin data/benchmark/controlado")


def test_auc_score_constante_es_azar_y_empates():
    assert cl.calcular([0, 1, 0, 1], [5, 5, 5, 5], [0, 0, 0, 0])["roc_auc"] == 0.5
    # 1 par empatado (0.5) + 3 pares ordenados bien => (3 + .5) / 4
    assert cl.calcular([0, 0, 1, 1], [1, 2, 2, 3], [0, 0, 1, 1])["roc_auc"] == pytest.approx(0.875)


def _celda(seed):
    d = pd.DataFrame({"uid": list("aabbccdd") * 3, "label": [1, 0] * 12,
                      "s": np.random.default_rng(0).random(24)})
    d["p"] = d["s"] > 0.5
    return cl.evaluar(d, "s", d["p"], cl.rng_celda(seed, "x", "iso", "S"), 50)


def test_bootstrap_reproducible_con_misma_semilla_y_cuenta_validas():
    a, b = _celda(42), _celda(42)
    assert a == b and a["n_boot_validas"] == 50
    assert cl.rng_celda(1, "a").random() != cl.rng_celda(1, "b").random()


def test_bootstrap_muestras_de_una_clase_se_cuentan():
    d = pd.DataFrame({"uid": ["a", "a", "b", "b"], "label": [1, 1, 1, 0], "s": [.9, .8, .7, .1]})  # 'a' sin negativos
    r = cl.evaluar(d, "s", d["s"] > .5, cl.rng_celda(3, "y"), 100)
    assert 0 < r["n_boot_validas"] < 100  # remuestreos solo-'a' no tienen negativos


@hay_scores
def test_regresion_s6_identico_a_dias_originales():
    s = pd.read_parquet(RUN / "scores_vigente.parquet")
    o, s6 = s[s["world_id"] == -1], s[s["escenario"] == "S6_control_identidad"]
    assert not o.duplicated(["uid", "date"]).any() and not s6.duplicated(["uid", "date"]).any()
    j = s6.merge(o, on=["uid", "date"], suffixes=("", "_o"), how="outer", indicator=True)
    j = j[j["_merge"] != "right_only"]
    assert (j["_merge"] == "both").all()
    for c in ["n_events", "risk_iso", "risk_lstm", "chunks_cum", "hibrido", "hibrido_decay"]:
        assert np.allclose(j[c].fillna(-1), j[c + "_o"].fillna(-1), atol=1e-9, rtol=0), c
    for c in ["anom_iso", "anom_lstm", "nivel", "nivel_decay"]:
        assert (j[c] == j[c + "_o"]).all(), c


@hay_scores
def test_cardinalidad_y_etiquetas_del_run():
    s = pd.read_parquet(RUN / "scores_vigente.parquet")
    m = pd.read_parquet(RUN / "mundos.parquet")
    assert len(m) == len(pd.read_csv(RUN / "casos.csv"))
    assert not s.duplicated(["uid", "date", "world_id"]).any()
    assert set(s.loc[s["world_id"] >= 0, "world_id"]) == set(m["world_id"])
    pos = m[m["etiqueta"] == 1]
    assert (pos["n_modificados"] > 0).all()
    assert (m.loc[m["etiqueta"] == 0, "n_modificados"] == 0).all()
    assert set(m["bench"]) == {"DEV"}


@hay_scores
@pytest.mark.skipif(not OFFLINE_ISO.exists(), reason="sin salidas Fase6")
def test_paridad_iso_contra_fase6():
    ref = pd.read_parquet(OFFLINE_ISO, columns=["uid", "date", "decision_function_raw", "is_anomaly"]).astype({"date": str})
    j = pd.read_parquet(RUN / "dias_vigente.parquet").merge(ref, on=["uid", "date"], suffixes=("", "_off"))
    assert len(j) > 60000
    d = (j["decision_function_raw"] - j["decision_function_raw_off"]).abs()
    assert (d > 1e-6).sum() <= 1  # conocido: 1 dia con countryCode None (pandas nunique lo ignora, el acumulador no)
    assert (j["anom_iso"] != j["is_anomaly"]).sum() == 0


@hay_scores
def test_predicciones_coinciden_con_tabla_de_confusion():
    c = pd.read_csv(RUN / "confusion_vigente.csv")
    p = pd.read_csv(RUN / "predicciones_hibrido.csv")
    s = pd.read_parquet(RUN / "scores_vigente.parquet")
    assert len(p) == len(s)
    ctr = p[p["escenario"] == "S6_control_identidad"]
    fila = c[(c["modelo"] == "hibrido") & (c["escenario"] == "S6_control_identidad") & (c["subconjunto"] == "todas")].iloc[0]
    assert int((ctr["resultado"] == "FP").sum()) == fila["fp"] and int((ctr["resultado"] == "TN").sum()) == fila["tn"]

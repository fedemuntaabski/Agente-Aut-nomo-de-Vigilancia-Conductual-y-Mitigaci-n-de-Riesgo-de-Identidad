"""scripts/benchmark: metricas de clasificacion con etiquetas reales, integridad de artefactos y
aislamiento del entrenamiento. No carga modelos ni datos reales."""
import math
import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[2] / "scripts" / "benchmark"
sys.path.insert(0, str(BENCH))

import clasificacion as cl  # noqa: E402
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


@pytest.mark.parametrize("modulo", ["generar_split.py", "clasificacion.py", "integridad_artefactos.py"])
def test_aislamiento_del_entrenamiento(modulo):
    src = (BENCH / modulo).read_text(encoding="utf-8")
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    for prohibido in (".fit(", ".fit_transform(", "joblib.dump", "pickle.dump", ".save(", "Fase1", "Fase4", "Fase5",
                      "export_clue_combinado", "reentrenamiento"):
        assert prohibido not in code, f"{modulo} usa {prohibido}"


def test_auc_score_constante_es_azar_y_empates():
    assert cl.calcular([0, 1, 0, 1], [5, 5, 5, 5], [0, 0, 0, 0])["roc_auc"] == 0.5
    # 1 par empatado (0.5) + 3 pares ordenados bien => (3 + .5) / 4
    assert cl.calcular([0, 0, 1, 1], [1, 2, 2, 3], [0, 0, 1, 1])["roc_auc"] == pytest.approx(0.875)


def test_avisar_faltantes(capsys):
    assert ia.avisar_faltantes(["a", "b"], ["a", "a", "b"]) == [] and capsys.readouterr().out == ""
    assert ia.avisar_faltantes(["a", "b", "c"], ["a"]) == ["b", "c"]
    assert "2 de 3" in capsys.readouterr().out

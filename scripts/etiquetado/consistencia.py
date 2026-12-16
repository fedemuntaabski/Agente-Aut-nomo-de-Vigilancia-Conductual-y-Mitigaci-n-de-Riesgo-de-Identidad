"""Consistencia propia del etiquetado: 40 casos reetiquetados sin ver la primera etiqueta.

  python scripts/etiquetado/consistencia.py --muestra     # sortea los 40 y los imprime
  python scripts/etiquetado/consistencia.py               # acuerdo y kappa de Cohen, primera vs. segunda pasada

La muestra sale de C001 a C211: son los casos cuya primera etiqueta ya no estaba en el contexto de trabajo
del etiquetador al hacer la segunda pasada. Como caso_id se asignó al azar, es una mitad aleatoria de los 403.
"""
import argparse
import csv
import random
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "etiquetado"))
import etiquetas  # noqa: E402


DOC = Path("docs/etiquetado")
R2 = DOC / "consistencia_r2.csv"
SEMILLA, N, POOL = 20261112, 40, 211


def muestra():
    return sorted(random.Random(SEMILLA).sample([f"C{i:03d}" for i in range(1, POOL + 1)], N))


def kappa(a, b):
    """Kappa de Cohen. None si el acuerdo esperado es 1 (una sola clase en ambas pasadas)."""
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(k) / n) * (b.count(k) / n) for k in set(a) | set(b))
    return None if pe == 1 else (po - pe) / (1 - pe)


def leer(ruta):
    return {f["caso_id"]: f for f in csv.DictReader(open(ruta, encoding="utf-8"))}


if __name__ == "__main__":
    assert kappa(list("aabb"), list("aabb")) == 1 and kappa(list("aabb"), list("abab")) == 0  # autochequeo
    ap = argparse.ArgumentParser()
    ap.add_argument("--muestra", action="store_true")
    if ap.parse_args().muestra:
        print(" ".join(muestra()))
        raise SystemExit
    r1 = {f["caso_id"]: f for f in etiquetas.provisionales(dtype=str, keep_default_na=False).to_dict("records")}
    r2 = leer(R2)
    ids = muestra()
    assert sorted(r2) == ids, "consistencia_r2.csv no coincide con la muestra sorteada"
    for campo in ("veredicto", "categoria"):
        a, b = [r1[i][campo] for i in ids], [r2[i][campo] for i in ids]
        k = kappa(a, b)
        print(f"{campo}: acuerdo {sum(x == y for x, y in zip(a, b))}/{len(ids)}, kappa {'no definido' if k is None else round(k, 2)}")
        for i, x, y in zip(ids, a, b):
            if x != y:
                print(f"  {i}: primera {x} / segunda {y}")

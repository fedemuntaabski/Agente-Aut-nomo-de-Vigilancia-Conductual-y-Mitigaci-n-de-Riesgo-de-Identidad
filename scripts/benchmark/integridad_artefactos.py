"""Verificacion de que una evaluacion no altero los artefactos de los modelos.

Solo stdlib (se puede importar sin TensorFlow). puntuar.py hashea los artefactos antes de
cargarlos y los vuelve a hashear al terminar; si algun SHA-256 cambio, falla.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def hashes(rutas: dict[str, Path]) -> dict[str, str]:
    return {k: sha256(p) for k, p in rutas.items()}


def verificar(antes: dict[str, str], rutas: dict[str, Path], salida: Path | None = None) -> dict[str, str]:
    """Re-hashea `rutas`, falla si difiere de `antes` y (opcional) deja el registro en `salida`."""
    despues = hashes(rutas)
    if salida is not None:
        salida.write_text(json.dumps({"antes": antes, "despues": despues, "iguales": antes == despues},
                                     indent=1), encoding="utf-8")
    distintos = sorted(k for k in antes if antes[k] != despues.get(k))
    if distintos:
        raise SystemExit(f"INTEGRIDAD: la evaluacion altero artefactos: {distintos}")
    return despues


def avisar_faltantes(esperados, presentes) -> list[str]:
    """Usuarios del manifest sin dias puntuados (39_: la clasificacion por comportamiento saco 4 de 63 sin aviso)."""
    faltan = sorted(set(esperados) - set(presentes))
    if faltan:
        print(f"AVISO: {len(faltan)} de {len(set(esperados))} usuarios del manifest sin dias puntuados: {faltan}")
    return faltan

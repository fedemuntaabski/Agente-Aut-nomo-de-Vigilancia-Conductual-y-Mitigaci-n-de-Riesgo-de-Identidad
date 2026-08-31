"""Mock IAM standalone (Eje 3, interpretacion (b), ver docs/general/
diagnostico_rnf13_hu15_iam_20260831.md): simula un IAM/IdP real que expone
rol/departamento por uid. Proceso propio, sin Docker, mismo stack (FastAPI)
que la API real pero deliberadamente minimo -- es un test double para la
demo, no un servicio productivo.

Dataset propio (dataset.json), desacoplado de clue.json y de cualquier
tabla real. Cargado una unica vez en memoria al arranque -- si se edita
dataset.json durante una demo, requiere reiniciar este proceso para
reflejarse (a diferencia del cache de la API, que solo cachea respuestas
ya resueltas por uid).

Correr con: uvicorn main:app --reload --port 8002
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException

DATASET_PATH = Path(__file__).parent / "dataset.json"

app = FastAPI(title="Mock IAM")

_dataset: dict[str, dict] = json.loads(DATASET_PATH.read_text(encoding="utf-8"))


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/Users/{uid}")
def get_user(uid: str) -> dict:
    """Contrato pensado para ser intercambiable por un IdP real: misma forma
    GET /Users/{uid} -> {id, role, department}. Ver CLAUDE.md, seccion de
    limitaciones conocidas, para que cambiaria si se conecta contra uno de
    verdad (base URL + auth, nada mas)."""
    entry = _dataset.get(uid)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"uid {uid!r} no encontrado en el mock IAM")
    return {"id": uid, "role": entry.get("role"), "department": entry.get("department")}

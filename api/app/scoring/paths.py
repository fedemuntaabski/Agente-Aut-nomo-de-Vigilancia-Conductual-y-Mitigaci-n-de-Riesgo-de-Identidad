"""Resolucion de la raiz del repo, sin contar niveles de carpeta.

Antes cada modulo hacia `Path(__file__).resolve().parents[3]`: correcto
corriendo desde el checkout, pero `docker_config/Dockerfile.api` copiaba
`api/` directo sobre `/app` (un nivel menos) y `parents[3]` resolvia a `/`,
con lo que la imagen no llegaba ni al lifespan (ver
docs/general/fix_dockerfile_api_health_ready_20260910.md).

Ancla: `scripts/_score_common.py`, el mismo archivo que `artifacts.py`
importa via sys.path — si se encuentra, ese import funciona. Los helpers de
scripts/ resuelven sus propias rutas (data/feature, scripts/models) relativo
a scripts/, asi que lo que importa preservar es el layout del repo debajo de
la raiz, no la profundidad a la que vive `api/`.

Solo stdlib a proposito: main.py lo importa antes de `load_dotenv`. Por lo
mismo, `SCORING_REPO_ROOT` tiene que venir del entorno del proceso (ENV del
Dockerfile, task definition), nunca del `.env` — es lo que define donde esta
el `.env`.
"""
from __future__ import annotations

import os
from pathlib import Path

_MARCADOR = Path("scripts") / "_score_common.py"


def _resolver_repo_root() -> Path:
    override = os.getenv("SCORING_REPO_ROOT")
    if override:
        root = Path(override).resolve()
        if not (root / _MARCADOR).is_file():
            raise RuntimeError(
                f"SCORING_REPO_ROOT={override!r} no contiene {_MARCADOR.as_posix()}: "
                "tiene que apuntar a la raiz del repo (el directorio que contiene api/ y scripts/)"
            )
        return root
    for candidate in Path(__file__).resolve().parents:
        if (candidate / _MARCADOR).is_file():
            return candidate
    raise RuntimeError(
        f"No se encontro la raiz del repo ({_MARCADOR.as_posix()}) en ningun directorio "
        f"ancestro de {Path(__file__).resolve()}. Setear SCORING_REPO_ROOT con la raiz del repo."
    )


REPO_ROOT = _resolver_repo_root()

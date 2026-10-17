"""Auditoria v7, §1 punto 3a (RF-21): un modelo rechazado no puede quedar en
disco. correr_reentrenamiento() respalda antes del pipeline y restaura si no
hubo promocion. Archivos falsos en tmp_path y pipeline/metricas/Postgres
mockeados: no corre Fase1-6 ni toca scripts/models/ real.
"""
import asyncio
import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

import app.scoring as scoring_pkg  # noqa: E402
from app.scoring import reentrenamiento_scheduler as sched  # noqa: E402

NUEVO = "scripts/models/lstm_test_results.parquet"  # no existe antes de la corrida


def _hashes(root: Path) -> dict[str, str | None]:
    return {
        rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() if (root / rel).exists() else None
        for rel in sched.ARCHIVOS_RESPALDO
    }


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for rel in sched.ARCHIVOS_RESPALDO:
        if rel == NUEVO:
            continue
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(f"original {rel}".encode())
    monkeypatch.setattr(sched, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(scoring_pkg, "history_store", SimpleNamespace(
        contar_eventos_crudos=lambda: 0,
        write_reentrenamiento_log=lambda **kw: 1,
    ), raising=False)
    return tmp_path


def _pipeline_que_pisa(root: Path, exito: bool = True, exc: BaseException | None = None):
    async def _fake():
        for rel in sched.ARCHIVOS_RESPALDO:
            (root / rel).write_bytes(f"modelo nuevo {rel}".encode())
        if exc is not None:
            raise exc
        return exito, "fake"
    return _fake


def _metricas(monkeypatch, promueve: bool) -> None:
    async def _fake(_id, _respaldo):
        return promueve, "fake"
    monkeypatch.setattr(scoring_pkg, "metricas_service", SimpleNamespace(comparar_y_promover=_fake), raising=False)


def _respaldos(root: Path) -> list[Path]:
    base = root / "scripts" / "models_backup"
    return list(base.iterdir()) if base.exists() else []


def test_rechazo_restaura_originales_intactos(repo, monkeypatch):
    antes = _hashes(repo)
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento", _pipeline_que_pisa(repo))
    _metricas(monkeypatch, promueve=False)

    assert asyncio.run(sched.correr_reentrenamiento("test", "2026-09-28")) == (True, False)

    assert _hashes(repo) == antes
    assert not (repo / NUEVO).exists()
    assert len(_respaldos(repo)) == 1


def test_promocion_deja_los_nuevos_y_borra_el_respaldo(repo, monkeypatch):
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento", _pipeline_que_pisa(repo))
    _metricas(monkeypatch, promueve=True)

    assert asyncio.run(sched.correr_reentrenamiento("test", "2026-09-28")) == (True, True)

    for rel in sched.ARCHIVOS_RESPALDO:
        assert (repo / rel).read_bytes() == f"modelo nuevo {rel}".encode()
    assert _respaldos(repo) == []


def test_pipeline_fallido_restaura_sin_comparar(repo, monkeypatch):
    antes = _hashes(repo)
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento", _pipeline_que_pisa(repo, exito=False))

    async def _no_deberia_comparar(_id, _respaldo):
        raise AssertionError("pipeline fallido no debe llegar a comparar_y_promover")

    monkeypatch.setattr(scoring_pkg, "metricas_service",
                        SimpleNamespace(comparar_y_promover=_no_deberia_comparar), raising=False)

    assert asyncio.run(sched.correr_reentrenamiento("test", "2026-09-28")) == (False, False)
    assert _hashes(repo) == antes


@pytest.mark.parametrize("exc", [RuntimeError("boom"), asyncio.CancelledError()])
def test_excepcion_o_cancelacion_en_el_pipeline_restaura(repo, monkeypatch, exc):
    antes = _hashes(repo)
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento", _pipeline_que_pisa(repo, exc=exc))
    _metricas(monkeypatch, promueve=True)

    with pytest.raises(type(exc)):
        asyncio.run(sched.correr_reentrenamiento("test", "2026-09-28"))
    assert _hashes(repo) == antes


def test_dos_rechazos_seguidos_conservan_un_solo_respaldo(repo, monkeypatch):
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento", _pipeline_que_pisa(repo))
    _metricas(monkeypatch, promueve=False)
    asyncio.run(sched.correr_reentrenamiento("test", "2026-09-28"))
    asyncio.run(sched.correr_reentrenamiento("test", "2026-09-28"))
    assert len(_respaldos(repo)) == 1


def test_referencias_se_regeneran_y_se_respaldan_con_el_modelo():
    """Sesion 2026-10-06: un rechazo tiene que devolver el set completo, no un
    modelo viejo con referencias de percentil de la corrida rechazada. El gate
    RF-21 (1d55caf) habia revertido esto por un merge; restaurado 2026-10-17."""
    for ref in ("iso_train_reference.pkl", "lstm_user_mean_error_train_reference.pkl"):
        assert f"models/score_hibrido/{ref}" in sched.ARCHIVOS_RESPALDO
    scripts = [Path(cmd[-1]).name for cmd in sched.construir_comandos_pipeline()]
    assert scripts[-2:] == ["Fase6_score_hibrido.ipynb", "export_train_references.py"]

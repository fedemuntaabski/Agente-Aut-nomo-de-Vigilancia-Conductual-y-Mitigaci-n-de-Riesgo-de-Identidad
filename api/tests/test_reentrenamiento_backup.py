"""Auditoria v7, §1 punto 3a (RF-21): un modelo rechazado no puede quedar en
disco. correr_reentrenamiento() respalda antes del pipeline y restaura si no
hubo promocion. Archivos falsos en tmp_path y pipeline/metricas/Postgres
mockeados: no corre Fase1-6 ni toca scripts/models/ real.
"""
import asyncio
import hashlib
import sys
from pathlib import Path
from datetime import datetime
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
        update_variacion_metrica=lambda *a: None,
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


def test_sin_postgres_el_conteo_no_corta_el_reentrenamiento(repo, monkeypatch):
    def _sin_postgres():
        raise RuntimeError("sin SUPABASE_DB_URL")

    filas = []
    monkeypatch.setattr(scoring_pkg, "history_store", SimpleNamespace(
        contar_eventos_crudos=_sin_postgres,
        write_reentrenamiento_log=lambda **kw: filas.append(kw) or 1,
        update_variacion_metrica=lambda *a: None,
    ), raising=False)
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento", _pipeline_que_pisa(repo))
    _metricas(monkeypatch, promueve=True)

    assert asyncio.run(sched.correr_reentrenamiento("test", "2026-09-28")) == (True, True)
    assert filas[0]["cantidad_eventos"] == 0


@pytest.mark.usefixtures("camino_v1")
def test_referencias_se_regeneran_y_se_respaldan_con_el_modelo():
    """Sesion 2026-10-06: un rechazo tiene que devolver el set completo, no un
    modelo viejo con referencias de percentil de la corrida rechazada. El gate
    RF-21 (1d55caf) habia revertido esto por un merge; restaurado 2026-10-17."""
    for ref in ("iso_train_reference.pkl", "lstm_user_mean_error_train_reference.pkl", "markov_reference.json"):
        assert f"models/score_hibrido/{ref}" in sched.ARCHIVOS_RESPALDO
    scripts = [Path(cmd[-1]).name for cmd in sched.construir_comandos_pipeline()]
    assert scripts[-3:] == ["Fase6_score_hibrido.ipynb", "export_train_references.py", "export_markov_reference.py"]


# --- E75 C6: fallido / excepcion / tiempo maximo ---------------------------

class _Historial:
    """history_store falso que guarda las filas como Postgres: el insert es la
    fila que _tick lee para la periodicidad, update_variacion_metrica la pisa."""

    def __init__(self):
        self.filas = []

    def contar_eventos_crudos(self):
        return 0

    def write_reentrenamiento_log(self, **kw):
        self.filas.append({"id": len(self.filas) + 1, "created_at": datetime.now(), **kw})
        return len(self.filas)

    def update_variacion_metrica(self, reentrenamiento_id, variacion_metrica):
        self.filas[reentrenamiento_id - 1]["variacion_metrica"] = variacion_metrica

    def get_ultimo_reentrenamiento(self):
        return self.filas[-1] if self.filas else None


@pytest.fixture
def historial(repo, monkeypatch):
    h = _Historial()
    monkeypatch.setattr(scoring_pkg, "history_store", h, raising=False)
    return h


def test_paso_fallido_registra_fallido_con_motivo(repo, historial, monkeypatch):
    antes = _hashes(repo)
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento", _pipeline_que_pisa(repo, exito=False))

    assert asyncio.run(sched.correr_reentrenamiento("test", "2026-10-20")) == (False, False)

    assert len(historial.filas) == 1
    assert historial.filas[0]["variacion_metrica"] == "fallido: fake"
    assert _hashes(repo) == antes


def test_excepcion_registra_fallido_antes_de_relanzar(repo, historial, monkeypatch):
    antes = _hashes(repo)
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento",
                        _pipeline_que_pisa(repo, exc=RuntimeError("jupyter no encontrado")))

    with pytest.raises(RuntimeError):
        asyncio.run(sched.correr_reentrenamiento("test", "2026-10-20"))

    assert len(historial.filas) == 1
    assert historial.filas[0]["variacion_metrica"].startswith("fallido: excepción")
    assert "jupyter no encontrado" in historial.filas[0]["variacion_metrica"]
    assert _hashes(repo) == antes


def test_excepcion_respeta_la_periodicidad_configurada(repo, historial, monkeypatch):
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento",
                        _pipeline_que_pisa(repo, exc=RuntimeError("boom")))
    monkeypatch.setattr(scoring_pkg, "config_store", SimpleNamespace(
        get_reentrenamiento_automatico=lambda: True,
        get_periodo_reentrenamiento=lambda: 7,
        get_ventana_horaria=lambda: None,
    ), raising=False)

    with pytest.raises(RuntimeError):
        asyncio.run(sched._tick())
    # el tick siguiente (5 min despues en el loop real) no vuelve a disparar
    asyncio.run(sched._tick())
    assert len(historial.filas) == 1


def test_excepcion_en_la_comparacion_registra_fallido_restaura_y_respeta_la_periodicidad(
        repo, historial, monkeypatch):
    antes = _hashes(repo)
    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento", _pipeline_que_pisa(repo))

    async def _explota(_id, _respaldo):
        raise RuntimeError("benchmark roto")

    monkeypatch.setattr(scoring_pkg, "metricas_service",
                        SimpleNamespace(comparar_y_promover=_explota), raising=False)
    monkeypatch.setattr(scoring_pkg, "config_store", SimpleNamespace(
        get_reentrenamiento_automatico=lambda: True,
        get_periodo_reentrenamiento=lambda: 7,
        get_ventana_horaria=lambda: None,
    ), raising=False)

    with pytest.raises(RuntimeError):
        asyncio.run(sched._tick())

    assert len(historial.filas) == 1
    vm = historial.filas[0]["variacion_metrica"]
    assert vm.startswith("fallido: excepción") and "benchmark roto" in vm
    assert _hashes(repo) == antes
    asyncio.run(sched._tick())
    assert len(historial.filas) == 1


def test_tiempo_maximo_corta_registra_fallido_y_restaura(repo, historial, monkeypatch):
    antes = _hashes(repo)
    monkeypatch.setenv("SCORING_REENTRENAMIENTO_TIMEOUT_SEC", "0.2")
    cancelado = []

    async def _colgado():
        for rel in sched.ARCHIVOS_RESPALDO:
            (repo / rel).write_bytes(f"modelo a medias {rel}".encode())
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            cancelado.append(True)
            raise
        return True, "no deberia terminar"

    monkeypatch.setattr(sched, "ejecutar_pipeline_reentrenamiento", _colgado)

    assert asyncio.run(sched.correr_reentrenamiento("test", "2026-10-20")) == (False, False)

    assert cancelado == [True]
    assert historial.filas[0]["variacion_metrica"].startswith("fallido: tiempo máximo excedido")
    assert _hashes(repo) == antes


def test_tiempo_maximo_por_defecto_es_4_horas(monkeypatch):
    monkeypatch.delenv("SCORING_REENTRENAMIENTO_TIMEOUT_SEC", raising=False)
    assert sched._timeout_pipeline() == 4 * 3600

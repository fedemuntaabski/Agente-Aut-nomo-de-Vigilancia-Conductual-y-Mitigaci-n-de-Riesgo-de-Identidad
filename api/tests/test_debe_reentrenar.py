"""RF-18/RF-20: decision de reentrenar (debe_reentrenar) segun flag automatico,
ventana horaria (incluido el cruce de medianoche y sus bordes) y periodo
vencido; y el tick del scheduler que la consume. Funciones puras + dobles: no
corre el pipeline ni toca Postgres."""
import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

import app.scoring as scoring_pkg  # noqa: E402
from app.scoring import reentrenamiento_scheduler as sched  # noqa: E402


def _a(hhmm: str) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime(2026, 10, 8, h, m)


@pytest.mark.parametrize("hora, esperado", [
    ("01:59", False), ("02:00", True), ("03:30", True), ("05:00", True), ("05:01", False), ("23:00", False),
])
def test_ventana_diurna_bordes_inclusivos(hora, esperado):
    assert sched._dentro_de_ventana(_a(hora), "02:00-05:00") is esperado


@pytest.mark.parametrize("hora, esperado", [
    ("21:59", False), ("22:00", True), ("23:59", True), ("00:00", True),
    ("01:30", True), ("02:00", True), ("02:01", False), ("12:00", False),
])
def test_ventana_que_cruza_medianoche(hora, esperado):
    assert sched._dentro_de_ventana(_a(hora), "22:00-02:00") is esperado


def test_sin_ventana_no_restringe():
    assert sched._dentro_de_ventana(_a("13:37"), None) is True


def test_periodo_tabla_vacia_cuenta_como_vencido():
    assert sched._periodo_vencido(_a("10:00"), None, 7) is True


def test_periodo_borde_exacto_y_un_segundo_antes():
    ahora = _a("10:00")
    assert sched._periodo_vencido(ahora, ahora - timedelta(days=7), 7) is True
    assert sched._periodo_vencido(ahora, ahora - timedelta(days=7) + timedelta(seconds=1), 7) is False


def test_periodo_con_fecha_tz_aware_de_postgres():
    """created_at llega tz-aware (TIMESTAMPTZ): se convierte a local naive, sin TypeError."""
    ahora = datetime.now().replace(microsecond=0)
    ultima = (ahora - timedelta(days=3)).astimezone(timezone.utc)
    assert ultima.tzinfo is not None
    assert sched._periodo_vencido(ahora, ultima, 2) is True
    assert sched._periodo_vencido(ahora, ultima, 4) is False


def test_a_naive_local_respeta_naive_y_convierte_aware():
    naive = datetime(2026, 1, 1, 12, 0)
    assert sched._a_naive_local(naive) is naive
    aware = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    convertido = sched._a_naive_local(aware)
    assert convertido.tzinfo is None
    assert convertido == aware.astimezone().replace(tzinfo=None)


@pytest.mark.parametrize("automatico, hora, ultima_dias, esperado", [
    (False, "23:00", None, False),   # flag apagado: nunca, aunque todo lo demas aplique
    (True, "23:00", None, True),     # dentro de ventana, tabla vacia
    (True, "12:00", None, False),    # fuera de ventana
    (True, "01:00", 10, True),       # dentro (despues de medianoche), vencido
    (True, "01:00", 3, False),       # dentro, no vencido
])
def test_debe_reentrenar_combina_las_tres_condiciones(automatico, hora, ultima_dias, esperado):
    ahora = _a(hora)
    ultima = None if ultima_dias is None else ahora - timedelta(days=ultima_dias)
    assert sched.debe_reentrenar(ahora, 7, "22:00-02:00", ultima, automatico) is esperado


def _config(monkeypatch, automatico: bool, ventana: str | None, ultimo: dict | None):
    monkeypatch.setattr(scoring_pkg, "config_store", SimpleNamespace(
        get_reentrenamiento_automatico=lambda: automatico,
        get_periodo_reentrenamiento=lambda: 7,
        get_ventana_horaria=lambda: ventana,
    ), raising=False)
    monkeypatch.setattr(scoring_pkg, "history_store", SimpleNamespace(
        get_ultimo_reentrenamiento=lambda: ultimo,
    ), raising=False)
    llamadas = []

    async def _correr(actor, fecha):
        llamadas.append((actor, fecha))
        return True, False
    monkeypatch.setattr(sched, "correr_reentrenamiento", _correr)
    return llamadas


def test_tick_dispara_si_corresponde(monkeypatch):
    llamadas = _config(monkeypatch, True, None, None)
    asyncio.run(sched._tick())
    assert len(llamadas) == 1
    assert llamadas[0][0] == "scheduler-automatico"


def test_tick_no_dispara_con_flag_apagado(monkeypatch):
    llamadas = _config(monkeypatch, False, None, None)
    asyncio.run(sched._tick())
    assert llamadas == []


def test_tick_no_dispara_si_el_ultimo_es_reciente(monkeypatch):
    llamadas = _config(monkeypatch, True, None, {"created_at": datetime.now()})
    asyncio.run(sched._tick())
    assert llamadas == []


def test_loop_sobrevive_a_un_tick_que_falla(monkeypatch):
    """Una excepcion en el tick se loguea y el loop sigue: se corta recien al
    cancelar durante el sleep."""
    ticks = []

    async def _tick_que_falla():
        ticks.append(1)
        raise RuntimeError("redis caido")

    async def _sleep(_):
        if len(ticks) >= 2:
            raise asyncio.CancelledError
    monkeypatch.setattr(sched, "_tick", _tick_que_falla)
    monkeypatch.setattr(sched.asyncio, "sleep", _sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(sched.loop_reentrenamiento_periodico())
    assert len(ticks) == 2


def test_comandos_pipeline_orden_y_timeout():
    comandos = sched.construir_comandos_pipeline()
    assert comandos[0][-1].endswith("export_clue_combinado.py")
    assert comandos[-1][-1].endswith("export_train_references.py")
    notebooks = [Path(c[-1]).name for c in comandos[1:-1]]
    assert notebooks == list(sched._NOTEBOOKS_ORDEN)
    assert all("--ExecutePreprocessor.timeout=-1" in c for c in comandos[1:-1])


def test_ejecutar_pipeline_corta_en_el_primer_fallo(tmp_path, monkeypatch):
    monkeypatch.setattr(sched, "_REPO_ROOT", tmp_path)
    marca = tmp_path / "no_debe_existir"
    ok, motivo = asyncio.run(sched.ejecutar_pipeline_reentrenamiento([
        [sys.executable, "-c", "import sys; sys.exit(3)"],
        [sys.executable, "-c", f"open(r'{marca}', 'w').close()"],
    ]))
    assert ok is False
    assert "returncode=3" in motivo
    assert not marca.exists()


def test_ejecutar_pipeline_completo(tmp_path, monkeypatch):
    monkeypatch.setattr(sched, "_REPO_ROOT", tmp_path)
    ok, motivo = asyncio.run(sched.ejecutar_pipeline_reentrenamiento([
        [sys.executable, "-c", "pass"],
        [sys.executable, "-c", "pass"],
    ]))
    assert (ok, motivo) == (True, "pipeline completo")

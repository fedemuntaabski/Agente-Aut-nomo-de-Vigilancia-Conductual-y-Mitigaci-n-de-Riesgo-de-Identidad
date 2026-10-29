"""RF-18/RF-20: decision del scheduler de reentrenamiento (`debe_reentrenar`,
`_dentro_de_ventana`, periodo vencido con created_at tz-aware), la cadena de
comandos del pipeline, su ejecucion por subprocess y el `_tick`.

Sin notebooks ni Postgres: los subprocess son `python -c` triviales, y config
y log de reentrenamientos se reemplazan con monkeypatch. `correr_reentrenamiento`
(backup/restauracion) ya tiene sus tests en test_reentrenamiento_backup.py."""
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SCORING_FAKE_REDIS"] = "1"

import pytest  # noqa: E402

from app.scoring import config_store, history_store  # noqa: E402
from app.scoring import reentrenamiento_scheduler as sched  # noqa: E402

AHORA = datetime(2026, 10, 9, 23, 30)  # local naive, como datetime.now() del scheduler


# --- RF-18: ventana horaria -----------------------------------------------------------

@pytest.mark.parametrize("hora, ventana, esperado", [
    ("10:00", None, True),                 # sin ventana configurada no restringe
    ("10:00", "09:00-17:00", True),
    ("09:00", "09:00-17:00", True),        # bordes inclusivos
    ("17:00", "09:00-17:00", True),
    ("17:01", "09:00-17:00", False),
    ("08:59", "09:00-17:00", False),
    ("23:30", "22:00-02:00", True),        # cruza medianoche: antes de las 24
    ("01:15", "22:00-02:00", True),        # cruza medianoche: despues de las 0
    ("12:00", "22:00-02:00", False),
])
def test_dentro_de_ventana(hora, ventana, esperado):
    h, m = map(int, hora.split(":"))
    assert sched._dentro_de_ventana(datetime(2026, 10, 9, h, m), ventana) is esperado


# --- RF-20: decision completa ---------------------------------------------------------

@pytest.mark.parametrize("automatico, ventana, ultima, esperado", [
    (False, None, None, False),                               # flag apagado: nunca
    (True, None, None, True),                                 # tabla vacia cuenta como vencido
    (True, "09:00-17:00", None, False),                       # fuera de ventana
    (True, "22:00-02:00", AHORA - timedelta(days=7), True),   # exactamente el periodo
    (True, "22:00-02:00", AHORA - timedelta(days=6, hours=23), False),
])
def test_debe_reentrenar(automatico, ventana, ultima, esperado):
    assert sched.debe_reentrenar(AHORA, 7, ventana, ultima, automatico) is esperado


def test_periodo_con_created_at_tz_aware_se_compara_en_hora_local():
    ultima_utc = (AHORA - timedelta(days=8)).astimezone(timezone.utc)
    assert sched.debe_reentrenar(AHORA, 7, None, ultima_utc, True) is True
    reciente_utc = (AHORA - timedelta(days=1)).astimezone(timezone.utc)
    assert sched.debe_reentrenar(AHORA, 7, None, reciente_utc, True) is False


def test_a_naive_local_quita_tz_sin_correr_la_hora_local():
    local = datetime(2026, 10, 9, 12, 0)
    assert sched._a_naive_local(local) is local
    convertido = sched._a_naive_local(local.astimezone(timezone.utc))
    assert convertido == local and convertido.tzinfo is None


# --- pipeline -----------------------------------------------------------------------------

def test_construir_comandos_pipeline_adapter_primero_y_notebooks_en_orden(tmp_path):
    """R-2 (--output-dir, no --inplace), R-3 (Auditoria2 antes de Fase6) y la referencia Markov al final
    (docs/revision_modelos_20261028/17_reentrenamiento_corregido.md)."""
    comandos = sched.construir_comandos_pipeline(tmp_path)
    assert comandos[0] == [sys.executable, str(sched._REPO_ROOT / "scripts" / "export_clue_combinado.py")]
    notebooks = [Path(c[-1]).name for c in comandos[1:-2]]
    assert notebooks == ["Fase1_analisis.ipynb", "Fase2_limpieza.ipynb", "Fase3_engineering.ipynb",
                         "Fase4_forest.ipynb", "Fase5_autoencoders.ipynb", "Auditoria2_cobertura_cruzada.ipynb",
                         "Fase6_score_hibrido.ipynb"]
    assert all(c[:10] == [sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook", "--execute",
                          f"--output-dir={tmp_path}", "--ExecutePreprocessor.timeout=-1",
                          "--ExecutePreprocessor.kernel_name=python3"] for c in comandos[1:-2])
    assert not any("--inplace" in c for c in comandos)
    assert comandos[-2] == [sys.executable, str(sched._REPO_ROOT / "scripts" / "export_train_references.py")]
    assert comandos[-1] == [sys.executable, str(sched._REPO_ROOT / "scripts" / "export_markov_reference.py")]


def test_construir_comandos_salida_por_defecto_en_reports_reentrenamiento():
    salida = sched.construir_comandos_pipeline()[1][7].split("=", 1)[1]
    assert Path(salida).parent == sched._REPO_ROOT / "reports" / "reentrenamiento"


def test_ejecutar_pipeline_pasa_low_mem_y_determinismo(tmp_path):
    """R-1/R-7: cada paso recibe PFI_LOW_MEM=1 y PFI_DETERMINISTA=1 ademas del entorno heredado."""
    marca = tmp_path / "env.txt"
    paso = f"import os; open(r'{marca}', 'w').write(os.environ['PFI_LOW_MEM'] + os.environ['PFI_DETERMINISTA'])"
    assert asyncio.run(sched.ejecutar_pipeline_reentrenamiento([[sys.executable, "-c", paso]]))[0]
    assert marca.read_text() == "11"


def test_ejecutar_pipeline_corre_todos_los_pasos_si_salen_bien(tmp_path):
    marca = tmp_path / "pasos.txt"
    paso = f"open(r'{marca}', 'a').write('x')"
    ok, detalle = asyncio.run(sched.ejecutar_pipeline_reentrenamiento(
        [[sys.executable, "-c", paso], [sys.executable, "-c", paso]]))
    assert (ok, detalle) == (True, "pipeline completo")
    assert marca.read_text() == "xx"


def test_ejecutar_pipeline_corta_en_el_primer_paso_que_falla(tmp_path):
    marca = tmp_path / "no_deberia_existir.txt"
    ok, detalle = asyncio.run(sched.ejecutar_pipeline_reentrenamiento([
        [sys.executable, "-c", "raise SystemExit(3)"],
        [sys.executable, "-c", f"open(r'{marca}', 'w')"],
    ]))
    assert ok is False
    assert "returncode=3" in detalle
    assert not marca.exists()


# --- _tick ---------------------------------------------------------------------------------

@pytest.fixture
def disparos(monkeypatch):
    llamadas = []

    async def correr(actor, fecha):
        llamadas.append((actor, fecha))
        return True, True

    monkeypatch.setattr(sched, "correr_reentrenamiento", correr)
    return llamadas


def _config(monkeypatch, automatico, periodo=7, ventana=None, ultimo=None):
    monkeypatch.setattr(config_store, "get_reentrenamiento_automatico", lambda: automatico)
    monkeypatch.setattr(config_store, "get_periodo_reentrenamiento", lambda: periodo)
    monkeypatch.setattr(config_store, "get_ventana_horaria", lambda: ventana)
    monkeypatch.setattr(history_store, "get_ultimo_reentrenamiento", lambda: ultimo)


def test_tick_con_automatico_apagado_no_consulta_el_log_ni_dispara(monkeypatch, disparos):
    _config(monkeypatch, automatico=False)
    monkeypatch.setattr(history_store, "get_ultimo_reentrenamiento",
                        lambda: pytest.fail("no debe leer el log con el flag apagado"))
    asyncio.run(sched._tick())
    assert disparos == []


def test_tick_dispara_como_scheduler_automatico_si_el_periodo_vencio(monkeypatch, disparos):
    _config(monkeypatch, automatico=True, ultimo={"created_at": datetime.now() - timedelta(days=30)})
    asyncio.run(sched._tick())
    assert len(disparos) == 1 and disparos[0][0] == "scheduler-automatico"


def test_tick_no_dispara_si_el_ultimo_reentrenamiento_es_reciente(monkeypatch, disparos):
    _config(monkeypatch, automatico=True, ultimo={"created_at": datetime.now() - timedelta(hours=1)})
    asyncio.run(sched._tick())
    assert disparos == []


def test_loop_periodico_sobrevive_a_un_tick_que_falla(monkeypatch):
    ticks, esperas = [], []

    async def tick():
        ticks.append(1)
        if len(ticks) == 1:
            raise RuntimeError("Postgres caido")

    async def sleep(seg):
        esperas.append(seg)
        if len(esperas) == 2:
            raise asyncio.CancelledError

    monkeypatch.setattr(sched, "_tick", tick)
    monkeypatch.setattr(sched.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(sched.loop_reentrenamiento_periodico())
    assert len(ticks) == 2
    assert esperas == [sched.INTERVALO_CHEQUEO_SEGUNDOS] * 2

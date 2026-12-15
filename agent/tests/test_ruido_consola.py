"""Item 9: coalescencia por nombre de los procesos que corren dentro de una consola (ProcessCollector).

Ver docs/evaluacion_comparticion_20261209/10_ruido_procesos.md. Procesos fake con cadena de padres, sin depender
de procesos reales del SO.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import psutil  # noqa: E402

from agent import config  # noqa: E402
from agent.collectors import PROCESS_ENDED, PROCESS_STARTED, ProcessCollector  # noqa: E402

CONSOLAS = ("bash.exe", "powershell.exe", "cmd.exe")


class _P:
    def __init__(self, pid, name, padre=None, falla=False, exe=None):
        self.pid = pid
        self._name = name
        self._padre = padre
        self._falla = falla
        self._exe = exe

    def exe(self):
        if self._exe is None:
            raise psutil.AccessDenied(self.pid)
        return self._exe

    def name(self):
        return self._name

    def parent(self):
        if self._falla:
            raise psutil.AccessDenied(self.pid)
        return self._padre


EXPLORER = _P(2, "explorer.exe")
BASH = _P(5, "bash.exe", EXPLORER)


def _col(procesos=(), propios=frozenset({999}), coalesce=(), consolas=CONSOLAS):
    return ProcessCollector(denylist=(), procesos=list(procesos), coalesce_names=coalesce,
                            console_parents=consolas, propios=propios)


def _drenar(col, procesos):
    out = []
    for _ in range(ProcessCollector.CONSOLE_ZERO_POLLS):
        out += col.poll(list(procesos))
    return out


def test_hijos_de_consola_se_coalescen_por_nombre():
    col = _col([EXPLORER, BASH])
    s = col.poll([EXPLORER, BASH, _P(10, "python.exe", BASH)])
    assert [(x.event_type, x.params["process"], x.dedup_key) for x in s] == [
        (PROCESS_STARTED, "python.exe", "consola:start:python.exe")]
    # termina y arranca otro python antes de CONSOLE_ZERO_POLLS sondeos: nada
    for _ in range(ProcessCollector.CONSOLE_ZERO_POLLS - 1):
        assert col.poll([EXPLORER, BASH]) == []
    assert col.poll([EXPLORER, BASH, _P(11, "python.exe", BASH)]) == []
    assert col.poll([EXPLORER, BASH, _P(11, "python.exe", BASH), _P(12, "git.exe", BASH)])[0].params["process"] == "git.exe"
    s = _drenar(col, [EXPLORER, BASH])
    assert sorted((x.event_type, x.params["process"]) for x in s) == [
        (PROCESS_ENDED, "git.exe"), (PROCESS_ENDED, "python.exe")]


def test_nietos_de_consola_tambien():
    py = _P(10, "python.exe", BASH)
    s = _col([EXPLORER, BASH]).poll([EXPLORER, BASH, py, _P(11, "sleep.exe", py)])
    assert sorted(x.dedup_key for x in s) == ["consola:start:python.exe", "consola:start:sleep.exe"]


def test_proceso_del_escritorio_sigue_por_pid():
    col = _col([EXPLORER])
    s = col.poll([EXPLORER, _P(20, "notepad.exe", EXPLORER), _P(21, "notepad.exe", EXPLORER)])
    assert sorted(x.dedup_key for x in s) == ["start:20", "start:21"]
    s = col.poll([EXPLORER])
    assert sorted(x.dedup_key for x in s) == ["end:20", "end:21"]


def test_consola_abierta_desde_el_escritorio_se_reporta():
    s = _col([EXPLORER]).poll([EXPLORER, _P(30, "powershell.exe", EXPLORER)])
    assert [x.dedup_key for x in s] == ["start:30"]


def test_procesos_del_agente_no_mantienen_el_grupo_activo():
    lanzador = _P(1, "python.exe", BASH)
    agente = _P(3, "python.exe", lanzador)
    col = _col([EXPLORER, BASH, lanzador, agente], propios=frozenset({1, 3, 5}))
    s = col.poll([EXPLORER, BASH, lanzador, agente, _P(40, "python.exe", BASH)])
    assert [x.dedup_key for x in s] == ["consola:start:python.exe"]
    s = _drenar(col, [EXPLORER, BASH, lanzador, agente])
    assert [x.dedup_key for x in s] == ["consola:end:python.exe"]


def test_navegador_lanzado_desde_consola_queda_en_su_coalescencia():
    s = _col([EXPLORER, BASH], coalesce=("brave.exe",)).poll([EXPLORER, BASH, _P(50, "brave.exe", BASH)])
    assert [x.dedup_key for x in s] == ["proc_group:start:brave.exe"]


def test_padre_ilegible_se_reporta_por_pid():
    s = _col([EXPLORER]).poll([EXPLORER, _P(60, "raro.exe", falla=True)])
    assert [x.dedup_key for x in s] == ["start:60"]


def test_cadena_mas_larga_que_el_limite_no_cuenta():
    actual = BASH
    for i in range(ProcessCollector.CONSOLE_MAX_DEPTH):
        actual = _P(100 + i, "capa.exe", actual)
    s = _col([EXPLORER, BASH]).poll([EXPLORER, BASH, _P(200, "hondo.exe", actual)])
    assert "start:200" in [x.dedup_key for x in s]


def test_sin_consolas_configuradas_comportamiento_anterior():
    col = _col([EXPLORER, BASH], consolas=())
    s = col.poll([EXPLORER, BASH, _P(10, "python.exe", BASH)])
    assert [x.dedup_key for x in s] == ["start:10"]
    assert [x.dedup_key for x in col.poll([EXPLORER, BASH])] == ["end:10"]


def test_proceso_de_consola_previo_al_arranque_cierra_por_grupo():
    py = _P(10, "python.exe", BASH)
    col = _col([EXPLORER, BASH, py])
    assert col.poll([EXPLORER, BASH, py]) == []
    s = _drenar(col, [EXPLORER, BASH])
    assert [x.dedup_key for x in s] == ["consola:end:python.exe"]


def test_propios_por_defecto_incluye_al_proceso_actual():
    import os
    col = ProcessCollector(denylist=(), procesos=[], console_parents=CONSOLAS)
    assert os.getpid() in col._propios
    assert ProcessCollector(denylist=(), procesos=[])._propios == frozenset()


def test_config_por_defecto_y_apagado(monkeypatch):
    monkeypatch.delenv("AGENT_COALESCER_CONSOLA", raising=False)
    assert "bash.exe" in config.default_console_parents()
    assert "powershell.exe" in config.AgentConfig().process_console_parents
    monkeypatch.setenv("AGENT_COALESCER_CONSOLA", "0")
    assert config.default_console_parents() == ()


def test_grupo_de_consola_no_cierra_antes_de_su_histeresis():
    col = _col([EXPLORER, BASH])
    col.poll([EXPLORER, BASH, _P(10, "sleep.exe", BASH)])
    for _ in range(ProcessCollector.CONSOLE_ZERO_POLLS - 1):
        assert col.poll([EXPLORER, BASH]) == []
    assert [x.dedup_key for x in col.poll([EXPLORER, BASH])] == ["consola:end:sleep.exe"]


def test_herramienta_msys_huerfana_cuenta_como_consola():
    col = _col([EXPLORER])
    s = col.poll([EXPLORER, _P(70, "sleep.exe", exe=r"E:\Git\usr\bin\sleep.exe"),
                  _P(71, "grep.exe", exe=r"C:\msys64\usr\bin\grep.exe")])
    assert sorted(x.dedup_key for x in s) == ["consola:start:grep.exe", "consola:start:sleep.exe"]


def test_huerfano_fuera_de_msys_sigue_por_pid():
    s = _col([EXPLORER]).poll([EXPLORER, _P(72, "app.exe", exe=r"C:\Program Files\App\usr\bin\app.exe"),
                               _P(73, "otro.exe", exe=r"C:\Tools\bin\otro.exe"), _P(74, "sinexe.exe")])
    assert sorted(x.dedup_key for x in s) == ["start:72", "start:73", "start:74"]

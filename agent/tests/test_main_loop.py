"""agent/main.py: aplicacion del veredicto de la API (handle_signal), confirmacion
de acciones (RF-11), un ciclo completo de run() con cliente HTTP y psutil
falsos, y los caminos de main() que no cubren los tests de --revert.

Nada toca la red ni el SO: ScoringClient, flush_pending y psutil.process_iter
se reemplazan, DEMO_ROOT apunta a tmp_path y el enforcement corre en dry-run
o con un Enforcer falso."""
import dataclasses
import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest  # noqa: E402
import requests  # noqa: E402

from agent import config as agent_config  # noqa: E402
from agent import main as agent_main  # noqa: E402
from agent.collectors import FILE_CREATED, SESSION_ENDED, SESSION_STARTED, Signal  # noqa: E402
from agent.config import AgentConfig  # noqa: E402
from agent.enforcement import RevertOutcome  # noqa: E402

SIGNAL = Signal(FILE_CREATED, {"file": "a.txt"}, "created:a.txt")


class _Factory:
    def build(self, signal):
        return {"id": 1, "uid": "u-test", "type": signal.event_type, "time": "2026-10-09T10:00:00Z",
                "isLocalIP": True}


class _Client:
    """post_event devuelve `verdict`; registra eventos y confirmaciones."""

    breaker_open = False

    def __init__(self, verdict=None, confirmar_exc=None):
        self.verdict = verdict or {}
        self.confirmar_exc = confirmar_exc
        self.enviados = []
        self.confirmaciones = []

    def post_event(self, event):
        self.enviados.append(event)
        return self.verdict

    def confirmar_accion(self, uid, accion_id, estado, detalle, timestamp):
        if self.confirmar_exc:
            raise self.confirmar_exc
        self.confirmaciones.append((uid, accion_id, estado, detalle))


class _Enforcer:
    def __init__(self, actions=(), fallos=(), dry_run=False):
        self._actions, self.ultimos_fallos, self.dry_run = list(actions), list(fallos), dry_run
        self.llamadas = []

    def apply(self, nivel, accion_id=None):
        self.llamadas.append((nivel, accion_id))
        return list(self._actions)


def _cfg(tmp_path):
    return SimpleNamespace(event_buffer_path=tmp_path / "buffer.jsonl", buffer_max_events=10)


# --- handle_signal --------------------------------------------------------------

def test_accion_confirmable_se_aplica_y_se_confirma_con_su_estado(tmp_path):
    client = _Client({"nivel_sugerido": "critico", "accion_id": "terminar_y_denegar"})
    enforcer = _Enforcer(actions=["proceso 77 terminado"], fallos=["no se pudo denegar X"])
    agent_main.handle_signal(SIGNAL, _Factory(), client, enforcer, _cfg(tmp_path))

    assert enforcer.llamadas == [("critico", "terminar_y_denegar")]
    assert client.confirmaciones == [
        ("u-test", "terminar_y_denegar", "parcial", ["proceso 77 terminado", "FALLO: no se pudo denegar X"]),
    ]


def test_alertar_se_aplica_pero_no_se_confirma(tmp_path):
    client = _Client({"nivel_sugerido": "bajo", "accion_id": "alertar"})
    enforcer = _Enforcer()
    agent_main.handle_signal(SIGNAL, _Factory(), client, enforcer, _cfg(tmp_path))
    assert enforcer.llamadas == [("bajo", "alertar")]
    assert client.confirmaciones == []


def test_en_dry_run_no_se_confirma_aunque_la_accion_sea_confirmable(tmp_path):
    client = _Client({"nivel_sugerido": "critico", "accion_id": "terminar_procesos"})
    enforcer = _Enforcer(actions=["[dry-run] terminaria 77"], dry_run=True)
    agent_main.handle_signal(SIGNAL, _Factory(), client, enforcer, _cfg(tmp_path))
    assert enforcer.llamadas == [("critico", "terminar_procesos")]
    assert client.confirmaciones == []


def test_tipos_inesperados_en_la_respuesta_se_descartan_y_no_hay_enforcement(tmp_path, caplog):
    client = _Client({"nivel_sugerido": 3, "accion_id": ["terminar_procesos"]})
    enforcer = _Enforcer()
    with caplog.at_level(logging.WARNING, logger="agent"):
        agent_main.handle_signal(SIGNAL, _Factory(), client, enforcer, _cfg(tmp_path))
    assert enforcer.llamadas == []
    assert "tipo inesperado para nivel_sugerido" in caplog.text
    assert "tipo inesperado para accion_id" in caplog.text


def test_respuesta_sin_nivel_ni_accion_no_ejecuta_nada(tmp_path):
    enforcer = _Enforcer()
    agent_main.handle_signal(SIGNAL, _Factory(), _Client({}), enforcer, _cfg(tmp_path))
    assert enforcer.llamadas == []


def test_solo_nivel_sin_accion_no_ejecuta_nada(tmp_path):
    enforcer = _Enforcer()
    client = _Client({"nivel_sugerido": "alto"})
    agent_main.handle_signal(SIGNAL, _Factory(), client, enforcer, _cfg(tmp_path))
    assert enforcer.llamadas == []
    assert client.confirmaciones == []


# --- _confirmar_accion ------------------------------------------------------------

class _Resp:
    def __init__(self, status_code):
        self.status_code = status_code


@pytest.mark.parametrize("exc, esperado", [
    (requests.HTTPError("HTTP 401", response=_Resp(401)), "credencial revocada o invalida"),
    (requests.ConnectionError("API caida"), "No se pudo confirmar accion_id=terminar_procesos a la API"),
])
def test_falla_al_confirmar_se_loguea_distinguiendo_auth_de_red(caplog, exc, esperado):
    client = _Client(confirmar_exc=exc)
    with caplog.at_level(logging.ERROR, logger="agent"):
        agent_main._confirmar_accion(client, "u-test", "terminar_procesos", ["x"], [])
    assert esperado in caplog.text


# --- run(): un ciclo completo con dobles ------------------------------------------

class _ClienteRun(_Client):
    def __init__(self, *a, **k):
        super().__init__({"nivel_sugerido": "bajo", "accion_id": "alertar"})
        _ClienteRun.instancia = self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_run_envia_inicio_eventos_de_archivo_y_cierre_y_espacia_el_flush_con_breaker_abierto(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DEMO_ROOT", tmp_path)
    vigilada, protegida = tmp_path / "vigilada", tmp_path / "protegida"
    vigilada.mkdir()
    protegida.mkdir()
    cfg = AgentConfig(
        uid="u-run", agent_id="agente-test", api_url="http://127.0.0.1:8001", api_key="k",
        watch_dirs=(vigilada,), protected_path=protegida,
        acl_backup_path=tmp_path / "acl.txt", suspended_state_path=tmp_path / "susp.json",
        event_buffer_path=tmp_path / "buffer.jsonl",
        country_override_file=tmp_path / "pais.txt", is_local_ip_override_file=tmp_path / "local.txt",
        dry_run_enforcement=True, debounce_sec=0.0, hora_simulada=11,
    )
    monkeypatch.setattr(agent_main, "ScoringClient", _ClienteRun)
    flushes = []
    monkeypatch.setattr(agent_main, "flush_pending", lambda path, client, ttl: flushes.append((path, ttl)))
    monkeypatch.setattr(agent_main.psutil, "process_iter", lambda: iter([]))

    sleeps = []

    def sleep(seg):
        sleeps.append(seg)
        if len(sleeps) == 1:
            # entre el primer y el segundo ciclo: aparece un archivo y la key queda revocada
            (vigilada / "nuevo.txt").write_text("x")
            _ClienteRun.instancia.breaker_open = True
            return
        raise KeyboardInterrupt

    monkeypatch.setattr(agent_main.time, "sleep", sleep)

    assert agent_main.run(cfg) == 0

    tipos = [e["type"] for e in _ClienteRun.instancia.enviados]
    assert tipos == [SESSION_STARTED]
    # E75 C4: con el breaker abierto los eventos nuevos van al buffer sin HTTP
    bufferizados = [json.loads(linea)["event"]
                    for linea in cfg.event_buffer_path.read_text(encoding="utf-8").splitlines()]
    assert [e["type"] for e in bufferizados] == [FILE_CREATED, SESSION_ENDED]
    eventos = _ClienteRun.instancia.enviados + bufferizados
    assert all(e["uid"] == "u-run" and e["params"]["agent_id"] == "agente-test" for e in eventos)
    assert bufferizados[0]["params"]["file"] == "nuevo.txt"
    # arranque + primer ciclo; en el segundo el breaker esta abierto y no pasaron 300 s
    assert len(flushes) == 2
    assert sleeps == [cfg.poll_interval_sec, cfg.poll_interval_sec]


# --- main() ------------------------------------------------------------------------

def test_main_con_configuracion_invalida_devuelve_1_sin_arrancar(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(agent_main, "ScoringClient", lambda *a, **k: pytest.fail("no debe conectar"))
    with caplog.at_level(logging.ERROR, logger="agent"):
        assert agent_main.main(["--uid", "", "--api-url", "http://127.0.0.1:8001", "--api-key", "k"]) == 1
    assert "uid vacio" in caplog.text


def test_main_revert_reporta_fallo_si_no_puede_limpiar_los_overrides(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DEMO_ROOT", tmp_path)
    monkeypatch.setattr(agent_main.Enforcer, "revert", lambda self: RevertOutcome(actions=[], ok=True))
    monkeypatch.setattr(agent_main.Enforcer, "resume_suspended_processes",
                        lambda self: RevertOutcome(actions=[], ok=True))
    # una carpeta en lugar del archivo de override: unlink() lanza OSError
    (tmp_path / "pais_override").mkdir()
    real = agent_main.config_from_args
    monkeypatch.setattr(agent_main, "config_from_args", lambda args: dataclasses.replace(
        real(args), country_override_file=tmp_path / "pais_override",
        is_local_ip_override_file=tmp_path / "local_override"))

    assert agent_main.main(["--revert", "--protected-path", str(tmp_path / "protegida")]) == 1


def test_configure_logging_agrega_archivo_rotado_solo_si_se_pide(tmp_path, monkeypatch):
    capturado = {}
    monkeypatch.setattr(agent_main.logging, "basicConfig", lambda **kw: capturado.update(kw))

    agent_main._configure_logging(None)
    assert [type(h).__name__ for h in capturado["handlers"]] == ["StreamHandler"]

    agent_main._configure_logging(tmp_path / "agente.log")
    handlers = capturado["handlers"]
    try:
        assert [type(h).__name__ for h in handlers] == ["StreamHandler", "RotatingFileHandler"]
        assert handlers[1].maxBytes == 1_000_000 and handlers[1].backupCount == 5
        assert Path(handlers[1].baseFilename) == tmp_path / "agente.log"
    finally:
        for h in handlers:
            h.close()


def test_breaker_abierto_evento_nuevo_va_al_buffer_sin_http(tmp_path):
    # E75 C4: con la key muerta, el evento espera al sondeo del breaker (flush_pending).
    client = _Client({"nivel_sugerido": "alto", "accion_id": "terminar_procesos"})
    client.breaker_open = True
    enforcer = _Enforcer()
    cfg = _cfg(tmp_path)
    agent_main.handle_signal(SIGNAL, _Factory(), client, enforcer, cfg)
    assert client.enviados == []
    assert enforcer.llamadas == []
    lineas = cfg.event_buffer_path.read_text(encoding="utf-8").splitlines()
    assert len(lineas) == 1 and '"u-test"' in lineas[0]


@pytest.mark.parametrize("horas, se_envia", [(2.9, True), (3.1, False)])
def test_breaker_abierto_session_ended_se_bufferiza_y_vence_con_la_vigencia_de_3_horas(
        tmp_path, monkeypatch, caplog, horas, se_envia):
    # E75 ronda 2 (A3): el cierre de sesion no tiene trato especial; con la key
    # muerta va al buffer y, como cualquier evento, se descarta pasadas 3 h.
    from agent import event_buffer

    client = _Client()
    client.breaker_open = True
    cfg = _cfg(tmp_path)
    cierre = Signal(SESSION_ENDED, {}, "session:end")
    agent_main.handle_signal(cierre, _Factory(), client, _Enforcer(), cfg)
    assert client.enviados == []

    registro = json.loads(cfg.event_buffer_path.read_text(encoding="utf-8"))
    assert registro["event"]["type"] == SESSION_ENDED
    registro["buffered_at"] -= horas * 3600
    cfg.event_buffer_path.write_text(json.dumps(registro) + "\n", encoding="utf-8")

    client.breaker_open = False
    with caplog.at_level(logging.WARNING, logger="agent"):
        event_buffer.flush_pending(cfg.event_buffer_path, client,
                                   ttl_hours=agent_config.DEFAULT_BUFFER_TTL_HOURS)
    assert [e["type"] for e in client.enviados] == ([SESSION_ENDED] if se_envia else [])
    assert ("TTL vencido" in caplog.text) is (not se_envia)

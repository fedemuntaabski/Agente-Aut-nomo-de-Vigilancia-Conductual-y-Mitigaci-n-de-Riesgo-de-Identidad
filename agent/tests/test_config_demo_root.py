"""Tests puntuales para Fix 3 (S3, watch_dirs sin guardia DEMO_ROOT) y Fix 7
(B2, override AGENT_DEMO_ROOT) de
docs/general/auditoria_seguridad_mantenibilidad_agent.md.

`DEMO_ROOT` es estado de modulo, calculado una sola vez al importar
`agent.config` -- los tests de Fix 7 usan `importlib.reload` para ejercitar
distintos valores de la env var, y restauran el modulo a su estado default en
un `finally` para no filtrar el override a otros tests.
"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest  # noqa: E402

from agent import config as agent_config  # noqa: E402
from agent.config import AgentConfig  # noqa: E402


def test_watch_dir_fuera_de_demo_root_falla_sin_crear_carpeta(tmp_path):
    outside = tmp_path / "fuera_de_demo_root"
    cfg = AgentConfig(watch_dirs=(outside,), auto_create_dirs=True)

    with pytest.raises(ValueError, match="watch_dir debe estar dentro"):
        cfg.validate()

    assert not outside.exists()


def test_validate_scope_solo_chequea_que_protected_path_este_dentro_de_demo_root(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DEMO_ROOT", tmp_path)

    AgentConfig(protected_path=tmp_path / "no_existe").validate_scope()  # no exige existencia

    with pytest.raises(ValueError, match="protected_path debe estar dentro"):
        AgentConfig(protected_path=tmp_path.parent / "fuera").validate_scope()


def test_agent_demo_root_relativo_falla_arranque(monkeypatch):
    monkeypatch.setenv("AGENT_DEMO_ROOT", "relativo/sin/raiz")
    try:
        with pytest.raises(ValueError, match="AGENT_DEMO_ROOT debe ser un path absoluto"):
            importlib.reload(agent_config)
    finally:
        monkeypatch.delenv("AGENT_DEMO_ROOT", raising=False)
        importlib.reload(agent_config)


def test_agent_demo_root_valido_loguea_warning(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("AGENT_DEMO_ROOT", str(tmp_path))
    try:
        with caplog.at_level("WARNING", logger="agent.config"):
            importlib.reload(agent_config)
        assert agent_config.DEMO_ROOT == tmp_path
        assert "DEMO_ROOT override" in caplog.text
    finally:
        monkeypatch.delenv("AGENT_DEMO_ROOT", raising=False)
        importlib.reload(agent_config)


def test_agent_demo_root_sin_env_var_es_default(monkeypatch):
    monkeypatch.delenv("AGENT_DEMO_ROOT", raising=False)
    importlib.reload(agent_config)
    assert agent_config.DEMO_ROOT == Path("C:/PFI_DEMO")

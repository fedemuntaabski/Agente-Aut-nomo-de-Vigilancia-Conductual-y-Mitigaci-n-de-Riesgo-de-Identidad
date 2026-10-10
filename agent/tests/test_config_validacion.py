"""AgentConfig.validate(): cada rechazo de arranque y la creacion opcional de
carpetas (AGENT_AUTO_CREATE_DEMO_DIR). DEMO_ROOT se apunta a tmp_path con
monkeypatch para no tocar C:/PFI_DEMO."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest  # noqa: E402

from agent import config as agent_config  # noqa: E402
from agent.config import AgentConfig, default_watch_dirs  # noqa: E402

API_OK = {"api_url": "http://127.0.0.1:8001", "api_key": "k"}


@pytest.fixture
def demo_root(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_config, "DEMO_ROOT", tmp_path)
    return tmp_path


def _cfg(root, **kw):
    base = {"watch_dirs": (root / "vigilada",), "protected_path": root / "protegida", **API_OK}
    base.update(kw)
    return AgentConfig(**base)


def test_default_watch_dirs_sin_env_var_es_la_carpeta_de_demo(monkeypatch):
    monkeypatch.delenv("AGENT_WATCH_DIRS", raising=False)
    assert default_watch_dirs() == (agent_config.DEFAULT_WATCH_DIR,)


def test_default_watch_dirs_separa_por_pathsep_e_ignora_vacios(monkeypatch):
    monkeypatch.setenv("AGENT_WATCH_DIRS", os.pathsep.join(["C:/a", "", "C:/b"]))
    assert default_watch_dirs() == (Path("C:/a"), Path("C:/b"))


def test_validate_con_carpetas_existentes_pasa(demo_root):
    (demo_root / "vigilada").mkdir()
    (demo_root / "protegida").mkdir()
    assert _cfg(demo_root).validate() is None  # no levanta: config valida


@pytest.mark.parametrize("campos, mensaje", [
    ({"uid": ""}, "uid vacio"),
    ({"hora_simulada": 24}, "hora simulada fuera de rango"),
    ({"hora_simulada": -1}, "hora simulada fuera de rango"),
    ({"network_scope": "todo"}, "network_scope invalido"),
    ({"watch_dirs": ()}, "watch_dirs vacio"),
])
def test_validate_rechaza_parametros_invalidos(demo_root, campos, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        _cfg(demo_root, **campos).validate()


def test_validate_rechaza_carpeta_vigilada_inexistente_sin_crearla(demo_root):
    (demo_root / "protegida").mkdir()
    with pytest.raises(ValueError, match="La carpeta vigilada no existe"):
        _cfg(demo_root).validate()
    assert not (demo_root / "vigilada").exists()


def test_validate_rechaza_carpeta_protegida_inexistente(demo_root):
    (demo_root / "vigilada").mkdir()
    with pytest.raises(ValueError, match="La carpeta protegida no existe"):
        _cfg(demo_root).validate()


def test_validate_con_auto_create_crea_las_carpetas_dentro_de_demo_root(demo_root):
    cfg = _cfg(demo_root, watch_dirs=(demo_root / "v1", demo_root / "sub" / "v2"), auto_create_dirs=True)
    cfg.validate()
    assert (demo_root / "v1").is_dir()
    assert (demo_root / "sub" / "v2").is_dir()
    assert (demo_root / "protegida").is_dir()


def test_auto_create_se_lee_de_la_env_var(monkeypatch):
    monkeypatch.setenv("AGENT_AUTO_CREATE_DEMO_DIR", "1")
    assert AgentConfig(**API_OK).auto_create_dirs is True
    monkeypatch.setenv("AGENT_AUTO_CREATE_DEMO_DIR", "0")
    assert AgentConfig(**API_OK).auto_create_dirs is False


def test_validate_chequea_tambien_el_canal_de_la_api(demo_root):
    (demo_root / "vigilada").mkdir()
    (demo_root / "protegida").mkdir()
    with pytest.raises(ValueError, match="Falta SCORING_AGENT_KEY"):
        _cfg(demo_root, api_key=None).validate()

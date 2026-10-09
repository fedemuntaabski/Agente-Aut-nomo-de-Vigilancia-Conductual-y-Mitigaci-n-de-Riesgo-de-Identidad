"""Canal y credencial del agente (paquete B de informes_codigo_e75/02_seguridad.md):
solo https fuera de loopback y sin fallback silencioso a SCORING_ADMIN_KEY."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest  # noqa: E402

from agent.api_client import ScoringClient  # noqa: E402
from agent.config import AgentConfig  # noqa: E402
from agent.main import build_parser, config_from_args  # noqa: E402


@pytest.mark.parametrize("url", ["http://127.0.0.1:8001", "http://[::1]:8001", "http://localhost:8001",
                                 "https://3-147-149-208.sslip.io/api"])
def test_urls_aceptadas(url):
    AgentConfig(api_url=url, api_key="k").validate_api()
    ScoringClient(url, api_key="k").close()


@pytest.mark.parametrize("url", ["http://3-147-149-208.sslip.io/api", "http://10.0.0.5:8001",
                                 "ftp://127.0.0.2"])
def test_http_fuera_de_loopback_rechazado(url):
    with pytest.raises(ValueError, match="solo se acepta https"):
        AgentConfig(api_url=url, api_key="k").validate_api()
    with pytest.raises(ValueError, match="solo se acepta https"):
        ScoringClient(url, api_key="k")


def test_sin_key_ni_flag_falla_con_mensaje_claro():
    with pytest.raises(ValueError, match="Falta SCORING_AGENT_KEY"):
        AgentConfig(api_url="http://127.0.0.1:8001", api_key=None).validate_api()


def test_allow_admin_key_en_loopback_pasa_aunque_no_haya_key():
    AgentConfig(api_url="http://127.0.0.1:8001", api_key=None, allow_admin_key=True).validate_api()


def test_allow_admin_key_fuera_de_loopback_falla():
    with pytest.raises(ValueError, match="solo se acepta con la API en loopback"):
        AgentConfig(api_url="https://3-147-149-208.sslip.io/api", api_key="adm",
                    allow_admin_key=True).validate_api()


def _cfg(monkeypatch, argv, agent_key=None, admin_key="adm"):
    for var, val in (("SCORING_AGENT_KEY", agent_key), ("SCORING_ADMIN_KEY", admin_key)):
        if val is None:
            monkeypatch.delenv(var, raising=False)
        else:
            monkeypatch.setenv(var, val)
    return config_from_args(build_parser().parse_args(argv))


def test_admin_key_no_se_usa_sin_el_flag(monkeypatch):
    assert _cfg(monkeypatch, []).api_key is None


def test_admin_key_se_usa_solo_con_el_flag(monkeypatch):
    assert _cfg(monkeypatch, ["--allow-admin-key"]).api_key == "adm"


def test_agent_key_le_gana_a_la_admin_key(monkeypatch):
    assert _cfg(monkeypatch, ["--allow-admin-key"], agent_key="ag").api_key == "ag"

"""Aislamiento comun de la suite del agente.

Los defaults de `country_override_file`/`is_local_ip_override_file` se calculan
al importar `agent.config` con el DEMO_ROOT real (C:/PFI_DEMO), y monkeypatchear
`DEMO_ROOT` despues no los mueve. Sin esto, cualquier test que corra
`main(["--revert", ...])` borra los overrides reales de la demo.
"""
import dataclasses
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent import main as agent_main  # noqa: E402


@pytest.fixture(autouse=True)
def _overrides_de_demo_en_tmp(tmp_path, monkeypatch):
    real = agent_main.config_from_args
    monkeypatch.setattr(agent_main, "config_from_args", lambda args: dataclasses.replace(
        real(args), country_override_file=tmp_path / "country_override.txt",
        is_local_ip_override_file=tmp_path / "islocalip_override.txt"))

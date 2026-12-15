"""Filtro de fixtures/replays de scripts/export_clue_combinado.py (sesion
2026-10-06): solo la captura real de un agente entra al reentrenamiento."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import pytest  # noqa: E402

from export_clue_combinado import motivo_exclusion  # noqa: E402


@pytest.mark.parametrize("uid, time, excluido", [
    ("FEDE-PC-FEDE", "2026-09-28T13:10:24Z", False),
    ("big-maroon-lynx-radiocontroller", "2017-07-07T10:00:02Z", True),
    ("old-pink-crane-sharedealer", "2022-09-29T23:59:59Z", True),
    ("test-hu15-explicacion-uid", "2026-08-30T09:00:00Z", True),
    ("smoketest-aprendizaje-1788116888", "2026-08-30T19:08:10Z", True),
    ("197608", "2026-08-28T17:32:29Z", True),
    ("agentid-verify-uid", "2026-08-28T19:58:57Z", True),
    ("ensayo-pep", "2026-10-04T14:00:45Z", True),
    ("usuario-normal-demo", "2026-10-04T14:00:45Z", True),
    ("demo-conexion-red", "2026-10-04T14:00:45Z", True),
    ("demo-canal-no-monitoreado", "2026-10-04T14:00:45Z", True),
])
def test_motivo_exclusion(uid, time, excluido):
    assert (motivo_exclusion({"uid": uid, "time": time}) is not None) == excluido


def test_origen_reentrenamiento_default_combinado_y_clue(monkeypatch):
    from export_clue_combinado import origen_reentrenamiento
    monkeypatch.delenv("PFI_ORIGEN_REENTRENAMIENTO", raising=False)
    assert origen_reentrenamiento() == "combinado"
    monkeypatch.setenv("PFI_ORIGEN_REENTRENAMIENTO", "CLUE")
    assert origen_reentrenamiento() == "clue"
    monkeypatch.setenv("PFI_ORIGEN_REENTRENAMIENTO", "otro")
    with pytest.raises(ValueError):
        origen_reentrenamiento()


def test_origen_clue_no_lee_eventos_crudos(monkeypatch, tmp_path):
    import export_clue_combinado as ex
    monkeypatch.setenv("PFI_ORIGEN_REENTRENAMIENTO", "clue")
    monkeypatch.setattr(ex, "get_engine", lambda: (_ for _ in ()).throw(AssertionError("leyo Postgres")))
    clue = tmp_path / "clue.json"
    clue.write_text('{"uid": "a", "time": "2017-07-07T10:00:00Z", "type": "x"}\n', encoding="utf-8")
    monkeypatch.setattr(ex, "CLUE_PATH", clue)
    monkeypatch.setattr(ex, "OUTPUT_PATH", tmp_path / "combinado.json")
    ex.main()
    assert (tmp_path / "combinado.json").read_bytes() == clue.read_bytes()

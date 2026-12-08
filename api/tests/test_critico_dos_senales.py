"""Items 7 y 10: con SCORING_CRITICO_DOS_SENALES=1 la accion de critico exige dos senales independientes."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["SCORING_FAKE_REDIS"] = "1"

from app.scoring import hybrid_service as hs  # noqa: E402


def test_flag(monkeypatch):
    monkeypatch.delenv("SCORING_CRITICO_DOS_SENALES", raising=False)
    assert not hs.critico_dos_senales()
    monkeypatch.setenv("SCORING_CRITICO_DOS_SENALES", "1")
    assert hs.critico_dos_senales()


def test_senales():
    assert hs.senales_critico(None, None, 89.9) == []
    assert hs.senales_critico("RU", None, 50.0) == ["ubicación nueva (RU)"]
    assert len(hs.senales_critico("RU", "informe.txt -> 1.1.1.1", 90.0)) == 3
    assert hs.senales_critico(None, None, 90.0) == ["score >= 90"]


def test_limitar_arranque(monkeypatch):
    from app.scoring import calibracion_service as cs
    monkeypatch.delenv("SCORING_ARRANQUE_UMBRAL", raising=False)
    assert cs.umbral_arranque() is None
    monkeypatch.setenv("SCORING_ARRANQUE_UMBRAL", "95")
    assert cs.umbral_arranque() == 95.0
    assert cs.limitar_arranque("alto", 80.0, False, 95.0) == "medio"
    assert cs.limitar_arranque("critico", 96.0, False, 95.0) == "critico"
    assert cs.limitar_arranque("alto", 80.0, True, 95.0) == "alto"  # con historia no cambia
    assert cs.limitar_arranque("alto", 80.0, False, None) == "alto"  # apagado

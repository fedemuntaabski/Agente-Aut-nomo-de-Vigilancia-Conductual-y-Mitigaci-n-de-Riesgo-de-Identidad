"""E75 C5: con el buffer en el tope se descarta el evento mas antiguo y se
conserva el nuevo (para deteccion importa la actividad reciente).

Mismo patron de sys.path que el resto de agent/tests/.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agent.event_buffer import append_event  # noqa: E402


def _ids(path: Path) -> list[int]:
    return [json.loads(linea)["event"]["id"] for linea in path.read_text(encoding="utf-8").splitlines()]


def test_buffer_lleno_descarta_el_mas_antiguo_y_conserva_el_nuevo(tmp_path):
    path = tmp_path / "buf.jsonl"
    for i in range(1, 5):
        append_event(path, {"id": i, "type": "file_created"}, max_events=3)
    assert _ids(path) == [2, 3, 4]


def test_buffer_por_encima_del_tope_vuelve_al_tope(tmp_path):
    # un buffer escrito con un tope mayor (cambio de config) se recorta al tope actual
    path = tmp_path / "buf.jsonl"
    for i in range(1, 6):
        append_event(path, {"id": i}, max_events=10)
    append_event(path, {"id": 6}, max_events=3)
    assert _ids(path) == [4, 5, 6]
